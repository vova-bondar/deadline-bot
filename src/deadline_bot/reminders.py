from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from deadline_bot.formatting import format_due
from deadline_bot.models import Deadline

REMINDER_OFFSETS = (timedelta(days=3), timedelta(days=1), timedelta(hours=3))

OFFSET_NAMES = {
    timedelta(days=3): "через 3 дня",
    timedelta(days=1): "завтра в это время",
    timedelta(hours=3): "через 3 часа",
}


def reminder_moments(deadline: Deadline) -> list[tuple[timedelta, datetime]]:
    return [(offset, deadline.due_at - offset) for offset in REMINDER_OFFSETS]


def current_reminder(deadline: Deadline, now: datetime) -> timedelta | None:
    if deadline.done or deadline.due_at <= now:
        return None
    passed = [offset for offset, moment in reminder_moments(deadline) if moment <= now]
    return min(passed, default=None)


def reminder_text(deadline: Deadline, offset: timedelta, tz: ZoneInfo) -> str:
    course = f" ({deadline.course})" if deadline.course else ""
    return (
        f"Напоминаю: {deadline.title}{course}\n"
        f"Срок {OFFSET_NAMES[offset]}, {format_due(deadline.due_at, tz)}."
    )
