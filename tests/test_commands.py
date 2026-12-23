from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from deadline_bot.commands import CommandError, parse_add, parse_edit, parse_id, parse_morning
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


def test_parse_id():
    assert parse_id(" 12 ") == 12
    assert parse_id("#5") == 5
    with pytest.raises(CommandError):
        parse_id("пять")


def test_parse_edit_due():
    command = parse_edit("3 срок завтра 18:00", NOW)
    assert command.deadline_id == 3
    assert command.due_at == datetime(2026, 12, 15, 18, 0, tzinfo=MSK)
    assert command.priority is None


def test_parse_edit_priority():
    assert parse_edit("3 приоритет высокий", NOW).priority is Priority.HIGH


@pytest.mark.parametrize("args", ["", "3", "3 срок", "3 цвет красный", "x срок завтра"])
def test_parse_edit_errors(args):
    with pytest.raises(CommandError):
        parse_edit(args, NOW)


def test_parse_morning():
    assert parse_morning("8:30") == time(8, 30)
    assert parse_morning(" Выкл ") is None
    for bad in ("", "утром", "25:00"):
        with pytest.raises(CommandError):
            parse_morning(bad)
