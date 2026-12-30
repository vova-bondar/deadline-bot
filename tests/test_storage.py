from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.models import Deadline, Priority, User
from deadline_bot.storage import Storage, sqlite_path

MSK = ZoneInfo("Europe/Moscow")
DUE = datetime(2026, 12, 20, 23, 59, tzinfo=MSK)


def make_deadline(title: str = "Курсовая", due_at: datetime = DUE, **extra) -> Deadline:
    return Deadline(user_id=1, title=title, due_at=due_at, **extra)


async def test_add_and_get(storage):
    saved = await storage.add_deadline(make_deadline(course="Матан", priority=Priority.HIGH))
    assert saved.id is not None

    loaded = await storage.get_deadline(saved.id)
    assert loaded.title == "Курсовая"
    assert loaded.course == "Матан"
    assert loaded.priority is Priority.HIGH
    assert loaded.due_at == DUE
    assert loaded.due_at.tzinfo == UTC


async def test_missing_deadline(storage):
    assert await storage.get_deadline(999) is None


async def test_user_deadlines_sorted_by_due(storage):
    await storage.add_deadline(make_deadline("Позже", DUE + timedelta(days=3)))
    await storage.add_deadline(make_deadline("Раньше", DUE))
    titles = [d.title for d in await storage.user_deadlines(1)]
    assert titles == ["Раньше", "Позже"]


async def test_update(storage):
    deadline = await storage.add_deadline(make_deadline())
    deadline.done = True
    deadline.due_at = DUE + timedelta(days=1)
    await storage.update_deadline(deadline)

    loaded = await storage.get_deadline(deadline.id)
    assert loaded.done
    assert loaded.due_at == DUE + timedelta(days=1)


async def test_delete(storage):
    deadline = await storage.add_deadline(make_deadline())
    assert await storage.delete_deadline(deadline.id)
    assert not await storage.delete_deadline(deadline.id)


async def test_save_user_updates_timezone(storage):
    await storage.save_user(User(chat_id=1, timezone="Asia/Novosibirsk"))
    assert (await storage.get_user(1)).timezone == "Asia/Novosibirsk"
    assert await storage.get_user(2) is None


async def test_schema_survives_reopen(tmp_path):
    path = tmp_path / "data.db"
    async with Storage(path) as first:
        await first.save_user(User(chat_id=1))
        await first.add_deadline(make_deadline())
    async with Storage(path) as second:
        assert len(await second.user_deadlines(1)) == 1


def test_sqlite_path():
    assert sqlite_path("sqlite:///deadlines.db") == "deadlines.db"
    assert sqlite_path("sqlite:///") == ":memory:"
    with pytest.raises(ValueError):
        sqlite_path("postgresql://localhost/db")


def test_postgres_placeholders():
    from deadline_bot.db import to_postgres

    assert to_postgres("SELECT * FROM t WHERE a = ? AND b = ?") == (
        "SELECT * FROM t WHERE a = $1 AND b = $2"
    )


def test_postgres_schema_uses_bigint():
    from deadline_bot.storage import schema_for

    schema = schema_for("postgres")
    assert "BIGSERIAL PRIMARY KEY" in schema
    assert "chat_id BIGINT PRIMARY KEY" in schema
    assert "AUTOINCREMENT" not in schema
