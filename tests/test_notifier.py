# pyright: reportCallIssue=false, reportArgumentType=false
# pydantic-settings fills the fields from env/YAML, which pyright cannot see.
import asyncio
import logging

import pytest
from fakes import FakeSender, SleepRecorder
from pydantic import ValidationError

from telegram_bot_notifier.config import BotConfig, Destination, RetryConfig
from telegram_bot_notifier.exceptions import NotificationError
from telegram_bot_notifier.notifier import TelegramNotifier
from telegram_bot_notifier.sender import TelegramHttpxSender, TelegramSendError


def transient(message: str = "down", retry_after: float = 0.0) -> TelegramSendError:
    return TelegramSendError(message, transient=True, retry_after=retry_after)


def permanent(message: str) -> TelegramSendError:
    return TelegramSendError(message, transient=False)


POLICY = RetryConfig(max_attempts=3, base_delay_seconds=1.0, max_delay_seconds=60.0)


def make_notifier(
    sender: FakeSender,
    chat_ids: list[int | Destination] | None = None,
    retry: RetryConfig = POLICY,
    sleep: SleepRecorder | None = None,
) -> TelegramNotifier:
    config = BotConfig(bot_token="123:abc", chat_ids=chat_ids or [], retry=retry)
    return TelegramNotifier(config, sender, sleep or SleepRecorder())


def test_sends_the_text_to_every_chat() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [111, -100222, 333])

    asyncio.run(notifier.send("paper collection tomorrow"))

    assert sorted(sender.delivered) == [
        (-100222, "paper collection tomorrow", None),
        (111, "paper collection tomorrow", None),
        (333, "paper collection tomorrow", None),
    ]


def test_a_failing_chat_does_not_stop_the_others_and_is_reported() -> None:
    sender = FakeSender(failing={222: RuntimeError("blocked")})
    notifier = make_notifier(sender, [111, 222, 333])

    with pytest.raises(NotificationError, match=r"chats: 2/3$"):
        asyncio.run(notifier.send("hello"))

    assert sorted(sender.delivered) == [(111, "hello", None), (333, "hello", None)]


def test_error_names_every_failed_chat_and_not_the_ones_that_worked() -> None:
    sender = FakeSender(failing={111: RuntimeError("x"), 333: RuntimeError("y")})
    notifier = make_notifier(sender, [111, 222, 333])

    with pytest.raises(NotificationError) as excinfo:
        asyncio.run(notifier.send("hello"))

    assert str(excinfo.value) == "delivery failed for chats: 1/3, 3/3"


def test_error_does_not_leak_the_underlying_exception_text() -> None:
    sender = FakeSender(failing={1: RuntimeError("url=https://api.telegram.org/bot123:SECRET/x")})
    notifier = make_notifier(sender, [1])

    with pytest.raises(NotificationError) as excinfo:
        asyncio.run(notifier.send("hello"))

    assert "SECRET" not in str(excinfo.value)
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__


def test_aclose_closes_the_sender() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [1])

    asyncio.run(notifier.aclose())

    assert sender.closed


# ---- retry ----


def test_transient_error_is_retried_with_exponential_backoff_until_it_succeeds() -> None:
    sender = FakeSender(script={1: [transient(), transient("timed out")]})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1], sleep=sleep)

    asyncio.run(notifier.send("hello"))

    assert sender.delivered == [(1, "hello", None)]
    assert sender.attempts == {1: 3}
    assert sleep.delays == [1.0, 2.0]


def test_gives_up_after_max_attempts_without_sleeping_after_the_last_one() -> None:
    sender = FakeSender(failing={1: transient()})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1], sleep=sleep)

    with pytest.raises(NotificationError, match=r"chats: 1/1$"):
        asyncio.run(notifier.send("hello"))

    assert sender.attempts == {1: 3}
    assert sleep.delays == [1.0, 2.0]


def test_backoff_delay_is_capped_at_max_delay() -> None:
    policy = RetryConfig(max_attempts=4, base_delay_seconds=10.0, max_delay_seconds=15.0)
    sender = FakeSender(failing={1: transient()})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1], policy, sleep)

    with pytest.raises(NotificationError):
        asyncio.run(notifier.send("hello"))

    assert sleep.delays == [10.0, 15.0, 15.0]


