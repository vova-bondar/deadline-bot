from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import aiohttp

from deadline_bot.ical import looks_like_deadline, parse_calendar
from deadline_bot.models import Deadline, Source, Subscription, User
from deadline_bot.storage import Storage

Fetch = Callable[[str], Awaitable[bytes]]

MAX_CALENDAR_SIZE = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ImportResult:
    added: int
    total: int
    external_ids: frozenset[str] = frozenset()

    def message(self) -> str:
        if not self.total:
            return "В календаре нет будущих событий."
        return f"Нашёл событий: {self.total}, новых: {self.added}."


ONLY_DEADLINES_FLAGS = {"дедлайны", "фильтр"}


def split_import_args(args: str) -> tuple[str, bool]:
    url, _, flag = args.strip().partition(" ")
    return url, flag.strip().lower() in ONLY_DEADLINES_FLAGS


async def import_calendar(
    db: Storage,
    user: User,
    data: bytes,
    now: datetime,
    prefix: str = "",
    only_deadlines: bool = False,
) -> ImportResult:
    events = parse_calendar(data, user.tz, now)
    if only_deadlines:
        events = [event for event in events if looks_like_deadline(event.title)]
    added = 0
    external_ids = set()
    for event in events:
        deadline = Deadline(
            user_id=user.chat_id,
            title=event.title,
            due_at=event.due_at,
            course=event.course,
            source=Source.ICAL,
        )
        external_id = prefix + event.uid
        external_ids.add(external_id)
        added += await db.save_imported(deadline, external_id)
    return ImportResult(added=added, total=len(events), external_ids=frozenset(external_ids))


async def sync_subscription(
    db: Storage, subscription: Subscription, fetch: Fetch, now: datetime
) -> ImportResult:
    user = await db.get_user(subscription.user_id)
    data = await fetch(subscription.url)
    prefix = subscription.import_prefix
    result = await import_calendar(db, user, data, now, prefix, subscription.only_deadlines)
    await db.delete_missing_imports(user.chat_id, prefix, set(result.external_ids), now)
    await db.mark_synced(subscription, now)
    return result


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
