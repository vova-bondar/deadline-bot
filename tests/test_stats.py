from datetime import UTC, datetime, timedelta

from deadline_bot.config import Settings
from deadline_bot.handlers import stats_command
from deadline_bot.models import Deadline
from tests.fakes import FakeMessage

NOW = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)
DAY = timedelta(days=1)
SETTINGS = Settings(_env_file=None)


def clock() -> datetime:
    return NOW


async def add(storage, title: str, due_at: datetime) -> Deadline:
    return await storage.add_deadline(Deadline(user_id=1, title=title, due_at=due_at))


async def test_stats_counts(storage):
    on_time = await add(storage, "Вовремя", NOW - 5 * DAY)
    await storage.mark_done(on_time, NOW - 6 * DAY)
    late = await add(storage, "Поздно", NOW - 4 * DAY)
    await storage.mark_done(late, NOW - 3 * DAY)
    await add(storage, "Не сдано", NOW - 2 * DAY)
    await add(storage, "Давно", NOW - 60 * DAY)
    await add(storage, "Впереди", NOW + 2 * DAY)

    stats = await storage.stats(1, NOW - 30 * DAY, NOW)
    assert (stats.on_time, stats.late, stats.missed, stats.upcoming) == (1, 1, 1, 1)

    message = FakeMessage("/stats")
    await stats_command(message, storage, SETTINGS, clock)
    assert "Сдано вовремя: 1" in message.answers[0]
    assert "Вовремя: 33%" in message.answers[0]


async def test_stats_empty_month(storage):
    await add(storage, "Впереди", NOW + 2 * DAY)
    message = FakeMessage("/stats")
    await stats_command(message, storage, SETTINGS, clock)
    assert message.answers[0] == "За последние 30 дней сроков не было. Впереди дедлайнов: 1."
