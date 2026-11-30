# pyright: reportCallIssue=false, reportArgumentType=false
# pydantic-settings fills the fields from env/YAML, which pyright cannot see.
"""The library is usable with pywire without depending on it: the app does the wiring."""

import asyncio
from typing import Protocol

import pytest
from fakes import FakeSender
from pywire import Autowired, Container

from telegram_bot_notifier import BotConfig, TelegramNotifier


class Notifier(Protocol):
    """An application's own port."""

    async def send(self, text: str) -> None: ...


class Consumer:
    notifier: Autowired[TelegramNotifier]


@pytest.fixture(autouse=True)
def telegram_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "111")


def test_wired_under_the_notifier_class() -> None:
    sender = FakeSender()
    container = Container()
    container.register(BotConfig)
    container.register_async_resource(
        TelegramNotifier, lambda: TelegramNotifier(container.resolve(BotConfig), sender)
    )
    container.register(Consumer)

    async def scenario() -> None:
        async with container.lifespan():
            await container.resolve(Consumer).notifier.send("hello")

    asyncio.run(scenario())

    assert sender.delivered == [(111, "hello", None)]
    assert sender.closed


def test_wired_under_an_application_protocol() -> None:
    sender = FakeSender()
    container = Container()
    container.register(BotConfig)
    container.register_async_resource(
        Notifier, lambda: TelegramNotifier(container.resolve(BotConfig), sender)
    )

    async def scenario() -> None:
        async with container.lifespan():
            await container.resolve(Notifier).send("hello")

    asyncio.run(scenario())

    assert sender.delivered == [(111, "hello", None)]
    assert sender.closed
