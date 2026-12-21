import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from deadline_bot.reminders import REMINDER_OFFSETS, current_reminder, reminder_text
from deadline_bot.storage import Storage

Send = Callable[[int, str], Awaitable[None]]

log = logging.getLogger(__name__)

HORIZON = max(REMINDER_OFFSETS)


async def send_due_reminders(db: Storage, send: Send, now: datetime) -> int:
    sent = 0
    for deadline in await db.reminder_candidates(now, HORIZON):
        offset = current_reminder(deadline, now)
        if offset is None or await db.was_reminded(deadline, offset):
            continue
        user = await db.get_user(deadline.user_id)
        if user is None:
            continue
        try:
            await send(user.chat_id, reminder_text(deadline, offset, user.tz))
        except Exception:
            log.exception("failed to send reminder for deadline %s", deadline.id)
            continue
        await db.mark_reminded(deadline, offset, now)
        sent += 1
    return sent


async def run_reminders(
    db: Storage,
    send: Send,
    clock: Callable[[], datetime],
    interval: timedelta = timedelta(minutes=1),
) -> None:
    while True:
        sent = await send_due_reminders(db, send, clock())
        if sent:
            log.info("sent %d reminders", sent)
        await asyncio.sleep(interval.total_seconds())
