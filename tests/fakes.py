"""Test doubles shared by the notifier tests."""

import asyncio


class FakeSender:
    """Records messages.

    `failing`: chats that always raise. `script`: per-chat exceptions raised one per
    call, in order; once exhausted the chat delivers normally.
    """

    def __init__(
        self,
        failing: dict[int, Exception] | None = None,
        script: dict[int, list[Exception]] | None = None,
    ) -> None:
        self.failing = failing or {}
        self.script = {chat_id: list(errors) for chat_id, errors in (script or {}).items()}
        self.delivered: list[tuple[int, str, int | None]] = []
        self.attempts: dict[int, int] = {}
        self.closed = False

    async def send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None:
        await asyncio.sleep(0)
        self.attempts[chat_id] = self.attempts.get(chat_id, 0) + 1
        if chat_id in self.failing:
            raise self.failing[chat_id]
        if self.script.get(chat_id):
            raise self.script[chat_id].pop(0)
        self.delivered.append((chat_id, text, topic_id))

    async def aclose(self) -> None:
        self.closed = True


class SleepRecorder:
    """Stands in for `asyncio.sleep`: records the delays without waiting."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)
