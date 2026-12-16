from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from deadline_bot.formatting import format_deadline, format_left, format_list
from deadline_bot.models import Deadline, Priority

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)


def test_format_left():
    assert format_left(timedelta(minutes=-5)) == "просрочено"
    assert format_left(timedelta(minutes=40)) == "через 40 мин"
    assert format_left(timedelta(hours=30)) == "через 30 ч"
    assert format_left(timedelta(days=4, hours=3)) == "через 4 дн."


def test_format_deadline_in_user_timezone():
    deadline = Deadline(
        id=3,
        user_id=1,
        title="Курсовая",
        course="Матан",
        priority=Priority.HIGH,
        due_at=datetime(2026, 12, 18, 20, 59, tzinfo=UTC),
    )
    assert format_deadline(deadline, MSK, NOW) == (
        "#3 Курсовая (Матан) [важно]\n    пт 18.12 23:59, через 2 дн."
    )


def test_empty_list():
    assert format_list("На неделю", [], MSK, NOW) == "На неделю: пусто."
