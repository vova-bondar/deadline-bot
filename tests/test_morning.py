from datetime import UTC, date, datetime, time, timedelta

import aiosqlite

from deadline_bot.models import Deadline, User
from deadline_bot.scheduler import send_morning_summaries
from deadline_bot.storage import Storage
from tests.fakes import Outbox

MORNING_UTC = datetime(2026, 12, 23, 5, 30, tzinfo=UTC)  # 08:30 по Москве


async def test_summary_sent_once_a_day(storage):
    await storage.add_deadline(
        Deadline(user_id=1, title="Лаба", due_at=MORNING_UTC + timedelta(days=2))
    )
    outbox = Outbox()

    assert await send_morning_summaries(storage, outbox, MORNING_UTC) == 1
    assert await send_morning_summaries(storage, outbox, MORNING_UTC + timedelta(hours=1)) == 0
    assert "Лаба" in outbox.messages[0][1]
    assert (await storage.get_user(1)).last_morning == date(2026, 12, 23)

    next_day = MORNING_UTC + timedelta(days=1)
    assert await send_morning_summaries(storage, outbox, next_day) == 1


async def test_not_before_chosen_time(storage):
    await storage.save_user(User(chat_id=1, morning_at=time(9, 0)))
    await storage.add_deadline(
        Deadline(user_id=1, title="Лаба", due_at=MORNING_UTC + timedelta(days=2))
    )
    assert await send_morning_summaries(storage, Outbox(), MORNING_UTC) == 0


async def test_empty_week_is_silent(storage):
    outbox = Outbox()
    assert await send_morning_summaries(storage, outbox, MORNING_UTC) == 0
    assert outbox.messages == []


async def test_disabled_summary(storage):
    await storage.save_user(User(chat_id=1, morning_at=None))
    assert await storage.users_with_morning() == []


async def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    async with aiosqlite.connect(path) as db:
        await db.execute("CREATE TABLE users (chat_id INTEGER PRIMARY KEY, timezone TEXT NOT NULL)")
        await db.execute("INSERT INTO users VALUES (5, 'Europe/Moscow')")
        await db.commit()

    async with Storage(path) as storage:
        assert (await storage.get_user(5)).morning_at == time(8, 0)
