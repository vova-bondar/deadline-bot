from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.ical import CalendarError, parse_calendar

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=MSK)
FIXTURE = (Path(__file__).parent / "fixtures" / "study.ics").read_bytes()


@pytest.fixture
def events():
    return {event.uid: event for event in parse_calendar(FIXTURE, MSK, NOW)}


def test_timezone_event(events):
    assert events["coursework@test"].due_at == datetime(2027, 1, 15, 23, 59, tzinfo=MSK)
    assert events["coursework@test"].title == "Сдать курсовую"


def test_all_day_event_ends_at_2359(events):
    assert events["essay@test"].due_at == datetime(2027, 1, 10, 23, 59, tzinfo=MSK)


def test_utc_event(events):
    assert events["utc@test"].due_at == datetime(2027, 1, 5, 9, 0, tzinfo=UTC)


def test_todo_uses_due(events):
    assert events["todo@test"].due_at == datetime(2027, 1, 20, 12, 0, tzinfo=MSK)


def test_past_and_cancelled_skipped(events):
    assert "old@test" not in events
    assert "cancelled@test" not in events


def test_recurring_event_expanded_without_exdate(events):
    weekly = sorted(uid for uid in events if uid.startswith("weekly@test"))
    assert weekly == ["weekly@test", "weekly@test/20270118", "weekly@test/20270125"]


def test_sorted_by_due():
    dues = [event.due_at for event in parse_calendar(FIXTURE, MSK, NOW)]
    assert dues == sorted(dues)


def test_not_a_calendar():
    with pytest.raises(CalendarError):
        parse_calendar(b"hello", MSK, NOW)
