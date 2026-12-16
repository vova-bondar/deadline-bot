from datetime import UTC, datetime, timedelta

from aiogram.filters import CommandObject

from deadline_bot.app import build_dispatcher
from deadline_bot.config import Settings
from deadline_bot.handlers import add, help_command, list_command, start, week
from deadline_bot.models import Deadline, Priority
from tests.fakes import FakeChat, FakeMessage

SETTINGS = Settings(_env_file=None, tz="Asia/Yekaterinburg")


async def test_start_registers_new_user(storage):
    message = FakeMessage("/start", chat=FakeChat(id=77))
    await start(message, db=storage, settings=SETTINGS)

    user = await storage.get_user(77)
    assert user.timezone == "Asia/Yekaterinburg"
    assert "/add" in message.answers[0]


async def test_start_keeps_existing_user(storage):
    message = FakeMessage("/start", chat=FakeChat(id=1))
    await start(message, db=storage, settings=SETTINGS)
    assert (await storage.get_user(1)).timezone == "Europe/Moscow"


async def test_help_lists_commands():
    message = FakeMessage("/help")
    await help_command(message)
    assert all(command in message.answers[0] for command in ("/add", "/list", "/week"))


def test_dispatcher_has_dependencies(storage):
    dispatcher = build_dispatcher(storage, SETTINGS)
    assert dispatcher["db"] is storage
    assert dispatcher["settings"] is SETTINGS


NOW = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)


def clock() -> datetime:
    return NOW


def add_command(args: str | None) -> CommandObject:
    return CommandObject(prefix="/", command="add", args=args)


async def test_add_saves_deadline(storage):
    message = FakeMessage("/add")
    await add(
        message,
        add_command("Курсовая | пт 23:59 | высокий | Матан"),
        db=storage,
        settings=SETTINGS,
        clock=clock,
    )

    [deadline] = await storage.user_deadlines(1)
    assert deadline.title == "Курсовая"
    assert deadline.priority is Priority.HIGH
    assert message.answers[0].startswith("Записал:")


async def test_add_with_bad_args_explains_format(storage):
    message = FakeMessage("/add")
    await add(message, add_command(None), db=storage, settings=SETTINGS, clock=clock)
    assert "Формат" in message.answers[0]
    assert await storage.user_deadlines(1) == []


async def test_list_shows_upcoming_and_overdue(storage):
    await storage.add_deadline(Deadline(user_id=1, title="Лаба", due_at=NOW + timedelta(days=2)))
    await storage.add_deadline(Deadline(user_id=1, title="Эссе", due_at=NOW - timedelta(days=1)))

    message = FakeMessage("/list")
    await list_command(message, db=storage, settings=SETTINGS, clock=clock)
    answer = message.answers[0]
    assert "Лаба" in answer
    assert "Просрочено" in answer
    assert answer.index("Лаба") < answer.index("Эссе")


async def test_week_skips_far_deadlines(storage):
    await storage.add_deadline(Deadline(user_id=1, title="Скоро", due_at=NOW + timedelta(days=3)))
    await storage.add_deadline(Deadline(user_id=1, title="Потом", due_at=NOW + timedelta(days=20)))

    message = FakeMessage("/week")
    await week(message, db=storage, settings=SETTINGS, clock=clock)
    assert "Скоро" in message.answers[0]
    assert "Потом" not in message.answers[0]