@pytest.mark.parametrize(
    "error",
    [permanent("bot was blocked"), permanent("chat not found"), RuntimeError("bug")],
)
def test_permanent_errors_are_not_retried(error: Exception) -> None:
    sender = FakeSender(failing={1: error})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1], sleep=sleep)

    with pytest.raises(NotificationError):
        asyncio.run(notifier.send("hello"))

    assert sender.attempts == {1: 1}
    assert sleep.delays == []


def test_retry_after_from_telegram_is_honoured_when_longer_than_the_backoff() -> None:
    sender = FakeSender(script={1: [transient("flood control", retry_after=7)]})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1], sleep=sleep)

    asyncio.run(notifier.send("hello"))

    assert sender.delivered == [(1, "hello", None)]
    assert sleep.delays == [7.0]


def test_retries_are_per_chat_so_healthy_chats_get_exactly_one_message() -> None:
    sender = FakeSender(script={2: [transient(), transient()]})
    sleep = SleepRecorder()
    notifier = make_notifier(sender, [1, 2, 3], sleep=sleep)

    asyncio.run(notifier.send("hello"))

    assert sorted(sender.delivered) == [(1, "hello", None), (2, "hello", None), (3, "hello", None)]
    assert sender.attempts == {1: 1, 2: 3, 3: 1}


def test_a_chat_that_never_recovers_does_not_block_the_others() -> None:
    sender = FakeSender(failing={2: transient()})
    notifier = make_notifier(sender, [1, 2, 3])

    with pytest.raises(NotificationError, match=r"chats: 2/3$"):
        asyncio.run(notifier.send("hello"))

    assert sorted(sender.delivered) == [(1, "hello", None), (3, "hello", None)]


def test_success_is_logged_per_chat_with_the_attempt_that_worked(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="telegram_bot_notifier.notifier")
    sender = FakeSender(script={111: [transient()]})
    notifier = make_notifier(sender, [111, 222])

    asyncio.run(notifier.send("hello"))

    sent = [m for m in caplog.messages if m.startswith("telegram sent")]
    assert len(sent) == 2
    assert any("chat=1/2 attempt=2/3" in m for m in sent)
    assert any("chat=2/2 attempt=1/3" in m for m in sent)
    assert all("hello" not in m for m in caplog.messages)


def test_nothing_is_logged_as_sent_when_delivery_fails(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="telegram_bot_notifier.notifier")
    notifier = make_notifier(FakeSender(failing={111: permanent("blocked")}), [111])

    with pytest.raises(NotificationError):
        asyncio.run(notifier.send("hello"))

    assert not [m for m in caplog.messages if m.startswith("telegram sent")]


def test_chat_ids_never_reach_logs_or_errors(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    # One chat delivers, one recovers after a retry, one fails for good.
    sender = FakeSender(script={-100222: [transient()]}, failing={333444: permanent("blocked")})
    notifier = make_notifier(sender, [111222, -100222, 333444])

    with pytest.raises(NotificationError) as excinfo:
        asyncio.run(notifier.send("hello"))

    output = "\n".join([*caplog.messages, str(excinfo.value)])
    assert "chat=3/3" in output
    for digits in ("111222", "100222", "333444"):
        assert digits not in output


# ---- destinations ----


def test_default_destinations_come_from_the_config() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [111, Destination(chat_id=-333, topic_id=42)])

    asyncio.run(notifier.send("hello"))

    assert sorted(sender.delivered) == [(-333, "hello", 42), (111, "hello", None)]


@pytest.mark.parametrize(
    ("to", "expected"),
    [
        (-222, [(-222, "hello", None)]),
        (Destination(chat_id=-333, topic_id=42), [(-333, "hello", 42)]),
        (
            [444, Destination(chat_id=-333, topic_id=42)],
            [(-333, "hello", 42), (444, "hello", None)],
        ),
        ((444,), [(444, "hello", None)]),
    ],
)
def test_to_replaces_the_configured_destinations(
    to: int | Destination | list[int | Destination] | tuple[int, ...],
    expected: list[tuple[int, str, int | None]],
) -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [111])

    asyncio.run(notifier.send("hello", to=to))

    assert sorted(sender.delivered) == expected


def test_to_works_without_configured_chats() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender)

    asyncio.run(notifier.send("hello", to=111))

    assert sender.delivered == [(111, "hello", None)]


@pytest.mark.parametrize(("configured", "to"), [([], None), ([111], [])])
def test_no_destination_is_an_error(configured: list[int], to: list[int] | None) -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [*configured])

    with pytest.raises(ValueError, match="no destination"):
        asyncio.run(notifier.send("hello", to=to))

    assert sender.delivered == []


