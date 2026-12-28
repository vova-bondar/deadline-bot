from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class Source(StrEnum):
    MANUAL = "manual"
    ICAL = "ical"


@dataclass(slots=True)
class User:
    chat_id: int
    timezone: str = "Europe/Moscow"
    morning_at: time | None = time(8, 0)
    last_morning: date | None = None
    muted: frozenset[timedelta] = frozenset()

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@dataclass(slots=True)
class Deadline:
    user_id: int
    title: str
    due_at: datetime
    course: str | None = None
    priority: Priority = Priority.NORMAL
    source: Source = Source.MANUAL
    done: bool = False
    id: int | None = None

    def __post_init__(self) -> None:
        if self.due_at.tzinfo is None:
            raise ValueError("due_at must be timezone-aware")
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("title must not be empty")

    def time_left(self, now: datetime) -> timedelta:
        return self.due_at - now

    def is_overdue(self, now: datetime) -> bool:
        return not self.done and self.due_at <= now


@dataclass(slots=True)
class Subscription:
    id: int
    user_id: int
    url: str
    synced_at: datetime | None = None
    only_deadlines: bool = False

    @property
    def import_prefix(self) -> str:
        return f"sub{self.id}:"


@dataclass(frozen=True, slots=True)
class DeadlineStats:
    on_time: int
    late: int
    missed: int
    upcoming: int

    @property
    def finished(self) -> int:
        return self.on_time + self.late + self.missed
