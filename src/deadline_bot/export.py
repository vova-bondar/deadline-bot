from datetime import UTC, datetime, timedelta

from icalendar import Alarm, Calendar, Event

from deadline_bot.models import Deadline, Priority

ICAL_PRIORITY = {Priority.HIGH: 1, Priority.NORMAL: 5, Priority.LOW: 9}


def export_calendar(deadlines: list[Deadline], now: datetime) -> bytes:
    calendar = Calendar()
    calendar.add("prodid", "-//deadline-bot//RU")
    calendar.add("version", "2.0")
    calendar.add("x-wr-calname", "Дедлайны")
    for deadline in deadlines:
        calendar.add_component(deadline_event(deadline, now))
    return calendar.to_ical()


def deadline_event(deadline: Deadline, now: datetime) -> Event:
    event = Event()
    event.add("uid", f"deadline-{deadline.id}@deadline-bot")
    event.add("dtstamp", now.astimezone(UTC))
    event.add("dtstart", deadline.due_at.astimezone(UTC))
    event.add("dtend", deadline.due_at.astimezone(UTC))
    event.add("summary", deadline.title)
    event.add("priority", ICAL_PRIORITY[deadline.priority])
    if deadline.course:
        event.add("categories", [deadline.course])

    alarm = Alarm()
    alarm.add("action", "DISPLAY")
    alarm.add("description", deadline.title)
    alarm.add("trigger", -timedelta(days=1))
    event.add_component(alarm)
    return event
