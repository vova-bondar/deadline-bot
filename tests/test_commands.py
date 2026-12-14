from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.commands import CommandError, parse_add
from deadline_bot.models import Priority

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 14, 20, 0, tzinfo=MSK)


def test_title_and_date_only():
    command = parse_add("Лаба 3 | завтра 10:00", NOW)
    assert command.title == "Лаба 3"
    assert command.due_at == datetime(2026, 12, 15, 10, 0, tzinfo=MSK)
    assert command.priority is Priority.NORMAL
    assert command.course is None


def test_all_fields():
    command = parse_add("Курсовая | пт 23:59 | высокий | Матан", NOW)
    assert command.priority is Priority.HIGH
    assert command.course == "Матан"


def test_priority_case_and_shortcut():
    assert parse_add("Эссе | 20.12 | Низкий", NOW).priority is Priority.LOW
    assert parse_add("Эссе | 20.12 | !", NOW).priority is Priority.HIGH


def test_empty_priority_with_course():
    command = parse_add("Реферат | 20.12 | | История", NOW)
    assert command.priority is Priority.NORMAL
    assert command.course == "История"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ("", "Формат"),
        ("Без срока", "Формат"),
        ("а | б | в | г | д", "Формат"),
        (" | завтра", "названия"),
        ("Лаба | когда-нибудь", "Не понял срок"),
        ("Лаба | сегодня 10:00", "уже прошёл"),
        ("Лаба | завтра | срочно", "Не знаю приоритет"),
    ],
)
def test_errors(args, message):
    with pytest.raises(CommandError, match=message):
        parse_add(args, NOW)
