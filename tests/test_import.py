from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from aiogram.filters import CommandObject

from deadline_bot.config import Settings
from deadline_bot.handlers import import_and_reply, import_command
from deadline_bot.importer import import_calendar, normalize_url, split_import_args
from deadline_bot.models import Source, User
from tests.fakes import FakeMessage

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=MSK)
FIXTURE = (Path(__file__).parent / "fixtures" / "study.ics").read_bytes()
SETTINGS = Settings(_env_file=None)


def clock() -> datetime:
    return NOW


async def test_import_adds_events_once(storage):
    user = User(chat_id=1)
    first = await import_calendar(storage, user, FIXTURE, NOW)
    second = await import_calendar(storage, user, FIXTURE, NOW)

    assert first.added == first.total == 7
    assert second.added == 0
    deadlines = await storage.user_deadlines(1)
    assert len(deadlines) == 7
    assert all(d.source is Source.ICAL for d in deadlines)


async def test_reimport_updates_moved_event(storage):
    user = User(chat_id=1)
    await import_calendar(storage, user, FIXTURE, NOW)
    moved = FIXTURE.replace(b"20270115T235900", b"20270117T120000")
    await import_calendar(storage, user, moved, NOW)

    [coursework] = [d for d in await storage.user_deadlines(1) if d.title == "Сдать курсовую"]
    assert coursework.due_at == datetime(2027, 1, 17, 12, 0, tzinfo=MSK)


async def test_reply_on_broken_file(storage):
    message = FakeMessage("")
    await import_and_reply(message, b"not a calendar", storage, SETTINGS, clock)
    assert message.answers[0].startswith("Не получилось")


async def test_import_by_url(storage):
    requested = []

    async def fetch(url: str) -> bytes:
        requested.append(url)
        return FIXTURE

    message = FakeMessage("/import")
    command = CommandObject(prefix="/", command="import", args="webcal://example.com/cal.ics")
    await import_command(message, command, storage, SETTINGS, clock, fetch)

    assert requested == ["https://example.com/cal.ics"]
    assert message.answers[0] == "Нашёл событий: 7, новых: 7."


async def test_import_by_url_network_error(storage):
    async def fetch(url: str) -> bytes:
        raise ConnectionError

    message = FakeMessage("/import")
    command = CommandObject(prefix="/", command="import", args="https://example.com/cal.ics")
    await import_command(message, command, storage, SETTINGS, clock, fetch)
    assert "Не смог скачать" in message.answers[0]


def test_normalize_url():
    assert normalize_url(" https://a.ru/x.ics ") == "https://a.ru/x.ics"
    with pytest.raises(ValueError):
        normalize_url("ftp://a.ru")


async def test_only_deadlines_filter(storage):
    data = FIXTURE.replace("Эссе по философии".encode(), "Пара по философии".encode())
    result = await import_calendar(storage, User(chat_id=1), data, NOW, only_deadlines=True)
    titles = {d.title for d in await storage.user_deadlines(1)}
    assert "Пара по философии" not in titles
    assert {"Сдать курсовую", "Домашка по матану", "Тест в LMS"} <= titles
    assert result.total == 6


def test_split_import_args():
    assert split_import_args("https://a.ru/c.ics дедлайны") == ("https://a.ru/c.ics", True)
    assert split_import_args("https://a.ru/c.ics") == ("https://a.ru/c.ics", False)
