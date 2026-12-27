from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.ical import CalendarError, looks_like_deadline, parse_calendar, split_course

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


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Сдать курсовую", True),
        ("Контрольная по линалу", True),
        ("Экзамен", True),
        ("ДЗ 5", True),
        ("Quiz 3 due", True),
        ("Пара по матану", False),
        ("День рождения Пети", False),
    ],
)
def test_looks_like_deadline(title, expected):
    assert looks_like_deadline(title) is expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("[Матан] Домашка 3", ("Домашка 3", "Матан")),
        ("Физика: лабораторная 2", ("лабораторная 2", "Физика")),
        ("Сдать курсовую", ("Сдать курсовую", None)),
    ],
)
def test_split_course(title, expected):
    assert split_course(title) == expected


def test_course_from_categories():
    data = FIXTURE.replace(
        b"SUMMARY:",
        b"CATEGORIES:\xd0\x98\xd1\x81\xd1\x82\xd0\xbe\xd1\x80\xd0\xb8\xd1\x8f\r\nSUMMARY:",
        1,
    )
    [first] = [e for e in parse_calendar(data, MSK, NOW) if e.uid == "coursework@test"]
    assert first.course == "История"
