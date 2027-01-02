import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

from deadline_bot.scheduler import RecipientGone, Send

log = logging.getLogger(__name__)


def make_sender(bot: Bot) -> Send:
    async def send(chat_id: int, text: str) -> None:
        try:
            await bot.send_message(chat_id, text)
        except TelegramRetryAfter as error:
            log.warning(
                "telegram asks to wait %s s before sending to %s", error.retry_after, chat_id
            )
            await asyncio.sleep(error.retry_after)
            await bot.send_message(chat_id, text)
        except TelegramForbiddenError as error:
            raise RecipientGone(chat_id) from error

    return send
