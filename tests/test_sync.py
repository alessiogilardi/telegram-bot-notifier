# pyright: reportCallIssue=false, reportArgumentType=false
# pydantic-settings fills the fields from env/YAML, which pyright cannot see.
import asyncio

import pytest
from fakes import FakeSender, SleepRecorder

from telegram_bot_notifier.config import BotConfig
from telegram_bot_notifier.exceptions import NotificationError
from telegram_bot_notifier.sync import TelegramNotifierSync


def make_notifier(sender: FakeSender) -> TelegramNotifierSync:
    config = BotConfig(bot_token="123:abc", chat_ids=[111])
    return TelegramNotifierSync(config, sender, SleepRecorder())


class LoopRecorder(FakeSender):
    def __init__(self) -> None:
        super().__init__()
        self.loops: list[asyncio.AbstractEventLoop] = []

    async def send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None:
        self.loops.append(asyncio.get_running_loop())
        await super().send_message(chat_id, text, topic_id)


class CloseCounter(FakeSender):
    closes = 0

    async def aclose(self) -> None:
        self.closes += 1


def test_with_sends_and_closes() -> None:
    sender = FakeSender()

    with make_notifier(sender) as notifier:
        notifier.send("first")
        notifier.send("second", to=-222)

    assert sender.delivered == [(111, "first", None), (-222, "second", None)]
    assert sender.closed


def test_without_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    sender = FakeSender()

    with TelegramNotifierSync(sender=sender) as notifier:
        notifier.send("hello", to=111)

    assert sender.delivered == [(111, "hello", None)]


def test_every_send_runs_on_the_same_loop() -> None:
    sender = LoopRecorder()

    with make_notifier(sender) as notifier:
        notifier.send("first")
        notifier.send("second")

    assert len(sender.loops) == 2
    assert sender.loops[0] is sender.loops[1]


def test_errors_propagate_and_the_sender_is_still_closed() -> None:
    sender = FakeSender(failing={111: RuntimeError("blocked")})

    with pytest.raises(NotificationError), make_notifier(sender) as notifier:
        notifier.send("hello")

    assert sender.closed


def test_close_is_idempotent() -> None:
    sender = CloseCounter()
    notifier = make_notifier(sender)

    notifier.close()
    notifier.close()

    assert sender.closes == 1


def test_send_after_close_is_an_error() -> None:
    sender = FakeSender()
    notifier = make_notifier(sender)
    notifier.close()

    with pytest.raises(RuntimeError, match="closed"):
        notifier.send("hello")

    assert sender.delivered == []


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_inside_a_running_loop_it_points_to_the_async_class() -> None:
    sender = FakeSender()

    async def scenario() -> None:
        with make_notifier(sender) as notifier:
            notifier.send("hello")

    with pytest.raises(RuntimeError, match="use TelegramNotifier"):
        asyncio.run(scenario())

    assert sender.delivered == []
