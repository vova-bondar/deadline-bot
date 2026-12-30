from datetime import UTC, datetime, timedelta

from aiogram.filters import CommandObject

from deadline_bot.app import build_dispatcher
from deadline_bot.config import Settings
from deadline_bot.handlers import (
    DeadlineAction,
    add,
    deadline_button,
    delete,
    done,
    edit,
    help_command,
    list_command,
    morning,
    start,
    week,
)
from deadline_bot.models import Deadline, Priority, User
from tests.fakes import FakeCallback, FakeChat, FakeMessage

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


def test_dispatcher_has_dependencies():
    storage = object()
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


def args(command: str, value: str | None) -> CommandObject:
    return CommandObject(prefix="/", command=command, args=value)


async def saved(storage, user_id: int = 1) -> Deadline:
    deadline = Deadline(user_id=user_id, title="Лаба", due_at=NOW + timedelta(days=2))
    return await storage.add_deadline(deadline)


async def test_done_marks_deadline(storage):
    deadline = await saved(storage)
    message = FakeMessage("/done")
    await done(message, args("done", str(deadline.id)), db=storage, clock=clock)
    assert (await storage.get_deadline(deadline.id)).done
    assert "Лаба" in message.answers[0]


async def test_delete_removes_deadline(storage):
    deadline = await saved(storage)
    await delete(FakeMessage("/delete"), args("delete", str(deadline.id)), db=storage, clock=clock)
    assert await storage.get_deadline(deadline.id) is None


async def test_cannot_touch_someone_elses_deadline(storage):
    await storage.save_user(User(chat_id=2))
    foreign = await saved(storage, user_id=2)
    message = FakeMessage("/delete")
    await delete(message, args("delete", str(foreign.id)), db=storage, clock=clock)
    assert await storage.get_deadline(foreign.id) is not None
    assert "нет" in message.answers[0]


async def test_edit_moves_due(storage):
    deadline = await saved(storage)
    message = FakeMessage("/edit")
    await edit(
        message,
        args("edit", f"{deadline.id} приоритет высокий"),
        db=storage,
        settings=SETTINGS,
        clock=clock,
    )
    assert (await storage.get_deadline(deadline.id)).priority is Priority.HIGH
    assert message.answers[0].startswith("Обновил")


async def test_add_reply_has_buttons(storage):
    message = FakeMessage("/add")
    await add(message, add_command("Лаба | завтра"), db=storage, settings=SETTINGS, clock=clock)
    [deadline] = await storage.user_deadlines(1)
    buttons = message.markups[0].inline_keyboard[0]
    assert [button.text for button in buttons] == ["Готово", "Удалить"]
    assert buttons[0].callback_data == f"deadline:done:{deadline.id}"


async def test_done_button(storage):
    deadline = await saved(storage)
    callback = FakeCallback()
    await deadline_button(
        callback, DeadlineAction(action="done", deadline_id=deadline.id), db=storage, clock=clock
    )
    assert (await storage.get_deadline(deadline.id)).done
    assert callback.message.text.startswith("Отметил")
    assert callback.answered


async def test_delete_button(storage):
    deadline = await saved(storage)
    callback = FakeCallback()
    await deadline_button(
        callback, DeadlineAction(action="delete", deadline_id=deadline.id), db=storage, clock=clock
    )
    assert await storage.get_deadline(deadline.id) is None


async def test_morning_command(storage):
    message = FakeMessage("/morning")
    await morning(message, args("morning", "7:45"), db=storage, settings=SETTINGS)
    assert (await storage.get_user(1)).morning_at.strftime("%H:%M") == "07:45"

    await morning(message, args("morning", "выкл"), db=storage, settings=SETTINGS)
    assert (await storage.get_user(1)).morning_at is None
    assert message.answers[-1] == "Утреннюю сводку отключил."
