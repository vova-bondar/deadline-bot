from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.dates import DateParseError, parse_due

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 14, 19, 30, tzinfo=MSK)  # понедельник


def at(month: int, day: int, hour: int = 23, minute: int = 59, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=MSK)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("25.12 18:00", at(12, 25, 18, 0)),
        ("25.12", at(12, 25)),
        ("01.02.2027 9:30", at(2, 1, 9, 30, year=2027)),
        ("01.02.27", at(2, 1, year=2027)),
        ("10.12", at(12, 10, year=2027)),
        ("сегодня 21:00", at(12, 14, 21, 0)),
        ("завтра 10:00", at(12, 15, 10, 0)),
        ("Послезавтра", at(12, 16)),
        ("пт 23:59", at(12, 18)),
        ("пятницу 12.00", at(12, 18, 12, 0)),
        ("пн 20:00", at(12, 14, 20, 0)),
        ("пн 10:00", at(12, 21, 10, 0)),
        ("  завтра   8:05 ", at(12, 15, 8, 5)),
    ],
)
def test_parse_due(text, expected):
    assert parse_due(text, NOW) == expected


@pytest.mark.parametrize(
    ("text", "delta"),
    [
        ("через 3 дня", timedelta(days=3)),
        ("через день", timedelta(days=1)),
        ("через 2 часа", timedelta(hours=2)),
        ("через 40 минут", timedelta(minutes=40)),
        ("через неделю", timedelta(weeks=1)),
    ],
)
def test_relative(text, delta):
    assert parse_due(text, NOW) == NOW + delta


@pytest.mark.parametrize(
    "text",
    ["", "когда-нибудь", "31.02", "завтра 25:00", "через 3 года", "15.13.2026"],
)
def test_errors(text):
    with pytest.raises(DateParseError):
        parse_due(text, NOW)