@pytest.mark.parametrize("to", ["222", b"222"])
def test_a_string_destination_is_rejected(to: str | bytes) -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [111])

    with pytest.raises(TypeError):
        asyncio.run(notifier.send("hello", to=to))

    assert sender.delivered == []


def test_an_invalid_item_stops_everything() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender)

    with pytest.raises(ValidationError):
        asyncio.run(notifier.send("hello", to=[111, "abc"]))

    assert sender.delivered == []


def test_failures_are_labelled_by_position_in_to() -> None:
    sender = FakeSender(failing={333: permanent("blocked")})
    notifier = make_notifier(sender, [111])

    with pytest.raises(NotificationError, match=r"chats: 2/2$"):
        asyncio.run(notifier.send("hello", to=[222, 333]))


def test_chat_ids_passed_in_to_never_reach_logs_or_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    sender = FakeSender(script={-100222: [transient()]}, failing={333444: permanent("blocked")})
    notifier = make_notifier(sender)

    with pytest.raises(NotificationError) as excinfo:
        asyncio.run(notifier.send("hello", to=[111222, -100222, 333444]))

    output = "\n".join([*caplog.messages, str(excinfo.value)])
    assert "chat=3/3" in output
    for digits in ("111222", "100222", "333444"):
        assert digits not in output


# ---- lifecycle ----


def test_async_with_closes_the_sender() -> None:
    sender = FakeSender()

    async def scenario() -> None:
        async with make_notifier(sender, [1]) as notifier:
            await notifier.send("hello")
            raise RuntimeError("body failed")

    with pytest.raises(RuntimeError, match="body failed"):
        asyncio.run(scenario())

    assert sender.delivered == [(1, "hello", None)]
    assert sender.closed


def test_without_arguments_it_loads_the_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")

    assert TelegramNotifier(sender=FakeSender()).config.chat_ids == []


def test_delivers_through_the_real_sender(fake_telegram: str) -> None:
    config = BotConfig(bot_token="123:abc", chat_ids=[1])
    sender = TelegramHttpxSender("123:abc", base_url=fake_telegram)

    async def scenario() -> None:
        async with TelegramNotifier(config, sender) as notifier:
            await notifier.send("hello")

    asyncio.run(scenario())


@pytest.mark.parametrize("to", [True, {"chat_id": 5}, 2.0, bytearray(b"22")])
def test_an_unsupported_destination_type_is_rejected(to: object) -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [111])

    with pytest.raises(TypeError, match="`to` takes"):
        asyncio.run(notifier.send("hello", to=to))

    assert sender.delivered == []


def test_a_boolean_inside_to_stops_everything() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender)

    with pytest.raises(ValidationError):
        asyncio.run(notifier.send("hello", to=[111, True]))

    assert sender.delivered == []


def test_logs_say_why_telegram_refused_without_naming_the_chat(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reason = "telegram answered 400: message thread not found in -100222"
    sender = FakeSender(script={1: [transient(reason)]}, failing={2: permanent(reason)})
    notifier = make_notifier(sender, [1, 2])

    with pytest.raises(NotificationError):
        asyncio.run(notifier.send("hello"))

    failures = [m for m in caplog.messages if m.startswith("telegram send failed")]
    assert len(failures) == 2
    assert all("400: message thread not found in <id>" in m for m in failures)
    assert "100222" not in "\n".join(caplog.messages)


def test_logs_name_only_the_type_of_other_errors(caplog: pytest.LogCaptureFixture) -> None:
    notifier = make_notifier(FakeSender(failing={1: RuntimeError("secret detail")}), [1])

    with pytest.raises(NotificationError):
        asyncio.run(notifier.send("hello"))

    assert "error=RuntimeError" in caplog.text
    assert "secret detail" not in caplog.text


def test_send_after_aclose_is_an_error() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender, [1])

    async def scenario() -> None:
        await notifier.aclose()
        await notifier.send("hello")

    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(scenario())

    assert sender.delivered == []


def test_aclose_closes_the_sender_only_once() -> None:
    closes: list[None] = []

    class CloseCounter(FakeSender):
        async def aclose(self) -> None:
            closes.append(None)

    notifier = make_notifier(CloseCounter(), [1])

    async def scenario() -> None:
        await notifier.aclose()
        await notifier.aclose()

    asyncio.run(scenario())

    assert len(closes) == 1
