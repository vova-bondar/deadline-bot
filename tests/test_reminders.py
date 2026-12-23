from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.models import Deadline, Priority
from deadline_bot.reminders import current_reminder, reminder_moments, reminder_text

DUE = datetime(2026, 12, 25, 20, 59, tzinfo=UTC)


def make_deadline(**extra) -> Deadline:
    return Deadline(id=1, user_id=1, title="Курсовая", due_at=DUE, **extra)


def test_reminder_moments():
    moments = [moment for _, moment in reminder_moments(make_deadline())]
    assert moments == [DUE - timedelta(days=3), DUE - timedelta(days=1), DUE - timedelta(hours=3)]


@pytest.mark.parametrize(
    ("before_due", "expected"),
    [
        (timedelta(days=4), None),
        (timedelta(days=3), timedelta(days=3)),
        (timedelta(days=2), timedelta(days=3)),
        (timedelta(hours=20), timedelta(days=1)),
        (timedelta(hours=1), timedelta(hours=3)),
        (timedelta(0), None),
        (-timedelta(hours=1), None),
    ],
)
def test_current_reminder_picks_latest_passed(before_due, expected):
    assert current_reminder(make_deadline(), DUE - before_due) == expected


def test_done_deadline_has_no_reminder():
    assert current_reminder(make_deadline(done=True), DUE - timedelta(hours=1)) is None


def test_reminder_text():
    deadline = make_deadline(course="Матан")
    text = reminder_text(deadline, timedelta(hours=3), ZoneInfo("Europe/Moscow"))
    assert text == "Напоминаю: Курсовая (Матан)\nСрок через 3 часа, пт 25.12 23:59."


def test_high_priority_gets_six_hour_reminder():
    deadline = make_deadline(priority=Priority.HIGH)
    assert current_reminder(deadline, DUE - timedelta(hours=5)) == timedelta(hours=6)
    assert current_reminder(make_deadline(), DUE - timedelta(hours=5)) == timedelta(days=1)
    assert "через 6 часов" in reminder_text(deadline, timedelta(hours=6), ZoneInfo("UTC"))
