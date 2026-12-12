from datetime import UTC, datetime, timedelta

import pytest

from deadline_bot.models import Deadline, Priority, Source, User

NOW = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def make_deadline(**overrides) -> Deadline:
    fields = {"user_id": 1, "title": "Курсовая по матану", "due_at": NOW + timedelta(days=2)}
    return Deadline(**(fields | overrides))


def test_defaults():
    deadline = make_deadline()
    assert deadline.priority is Priority.NORMAL
    assert deadline.source is Source.MANUAL
    assert not deadline.done
    assert deadline.id is None


def test_title_is_stripped():
    assert make_deadline(title="  Лаба 3  ").title == "Лаба 3"


def test_empty_title_rejected():
    with pytest.raises(ValueError):
        make_deadline(title="   ")


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        make_deadline(due_at=datetime(2026, 12, 14, 18, 0))


def test_time_left():
    assert make_deadline().time_left(NOW) == timedelta(days=2)


def test_overdue_only_when_not_done():
    past = make_deadline(due_at=NOW - timedelta(hours=1))
    assert past.is_overdue(NOW)
    past.done = True
    assert not past.is_overdue(NOW)
    assert not make_deadline().is_overdue(NOW)


def test_user_timezone():
    assert User(chat_id=42).tz.key == "Europe/Moscow"
