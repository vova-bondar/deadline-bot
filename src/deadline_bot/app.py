import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from deadline_bot.config import Settings
from deadline_bot.handlers import Clock, router
from deadline_bot.importer import Fetch, fetch_url
from deadline_bot.scheduler import run_background_jobs
from deadline_bot.storage import Storage, database_target
from deadline_bot.telegram import make_sender

log = logging.getLogger(__name__)

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

BOT_COMMANDS = [
    BotCommand(command="add", description="Добавить дедлайн"),
    BotCommand(command="list", description="Ближайшие дедлайны"),
    BotCommand(command="week", description="Дедлайны на неделю"),
    BotCommand(command="import", description="Загрузить календарь .ics"),
    BotCommand(command="subscribe", description="Подписаться на календарь по ссылке"),
    BotCommand(command="stats", description="Статистика за месяц"),
    BotCommand(command="export", description="Выгрузить дедлайны в .ics"),
    BotCommand(command="settings", description="Настройки"),
    BotCommand(command="help", description="Подсказка"),
]


def utc_now() -> datetime:
    return datetime.now(UTC)


def build_dispatcher(
    storage: Storage, settings: Settings, clock: Clock = utc_now, fetch: Fetch = fetch_url
) -> Dispatcher:
    dispatcher = Dispatcher(db=storage, settings=settings, clock=clock, fetch=fetch)
    dispatcher.include_router(router)
    return dispatcher


async def run(settings: Settings) -> None:
    bot = Bot(token=settings.require_token())
    async with Storage(database_target(settings.database_url)) as storage:
        dispatcher = build_dispatcher(storage, settings)
        await bot.set_my_commands(BOT_COMMANDS)
        jobs = asyncio.create_task(
            run_background_jobs(storage, make_sender(bot), fetch_url, utc_now)
        )
        try:
            await dispatcher.start_polling(bot)
        finally:
            jobs.cancel()
            with suppress(asyncio.CancelledError):
                await jobs
            await bot.session.close()
            log.info("bot stopped")


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level, format=LOG_FORMAT)
    asyncio.run(run(settings))
