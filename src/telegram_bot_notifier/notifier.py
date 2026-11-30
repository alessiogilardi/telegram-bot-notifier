import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from typing import Protocol, Self, cast

from telegram_bot_notifier.config import BotConfig, Destination
from telegram_bot_notifier.exceptions import NotificationError
from telegram_bot_notifier.sender import TelegramHttpxSender, TelegramSendError

logger = logging.getLogger(__name__)

# Long enough to be a chat id; HTTP statuses and waits are shorter.
_ID_LIKE = re.compile(r"-?\d{5,}")


class MessageSender(Protocol):
    """What the notifier needs from a Telegram client (lets tests swap in a fake)."""

    async def send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None: ...

    async def aclose(self) -> None: ...


def _is_transient(error: Exception) -> bool:
    """Worth retrying: network trouble and flood control, not permanent API errors."""
    return isinstance(error, TelegramSendError) and error.transient


def _retry_after_seconds(error: Exception) -> float:
    return error.retry_after if isinstance(error, TelegramSendError) else 0.0


def _describe(error: Exception) -> str:
    """What a log may say about a failure.

    Only the type of an unknown error: library messages may embed the bot URL/token. A
    `TelegramSendError` never does, so it also says why, with anything like an id masked.
    """
    if isinstance(error, TelegramSendError):
        return f"{type(error).__name__} ({_ID_LIKE.sub('<id>', str(error))})"
    return type(error).__name__


def _items(to: object) -> list[object]:
    """`to` as a list of destinations still to be validated."""
    if isinstance(to, int | Destination) and not isinstance(to, bool):
        return [to]
    # Strings, bytes and mappings are iterable too: "222" must not become three sends to chat 2.
    if isinstance(to, Iterable) and not isinstance(
        to, str | bytes | bytearray | memoryview | Mapping
    ):
        return list(cast("Iterable[object]", to))
    raise TypeError("`to` takes a chat id, a Destination or a list of them")


class TelegramNotifier:
    """Sends a notification to one or more destinations, concurrently.

    Destinations are the ones of the config, unless `send` is told otherwise. Each one is
    retried on its own (so a flaky chat never causes duplicates in the healthy ones). Chat
    ids identify real people, so logs and errors name a destination by its position in the
    list being sent to (`2/3`).

    Use it as `async with`, or call `aclose` once when done.
    """

    def __init__(
        self,
        config: BotConfig | None = None,
        sender: MessageSender | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        # The token comes from env or `.env`, which the type checker cannot see.
        self.config = config if config is not None else BotConfig()  # pyright: ignore[reportCallIssue]
        self._sender = (
            sender
            if sender is not None
            else TelegramHttpxSender(self.config.bot_token.get_secret_value())
        )
        self._sleep = sleep
        self._closed = False

    async def aclose(self) -> None:
        """Releases the HTTP connections of the Telegram client. Safe to call twice."""
        if self._closed:
            return
        self._closed = True
        await self._sender.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def send(
        self,
        text: str,
        to: int | Destination | Sequence[int | Destination] | None = None,
    ) -> None:
        """Delivers `text` (Telegram HTML) to `to`, or to the configured destinations.

        Raises:
            ValueError: there is no destination, or one in `to` is invalid (nothing is sent).
            TypeError: `to` is of an unsupported type, a string included (nothing is sent).
            RuntimeError: the notifier is closed.
            NotificationError: delivery failed for at least one destination.
        """
        if self._closed:
            raise RuntimeError("the notifier is closed")
        destinations = self._destinations(to)
        total = len(destinations)
        labels = [f"{position}/{total}" for position in range(1, total + 1)]
        results = await asyncio.gather(
            *(
                self._send_with_retry(destination, label, text)
                for destination, label in zip(destinations, labels, strict=True)
            ),
            return_exceptions=True,
        )
        failed: list[str] = []
        for label, result in zip(labels, results, strict=True):
            if isinstance(result, Exception):
                logger.error("telegram send failed chat=%s error=%s", label, _describe(result))
                failed.append(label)
            elif isinstance(result, BaseException):
                raise result  # cancellation etc.: never swallow
        if failed:
            raise NotificationError(f"delivery failed for chats: {', '.join(failed)}") from None

    def _destinations(
        self, to: int | Destination | Sequence[int | Destination] | None
    ) -> list[Destination]:
        if to is None:
            destinations = self.config.chat_ids
        else:
            destinations = [Destination.model_validate(item) for item in _items(to)]
        if not destinations:
            raise ValueError("no destination: pass `to` or configure `chat_ids`")
        return destinations

    async def _send_with_retry(self, destination: Destination, label: str, text: str) -> None:
        retry = self.config.retry
        started = time.monotonic()
        for attempt in range(1, retry.max_attempts + 1):
            try:
                await self._sender.send_message(destination.chat_id, text, destination.topic_id)
                logger.info(
                    "telegram sent chat=%s attempt=%d/%d elapsed=%.2fs",
                    label,
                    attempt,
                    retry.max_attempts,
                    time.monotonic() - started,
                )
                return
            except Exception as error:
                if not _is_transient(error) or attempt == retry.max_attempts:
                    raise
                delay = max(retry.backoff(attempt), _retry_after_seconds(error))
                logger.warning(
                    "telegram send failed chat=%s attempt=%d/%d error=%s retry_in=%.1fs",
                    label,
                    attempt,
                    retry.max_attempts,
                    _describe(error),
                    delay,
                )
                await self._sleep(delay)
