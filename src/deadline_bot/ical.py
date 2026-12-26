from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from icalendar import Calendar

ALL_DAY_TIME = time(23, 59)
DEFAULT_WINDOW = timedelta(days=120)


class CalendarError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    uid: str
    title: str
    due_at: datetime


def parse_calendar(
    data: bytes, tz: ZoneInfo, now: datetime, window: timedelta = DEFAULT_WINDOW
) -> list[CalendarEvent]:
    try:
        calendar = Calendar.from_ical(data)
    except ValueError as error:
        raise CalendarError("это не похоже на файл календаря .ics") from error

    end = now + window
    events: list[CalendarEvent] = []
    for component in calendar.walk():
        if component.name not in ("VEVENT", "VTODO") or component.get("STATUS") == "CANCELLED":
            continue
        due = component.get("DUE") if component.name == "VTODO" else component.get("DTSTART")
        if due is None:
            continue
        uid = str(component.get("UID", ""))
        title = str(component.get("SUMMARY", "")).strip() or "Без названия"
        first = to_aware(due.dt, tz)
        for moment in occurrences(component, first, now, end):
            events.append(
                CalendarEvent(uid=occurrence_uid(uid, moment, first), title=title, due_at=moment)
            )
    return sorted(events, key=lambda event: event.due_at)


def to_aware(value: date | datetime, tz: ZoneInfo) -> datetime:
    if not isinstance(value, datetime):
        return datetime.combine(value, ALL_DAY_TIME, tzinfo=tz)
    if value.tzinfo is None:
        return value.replace(tzinfo=tz)
    return value


def occurrences(component, first: datetime, now: datetime, end: datetime) -> list[datetime]:
    rule = component.get("RRULE")
    if rule is None:
        return [first] if now < first <= end else []
    rule_set = rrulestr(rule.to_ical().decode(), dtstart=first, forceset=True)
    for excluded in exdates(component, first.tzinfo):
        rule_set.exdate(excluded)
    return [moment for moment in rule_set.between(now, end, inc=True) if moment > now]


def exdates(component, tz) -> list[datetime]:
    raw = component.get("EXDATE")
    if raw is None:
        return []
    groups = raw if isinstance(raw, list) else [raw]
    return [to_aware(item.dt, tz) for group in groups for item in group.dts]


def occurrence_uid(uid: str, moment: datetime, first: datetime) -> str:
    return uid if moment == first else f"{uid}/{moment:%Y%m%d}"
