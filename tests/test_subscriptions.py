from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram.filters import CommandObject

from deadline_bot.config import Settings
from deadline_bot.handlers import subscribe, subscriptions, unsubscribe
from deadline_bot.scheduler import sync_subscriptions
from tests.fakes import FakeMessage

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 27, 9, 30, tzinfo=MSK)
FIXTURE = (Path(__file__).parent / "fixtures" / "study.ics").read_bytes()
SETTINGS = Settings(_env_file=None)


class Feed:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.calls = 0

    async def __call__(self, url: str) -> bytes:
        self.calls += 1
        return self.data


def command(name: str, args: str | None) -> CommandObject:
    return CommandObject(prefix="/", command=name, args=args)


def clock() -> datetime:
    return NOW


async def titles(storage) -> set[str]:
    return {deadline.title for deadline in await storage.user_deadlines(1)}


async def test_subscribe_imports_right_away(storage):
    message = FakeMessage("/subscribe")
    feed = Feed(FIXTURE)
    await subscribe(
        message, command("subscribe", "https://a.ru/c.ics"), storage, SETTINGS, clock, feed
    )

    assert message.answers[0].startswith("Подписка №1 оформлена. Нашёл событий: 7")
    assert "Сдать курсовую" in await titles(storage)


async def test_sync_updates_and_removes(storage):
    feed = Feed(FIXTURE)
    await subscribe(
        FakeMessage(""), command("subscribe", "https://a.ru/c.ics"), storage, SETTINGS, clock, feed
    )

    feed.data = FIXTURE.replace(
        "SUMMARY:Эссе по философии".encode(), b"STATUS:CANCELLED\\r\\nSUMMARY:x"
    )
    later = NOW + timedelta(hours=7)
    assert await sync_subscriptions(storage, feed, later) == 1
    assert "Эссе по философии" not in await titles(storage)
    assert "Сдать курсовую" in await titles(storage)


async def test_sync_waits_six_hours(storage):
    feed = Feed(FIXTURE)
    await subscribe(
        FakeMessage(""), command("subscribe", "https://a.ru/c.ics"), storage, SETTINGS, clock, feed
    )
    assert await sync_subscriptions(storage, feed, NOW + timedelta(hours=2)) == 0
    assert feed.calls == 1


async def test_failed_subscribe_is_not_kept(storage):
    async def broken(url: str) -> bytes:
        raise ConnectionError

    message = FakeMessage("")
    await subscribe(
        message, command("subscribe", "https://a.ru/c.ics"), storage, SETTINGS, clock, broken
    )
    assert "Не смог скачать" in message.answers[0]
    assert await storage.user_subscriptions(1) == []


async def test_list_and_unsubscribe(storage):
    feed = Feed(FIXTURE)
    await subscribe(
        FakeMessage(""), command("subscribe", "https://a.ru/c.ics"), storage, SETTINGS, clock, feed
    )

    listing = FakeMessage("/subscriptions")
    await subscriptions(listing, storage)
    assert "№1 https://a.ru/c.ics" in listing.answers[0]

    message = FakeMessage("/unsubscribe")
    await unsubscribe(message, command("unsubscribe", "1"), storage)
    assert message.answers[0].startswith("Отписался")
    assert await storage.user_subscriptions(1) == []
    assert "Сдать курсовую" in await titles(storage)
