from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from deadline_bot.models import Deadline, Priority

WEEKDAY_NAMES = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]

PRIORITY_MARKS = {Priority.HIGH: " [важно]", Priority.NORMAL: "", Priority.LOW: " [не срочно]"}


def format_left(left: timedelta) -> str:
    if left <= timedelta(0):
        return "просрочено"
    hours = int(left.total_seconds() // 3600)
    if hours < 1:
        return f"через {int(left.total_seconds() // 60)} мин"
    if hours < 48:
        return f"через {hours} ч"
    return f"через {left.days} дн."


def format_due(due_at: datetime, tz: ZoneInfo) -> str:
    local = due_at.astimezone(tz)
    return f"{WEEKDAY_NAMES[local.weekday()]} {local:%d.%m %H:%M}"


def format_deadline(deadline: Deadline, tz: ZoneInfo, now: datetime) -> str:
    course = f" ({deadline.course})" if deadline.course else ""
    return (
        f"#{deadline.id} {deadline.title}{course}{PRIORITY_MARKS[deadline.priority]}\n"
        f"    {format_due(deadline.due_at, tz)}, {format_left(deadline.time_left(now))}"
    )


def format_list(title: str, deadlines: list[Deadline], tz: ZoneInfo, now: datetime) -> str:
    if not deadlines:
        return f"{title}: пусто."
    lines = [format_deadline(deadline, tz, now) for deadline in deadlines]
    return f"{title}:\n\n" + "\n".join(lines)
