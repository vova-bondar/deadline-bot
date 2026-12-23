from dataclasses import dataclass
from datetime import datetime, time

from deadline_bot.dates import DateParseError, parse_due, parse_time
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


EDIT_USAGE = (
    "Формат: /edit номер срок <новый срок> или /edit номер приоритет <приоритет>\n"
    "Пример: /edit 3 срок пт 18:00"
)


@dataclass(frozen=True, slots=True)
class EditCommand:
    deadline_id: int
    due_at: datetime | None = None
    priority: Priority | None = None


def parse_id(args: str) -> int:
    text = args.strip().lstrip("#")
    if not text.isdigit():
        raise CommandError("Нужен номер дедлайна из /list, например: /done 3")
    return int(text)


def parse_edit(args: str, now: datetime) -> EditCommand:
    parts = args.split(maxsplit=2)
    if len(parts) < 3:
        raise CommandError(EDIT_USAGE)
    number, field, value = parts
    deadline_id = parse_id(number)

    match field.lower():
        case "срок":
            try:
                due_at = parse_due(value, now)
            except DateParseError as error:
                raise CommandError(f"Не понял срок «{value}»: {error}.") from error
            return EditCommand(deadline_id, due_at=due_at)
        case "приоритет":
            return EditCommand(deadline_id, priority=parse_priority(value))
    raise CommandError(EDIT_USAGE)


MORNING_OFF = {"выкл", "нет", "off"}


def parse_morning(args: str) -> time | None:
    text = args.strip().lower()
    if text in MORNING_OFF:
        return None
    try:
        clock = parse_time(text)
    except DateParseError as error:
        raise CommandError(str(error)) from error
    if clock is None:
        raise CommandError("Формат: /morning 8:30 или /morning выкл")
    return clock
