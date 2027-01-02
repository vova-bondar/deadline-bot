import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from deadline_bot.formatting import format_list
from deadline_bot.importer import Fetch, sync_subscription
from deadline_bot.reminders import REMINDER_OFFSETS, current_reminder, reminder_text
from deadline_bot.storage import Storage

Send = Callable[[int, str], Awaitable[None]]

log = logging.getLogger(__name__)

HORIZON = max(REMINDER_OFFSETS)


class RecipientGone(Exception):
    def __init__(self, chat_id: int) -> None:
        super().__init__(f"chat {chat_id} blocked the bot")
        self.chat_id = chat_id


SYNC_EVERY = timedelta(hours=6)


async def send_due_reminders(db: Storage, send: Send, now: datetime) -> int:
    sent = 0
    for deadline in await db.reminder_candidates(now, HORIZON):
        user = await db.get_user(deadline.user_id)
        if user is None:
            continue
        offset = current_reminder(deadline, now, user.muted)
        if offset is None or await db.was_reminded(deadline, offset):
            continue
        try:
            await send(user.chat_id, reminder_text(deadline, offset, user.tz))
        except RecipientGone:
            log.info("chat %s blocked the bot, reminder %s dropped", user.chat_id, deadline.id)
            await db.mark_reminded(deadline, offset, now)
            continue
        except Exception:
            log.exception("failed to send reminder for deadline %s", deadline.id)
            continue
        await db.mark_reminded(deadline, offset, now)
        sent += 1
    return sent


async def send_morning_summaries(db: Storage, send: Send, now: datetime) -> int:
    sent = 0
    for user in await db.users_with_morning():
        local = now.astimezone(user.tz)
        if local.time() < user.morning_at or user.last_morning == local.date():
            continue
        deadlines = await db.week_ahead(user.chat_id, now)
        if deadlines:
            try:
                await send(
                    user.chat_id,
                    format_list("Доброе утро! На этой неделе", deadlines, user.tz, now),
                )
            except RecipientGone:
                log.info("chat %s blocked the bot, morning summary turned off", user.chat_id)
                user.morning_at = None
                await db.save_user(user)
                continue
            except Exception:
                log.exception("failed to send morning summary to %s", user.chat_id)
                continue
            sent += 1
        user.last_morning = local.date()
        await db.save_user(user)
    return sent


async def sync_subscriptions(db: Storage, fetch: Fetch, now: datetime) -> int:
    synced = 0
    for subscription in await db.stale_subscriptions(now - SYNC_EVERY):
        try:
            await sync_subscription(db, subscription, fetch, now)
        except Exception:
            log.exception("failed to sync subscription %s", subscription.id)
            continue
        synced += 1
    return synced


async def run_background_jobs(
    db: Storage,
    send: Send,
    fetch: Fetch,
    clock: Callable[[], datetime],
    interval: timedelta = timedelta(minutes=1),
) -> None:
    while True:
        try:
            await run_once(db, send, fetch, clock())
        except Exception:
            log.exception("background jobs failed, retrying in %s", interval)
        await asyncio.sleep(interval.total_seconds())


async def run_once(db: Storage, send: Send, fetch: Fetch, now: datetime) -> None:
    await sync_subscriptions(db, fetch, now)
    sent = await send_due_reminders(db, send, now)
    sent += await send_morning_summaries(db, send, now)
    if sent:
        log.info("sent %d messages", sent)
