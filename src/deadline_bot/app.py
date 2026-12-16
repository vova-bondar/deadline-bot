import asyncio
import logging
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from deadline_bot.config import Settings
from deadline_bot.handlers import Clock, router
from deadline_bot.storage import Storage, sqlite_path

BOT_COMMANDS = [
    BotCommand(command="add", description="Добавить дедлайн"),
    BotCommand(command="list", description="Ближайшие дедлайны"),
    BotCommand(command="week", description="Дедлайны на неделю"),
    BotCommand(command="help", description="Подсказка"),
]


def utc_now() -> datetime:
    return datetime.now(UTC)


def build_dispatcher(storage: Storage, settings: Settings, clock: Clock = utc_now) -> Dispatcher:
    dispatcher = Dispatcher(db=storage, settings=settings, clock=clock)
    dispatcher.include_router(router)
    return dispatcher


async def run(settings: Settings) -> None:
    bot = Bot(token=settings.require_token())
    async with Storage(sqlite_path(settings.database_url)) as storage:
        dispatcher = build_dispatcher(storage, settings)
        await bot.set_my_commands(BOT_COMMANDS)
        await dispatcher.start_polling(bot)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(Settings()))
