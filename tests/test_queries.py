from datetime import UTC, datetime, timedelta

import pytest

from deadline_bot.models import Deadline, Priority, User

NOW = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)


@pytest.fixture
async def filled(storage):
    async def add(title: str, offset: timedelta, **extra) -> None:
        await storage.add_deadline(Deadline(user_id=1, title=title, due_at=NOW + offset, **extra))

    await add("Просрочено", -timedelta(hours=2))
    await add("Сдано", timedelta(days=1), done=True)
    await add("Завтра обычный", timedelta(days=1))
    await add("Завтра важный", timedelta(days=1), priority=Priority.HIGH)
    await add("Через пять дней", timedelta(days=5))
    await add("Через две недели", timedelta(days=14))

    await storage.save_user(User(chat_id=2))
    await storage.add_deadline(Deadline(user_id=2, title="Чужой", due_at=NOW + timedelta(days=1)))
    return storage


def titles(deadlines: list[Deadline]) -> list[str]:
    return [d.title for d in deadlines]


async def test_upcoming_skips_done_overdue_and_other_users(filled):
    assert titles(await filled.upcoming(1, NOW)) == [
        "Завтра важный",
        "Завтра обычный",
        "Через пять дней",
        "Через две недели",
    ]


async def test_upcoming_limit(filled):
    assert len(await filled.upcoming(1, NOW, limit=2)) == 2


async def test_week_ahead(filled):
    assert titles(await filled.week_ahead(1, NOW)) == [
        "Завтра важный",
        "Завтра обычный",
        "Через пять дней",
    ]


async def test_due_within_day(filled):
    found = await filled.due_within(1, NOW, timedelta(days=1))
    assert titles(found) == ["Завтра важный", "Завтра обычный"]


async def test_overdue(filled):
    assert titles(await filled.overdue(1, NOW)) == ["Просрочено"]
