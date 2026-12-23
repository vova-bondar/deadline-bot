from datetime import UTC, datetime, timedelta

from deadline_bot.models import Deadline, User
from deadline_bot.storage import Storage

NOW = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
DAY = timedelta(days=1)


async def add(storage, title: str, due_at: datetime, **extra) -> Deadline:
    return await storage.add_deadline(Deadline(user_id=1, title=title, due_at=due_at, **extra))


async def test_mark_and_check(storage):
    deadline = await add(storage, "Лаба", NOW + DAY)
    assert not await storage.was_reminded(deadline, DAY)

    await storage.mark_reminded(deadline, DAY, NOW)
    await storage.mark_reminded(deadline, DAY, NOW)
    assert await storage.was_reminded(deadline, DAY)
    assert not await storage.was_reminded(deadline, timedelta(hours=3))


async def test_moved_deadline_is_reminded_again(storage):
    deadline = await add(storage, "Лаба", NOW + DAY)
    await storage.mark_reminded(deadline, DAY, NOW)

    deadline.due_at += timedelta(days=2)
    await storage.update_deadline(deadline)
    assert not await storage.was_reminded(deadline, DAY)


async def test_log_survives_reopen(tmp_path):
    path = tmp_path / "data.db"
    async with Storage(path) as first:
        await first.save_user(User(chat_id=1))
        deadline = await add(first, "Лаба", NOW + DAY)
        await first.mark_reminded(deadline, DAY, NOW)
    async with Storage(path) as second:
        assert await second.was_reminded(deadline, DAY)


async def test_deleting_deadline_clears_log(storage):
    deadline = await add(storage, "Лаба", NOW + DAY)
    await storage.mark_reminded(deadline, DAY, NOW)
    await storage.delete_deadline(deadline.id)
    cursor = await storage.db.execute("SELECT COUNT(*) FROM sent_reminders")
    assert (await cursor.fetchone())[0] == 0


async def test_reminder_candidates(storage):
    await add(storage, "Скоро", NOW + DAY)
    await add(storage, "Сдано", NOW + DAY, done=True)
    await add(storage, "Прошло", NOW - DAY)
    await add(storage, "Далеко", NOW + 10 * DAY)
    found = await storage.reminder_candidates(NOW, timedelta(days=3))
    assert [d.title for d in found] == ["Скоро"]
