from dataclasses import dataclass
from datetime import datetime

from deadline_bot.dates import DateParseError, parse_due
from deadline_bot.models import Priority

ADD_USAGE = (
    "Формат: /add название | срок | приоритет | предмет\n"
    "Приоритет и предмет можно не писать.\n"
    "Пример: /add Курсовая | пт 23:59 | высокий | Матан"
)

PRIORITY_WORDS = {
    "низкий": Priority.LOW,
    "low": Priority.LOW,
    "обычный": Priority.NORMAL,
    "normal": Priority.NORMAL,
    "высокий": Priority.HIGH,
    "важно": Priority.HIGH,
    "high": Priority.HIGH,
    "!": Priority.HIGH,
}


class CommandError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class AddCommand:
    title: str
    due_at: datetime
    priority: Priority = Priority.NORMAL
    course: str | None = None


def parse_add(args: str, now: datetime) -> AddCommand:
    parts = [part.strip() for part in args.split("|")]
    if len(parts) < 2 or len(parts) > 4:
        raise CommandError(ADD_USAGE)

    title, due_text, *rest = parts
    if not title:
        raise CommandError("Не хватает названия.\n" + ADD_USAGE)

    try:
        due_at = parse_due(due_text, now)
    except DateParseError as error:
        raise CommandError(f"Не понял срок «{due_text}»: {error}.\n{ADD_USAGE}") from error
    if due_at <= now:
        raise CommandError("Этот срок уже прошёл.")

    priority_text = rest[0] if rest else ""
    course = rest[1] if len(rest) > 1 else ""
    return AddCommand(
        title=title,
        due_at=due_at,
        priority=parse_priority(priority_text),
        course=course or None,
    )


def parse_priority(text: str) -> Priority:
    if not text:
        return Priority.NORMAL
    try:
        return PRIORITY_WORDS[text.lower()]
    except KeyError:
        raise CommandError(
            f"Не знаю приоритет «{text}». Можно: низкий, обычный, высокий."
        ) from None
