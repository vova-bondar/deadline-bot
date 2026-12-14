import re
from datetime import date, datetime, time, timedelta

DEFAULT_TIME = time(23, 59)

WEEKDAYS = {
    "пн": 0, "понедельник": 0,
    "вт": 1, "вторник": 1,
    "ср": 2, "среда": 2, "среду": 2,
    "чт": 3, "четверг": 3,
    "пт": 4, "пятница": 4, "пятницу": 4,
    "сб": 5, "суббота": 5, "субботу": 5,
    "вс": 6, "воскресенье": 6,
}  # fmt: skip

RELATIVE_DAYS = {"сегодня": 0, "завтра": 1, "послезавтра": 2}

UNITS = {
    "мин": timedelta(minutes=1),
    "час": timedelta(hours=1),
    "д": timedelta(days=1),
    "недел": timedelta(weeks=1),
}

TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})$")
DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2}|\d{4}))?$")
IN_RE = re.compile(r"через\s+(?:(\d+)\s+)?([а-я]+)$")


class DateParseError(ValueError):
    pass


def parse_due(text: str, now: datetime) -> datetime:
    text = " ".join(text.lower().split())
    if not text:
        raise DateParseError("пустая дата")

    if match := IN_RE.fullmatch(text):
        return now + parse_amount(match.group(1), match.group(2))

    day_part, _, time_part = text.rpartition(" ")
    if not day_part:
        day_part, time_part = text, ""

    clock = parse_time(time_part) if time_part else DEFAULT_TIME
    if clock is None:
        day_part, clock = text, DEFAULT_TIME

    day = parse_day(day_part, now, clock)
    return datetime.combine(day, clock, tzinfo=now.tzinfo)


def parse_amount(count: str | None, word: str) -> timedelta:
    for prefix, unit in UNITS.items():
        if word.startswith(prefix):
            return unit * int(count or 1)
    raise DateParseError(f"не понял единицу времени: {word}")


def parse_time(text: str) -> time | None:
    match = TIME_RE.fullmatch(text)
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        raise DateParseError(f"нет такого времени: {text}")
    return time(hours, minutes)


def parse_day(text: str, now: datetime, clock: time) -> date:
    today = now.date()
    if text in RELATIVE_DAYS:
        return today + timedelta(days=RELATIVE_DAYS[text])
    if text in WEEKDAYS:
        return next_weekday(WEEKDAYS[text], now, clock)
    if match := DATE_RE.fullmatch(text):
        return parse_calendar_date(match, now, clock)
    raise DateParseError(f"не понял дату: {text}")


def next_weekday(weekday: int, now: datetime, clock: time) -> date:
    days_ahead = (weekday - now.weekday()) % 7
    if days_ahead == 0 and clock <= now.time():
        days_ahead = 7
    return now.date() + timedelta(days=days_ahead)


def parse_calendar_date(match: re.Match[str], now: datetime, clock: time) -> date:
    day, month, year = int(match.group(1)), int(match.group(2)), match.group(3)
    explicit_year = year is not None
    if year is None:
        year = now.year
    elif len(year) == 2:
        year = 2000 + int(year)
    try:
        result = date(int(year), month, day)
    except ValueError as error:
        raise DateParseError(f"нет такой даты: {match.group(0)}") from error
    if not explicit_year and datetime.combine(result, clock, tzinfo=now.tzinfo) <= now:
        result = result.replace(year=result.year + 1)
    return result
