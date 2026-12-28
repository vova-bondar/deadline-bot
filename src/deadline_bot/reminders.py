from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from deadline_bot.formatting import format_due
from deadline_bot.models import Deadline, Priority

REMINDER_OFFSETS = (timedelta(days=3), timedelta(days=1), timedelta(hours=3))
HIGH_PRIORITY_OFFSET = timedelta(hours=6)

OFFSET_NAMES = {
    timedelta(days=3): "через 3 дня",
    timedelta(days=1): "завтра в это время",
    HIGH_PRIORITY_OFFSET: "через 6 часов",
    timedelta(hours=3): "через 3 часа",
}


ALL_OFFSETS = (*REMINDER_OFFSETS, HIGH_PRIORITY_OFFSET)

OFFSET_LABELS = {
    timedelta(days=3): "за 3 дня",
    timedelta(days=1): "за день",
    HIGH_PRIORITY_OFFSET: "за 6 часов (для важных)",
    timedelta(hours=3): "за 3 часа",
}


def reminder_offsets(
    deadline: Deadline, muted: frozenset[timedelta] = frozenset()
) -> tuple[timedelta, ...]:
    offsets = REMINDER_OFFSETS
    if deadline.priority is Priority.HIGH:
        offsets = (*REMINDER_OFFSETS, HIGH_PRIORITY_OFFSET)
    return tuple(offset for offset in offsets if offset not in muted)


def reminder_moments(
    deadline: Deadline, muted: frozenset[timedelta] = frozenset()
) -> list[tuple[timedelta, datetime]]:
    return [(offset, deadline.due_at - offset) for offset in reminder_offsets(deadline, muted)]


def current_reminder(
    deadline: Deadline, now: datetime, muted: frozenset[timedelta] = frozenset()
) -> timedelta | None:
    if deadline.done or deadline.due_at <= now:
        return None
    passed = [offset for offset, moment in reminder_moments(deadline, muted) if moment <= now]
    return min(passed, default=None)


def reminder_text(deadline: Deadline, offset: timedelta, tz: ZoneInfo) -> str:
    course = f" ({deadline.course})" if deadline.course else ""
    return (
        f"Напоминаю: {deadline.title}{course}\n"
        f"Срок {OFFSET_NAMES[offset]}, {format_due(deadline.due_at, tz)}."
    )
