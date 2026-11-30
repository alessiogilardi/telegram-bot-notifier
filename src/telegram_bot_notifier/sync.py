import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Self

from telegram_bot_notifier.config import BotConfig, Destination
from telegram_bot_notifier.notifier import MessageSender, TelegramNotifier


class TelegramNotifierSync:
    """`TelegramNotifier` for code that does not use asyncio: `with` and a blocking `send`.

    It runs an async notifier on an event loop of its own, kept across sends so that HTTP
    connections are reused. It cannot be used from inside a running event loop.

    Use it as `with`, or call `close` once when done.
    """

    def __init__(
        self,
        config: BotConfig | None = None,
        sender: MessageSender | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._notifier = TelegramNotifier(config, sender, sleep)
        self._runner = asyncio.Runner()
        self._closed = False

    def send(
        self,
        text: str,
        to: int | Destination | Sequence[int | Destination] | None = None,
    ) -> None:
        """Like `TelegramNotifier.send`; returns when delivery, retries included, is over.

        Raises:
            RuntimeError: the notifier is closed, or an event loop is running.
        """
        if self._closed:
            raise RuntimeError("the notifier is closed")
        _require_no_running_loop()
        self._runner.run(self._notifier.send(text, to))

    def close(self) -> None:
        """Releases the HTTP connections and the event loop. Safe to call twice."""
        if self._closed:
            return
        _require_no_running_loop()
        self._closed = True
        try:
            self._runner.run(self._notifier.aclose())
        finally:
            self._runner.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def _require_no_running_loop() -> None:
    # Checked before creating any coroutine, which would otherwise be left never awaited.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise RuntimeError(
        "TelegramNotifierSync cannot run inside an event loop: use TelegramNotifier "
        "with `async with` and `await`"
    )
