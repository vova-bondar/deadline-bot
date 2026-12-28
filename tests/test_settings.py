from datetime import UTC, datetime, timedelta

import pytest
from aiogram.filters import CommandObject

from deadline_bot.commands import CommandError, parse_offsets, parse_timezone
from deadline_bot.config import Settings
from deadline_bot.handlers import mute, settings_command, timezone_command, unmute
from deadline_bot.models import Deadline
from deadline_bot.reminders import current_reminder
from deadline_bot.scheduler import send_due_reminders
from tests.fakes import FakeMessage, Outbox

SETTINGS = Settings(_env_file=None)
DUE = datetime(2027, 1, 10, 20, 59, tzinfo=UTC)


def command(name: str, args: str | None) -> CommandObject:
    return CommandObject(prefix="/", command=name, args=args)


def test_parse_timezone():
    assert parse_timezone("Новосибирск") == "Asia/Novosibirsk"
    assert parse_timezone("Europe/Samara") == "Europe/Samara"
    with pytest.raises(CommandError):
        parse_timezone("Марс")


def test_parse_offsets():
    assert parse_offsets("3д, 3ч") == {timedelta(days=3), timedelta(hours=3)}
    with pytest.raises(CommandError):
        parse_offsets("неделя")


def test_muted_offset_is_skipped():
    deadline = Deadline(id=1, user_id=1, title="Лаба", due_at=DUE)
    now = DUE - timedelta(days=2)
    assert current_reminder(deadline, now) == timedelta(days=3)
    assert current_reminder(deadline, now, frozenset({timedelta(days=3)})) is None


async def test_settings_shows_defaults(storage):
    message = FakeMessage("/settings")
    await settings_command(message, storage, SETTINGS)
    text = message.answers[0]
    assert "Europe/Moscow" in text
    assert "08:00" in text
    assert "за 3 дня: вкл" in text


async def test_timezone_command(storage):
    message = FakeMessage("/timezone")
    await timezone_command(message, command("timezone", "Екатеринбург"), storage, SETTINGS)
    assert (await storage.get_user(1)).timezone == "Asia/Yekaterinburg"


async def test_mute_and_unmute_persist(storage):
    await mute(FakeMessage(""), command("mute", "3д 3ч"), storage, SETTINGS)
    assert (await storage.get_user(1)).muted == {timedelta(days=3), timedelta(hours=3)}

    await unmute(FakeMessage(""), command("unmute", "3ч"), storage, SETTINGS)
    assert (await storage.get_user(1)).muted == {timedelta(days=3)}


async def test_scheduler_respects_muted(storage):
    await mute(FakeMessage(""), command("mute", "3д"), storage, SETTINGS)
    await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=DUE))
    outbox = Outbox()
    assert await send_due_reminders(storage, outbox, DUE - timedelta(days=2)) == 0
    assert await send_due_reminders(storage, outbox, DUE - timedelta(hours=20)) == 1
