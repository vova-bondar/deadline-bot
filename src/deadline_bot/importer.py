from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import aiohttp

from deadline_bot.ical import parse_calendar
from deadline_bot.models import Deadline, Source, User
from deadline_bot.storage import Storage

Fetch = Callable[[str], Awaitable[bytes]]

MAX_CALENDAR_SIZE = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ImportResult:
    added: int
    total: int

    def message(self) -> str:
        if not self.total:
            return "В календаре нет будущих событий."
        return f"Нашёл событий: {self.total}, новых: {self.added}."


async def import_calendar(db: Storage, user: User, data: bytes, now: datetime) -> ImportResult:
    events = parse_calendar(data, user.tz, now)
    added = 0
    for event in events:
        deadline = Deadline(
            user_id=user.chat_id, title=event.title, due_at=event.due_at, source=Source.ICAL
        )
        added += await db.save_imported(deadline, event.uid)
    return ImportResult(added=added, total=len(events))


def normalize_url(url: str) -> str:
    url = url.strip()
    if url.startswith("webcal://"):
        url = "https://" + url.removeprefix("webcal://")
    if not url.startswith(("http://", "https://")):
        raise ValueError("нужна ссылка вида https://… или webcal://…")
    return url


async def fetch_url(url: str) -> bytes:
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session, session.get(url) as response:
        response.raise_for_status()
        data = await response.content.read(MAX_CALENDAR_SIZE + 1)
    if len(data) > MAX_CALENDAR_SIZE:
        raise ValueError("календарь больше 2 МБ")
    return data
