from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from deadline_bot.config import Settings
from deadline_bot.export import export_calendar
from deadline_bot.handlers import export
from deadline_bot.ical import parse_calendar
from deadline_bot.models import Deadline, Priority
from tests.fakes import FakeMessage

NOW = datetime(2026, 12, 28, 17, 0, tzinfo=UTC)
SETTINGS = Settings(_env_file=None)


def clock() -> datetime:
    return NOW


def test_export_round_trip():
    deadlines = [
        Deadline(id=1, user_id=1, title="Курсовая", course="Матан", due_at=NOW + timedelta(days=3)),
        Deadline(
            id=2, user_id=1, title="Экзамен", priority=Priority.HIGH, due_at=NOW + timedelta(days=9)
        ),
    ]
    data = export_calendar(deadlines, NOW)
    events = parse_calendar(data, ZoneInfo("Europe/Moscow"), NOW)

    assert [(e.uid, e.title, e.course) for e in events] == [
        ("deadline-1@deadline-bot", "Курсовая", "Матан"),
        ("deadline-2@deadline-bot", "Экзамен", None),
    ]
    assert events[0].due_at == NOW + timedelta(days=3)
    assert b"PRIORITY:1" in data
    assert b"BEGIN:VALARM" in data


async def test_export_command_sends_file(storage):
    await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=NOW + timedelta(days=1)))
    await storage.add_deadline(
        Deadline(user_id=1, title="Сдано", due_at=NOW + timedelta(days=1), done=True)
    )
    message = FakeMessage("/export")
    await export(message, storage, SETTINGS, clock)

    [document] = message.documents
    assert document.filename == "deadlines.ics"
    assert b"SUMMARY:\xd0\x9b\xd0\xb0\xd0\xb1\xd0\xb0" in document.data
    assert "Дедлайнов в файле: 1" in message.answers[0]


async def test_export_with_nothing(storage):
    message = FakeMessage("/export")
    await export(message, storage, SETTINGS, clock)
    assert message.documents == []
    assert message.answers[0].startswith("Выгружать нечего")
