from datetime import UTC, datetime, time, timedelta

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendMessage

from deadline_bot.models import Deadline, User
from deadline_bot.scheduler import (
    RecipientGone,
    run_once,
    send_due_reminders,
    send_morning_summaries,
)
from deadline_bot.telegram import make_sender

METHOD = SendMessage(chat_id=1, text="x")
DUE = datetime(2027, 1, 10, 20, 59, tzinfo=UTC)


class FakeBot:
    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append((chat_id, text))


async def test_sender_waits_on_flood_limit(monkeypatch):
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("deadline_bot.telegram.asyncio.sleep", fake_sleep)
    bot = FakeBot(TelegramRetryAfter(method=METHOD, message="flood", retry_after=3))
    await make_sender(bot)(1, "привет")
    assert waits == [3]
    assert bot.sent == [(1, "привет")]


async def test_sender_reports_blocked_chat():
    bot = FakeBot(TelegramForbiddenError(method=METHOD, message="bot was blocked by the user"))
    with pytest.raises(RecipientGone):
        await make_sender(bot)(1, "привет")


async def blocked(chat_id: int, text: str) -> None:
    raise RecipientGone(chat_id)


async def test_blocked_chat_does_not_get_retried(storage):
    deadline = await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=DUE))
    now = DUE - timedelta(hours=2)
    assert await send_due_reminders(storage, blocked, now) == 0
    assert await storage.was_reminded(deadline, timedelta(hours=3))


async def test_blocked_chat_loses_morning_summary(storage):
    await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=DUE))
    morning = datetime(2027, 1, 8, 6, 0, tzinfo=UTC)
    await send_morning_summaries(storage, blocked, morning)
    assert (await storage.get_user(1)).morning_at is None


async def test_run_once_with_everything(storage):
    await storage.save_user(User(chat_id=1, morning_at=time(8, 0)))
    await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=DUE))
    bot = FakeBot()

    async def fetch(url: str) -> bytes:
        raise AssertionError("no subscriptions, nothing to fetch")

    await run_once(storage, make_sender(bot), fetch, DUE - timedelta(hours=2))
    assert len(bot.sent) == 2
