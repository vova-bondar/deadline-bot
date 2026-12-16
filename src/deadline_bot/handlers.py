from collections.abc import Callable
from datetime import datetime

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from deadline_bot.commands import ADD_USAGE, CommandError, parse_add
from deadline_bot.config import Settings
from deadline_bot.formatting import format_deadline, format_list
from deadline_bot.models import Deadline, User
from deadline_bot.storage import Storage

Clock = Callable[[], datetime]

router = Router()

HELP_TEXT = (
    "Я слежу за учебными дедлайнами и напоминаю о них заранее.\n\n"
    "/add — добавить дедлайн\n"
    "/list — ближайшие дедлайны\n"
    "/week — что сдавать на этой неделе\n"
    "/help — эта подсказка\n\n" + ADD_USAGE
)


async def ensure_user(db: Storage, chat_id: int, settings: Settings) -> User:
    user = await db.get_user(chat_id)
    if user is None:
        user = User(chat_id=chat_id, timezone=settings.tz)
        await db.save_user(user)
    return user


@router.message(CommandStart())
async def start(message: Message, db: Storage, settings: Settings) -> None:
    await ensure_user(db, message.chat.id, settings)
    await message.answer("Привет! " + HELP_TEXT)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("add"))
async def add(
    message: Message, command: CommandObject, db: Storage, settings: Settings, clock: Clock
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock().astimezone(user.tz)
    try:
        parsed = parse_add(command.args or "", now)
    except CommandError as error:
        await message.answer(str(error))
        return

    deadline = await db.add_deadline(
        Deadline(
            user_id=user.chat_id,
            title=parsed.title,
            due_at=parsed.due_at,
            priority=parsed.priority,
            course=parsed.course,
        )
    )
    await message.answer("Записал:\n" + format_deadline(deadline, user.tz, now))


@router.message(Command("list"))
async def list_command(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    overdue = await db.overdue(user.chat_id, now)
    upcoming = await db.upcoming(user.chat_id, now)

    parts = [format_list("Ближайшие дедлайны", upcoming, user.tz, now)]
    if overdue:
        parts.append(format_list("Просрочено", overdue, user.tz, now))
    await message.answer("\n\n".join(parts))


@router.message(Command("week"))
async def week(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    deadlines = await db.week_ahead(user.chat_id, now)
    await message.answer(format_list("На ближайшие 7 дней", deadlines, user.tz, now))
