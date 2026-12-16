from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from deadline_bot.commands import ADD_USAGE
from deadline_bot.config import Settings
from deadline_bot.models import User
from deadline_bot.storage import Storage

router = Router()

HELP_TEXT = (
    "Я слежу за учебными дедлайнами и напоминаю о них заранее.\n\n"
    "/add — добавить дедлайн\n"
    "/list — ближайшие дедлайны\n"
    "/week — что сдавать на этой неделе\n"
    "/help — эта подсказка\n\n" + ADD_USAGE
)


@router.message(CommandStart())
async def start(message: Message, db: Storage, settings: Settings) -> None:
    chat_id = message.chat.id
    if await db.get_user(chat_id) is None:
        await db.save_user(User(chat_id=chat_id, timezone=settings.tz))
    await message.answer("Привет! " + HELP_TEXT)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(HELP_TEXT)
