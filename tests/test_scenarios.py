from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage, TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update
from aiogram.types import User as TelegramUser

from deadline_bot.config import Settings
from deadline_bot.scheduler import run_once
from deadline_bot.telegram import make_sender

NOW = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)
CHAT_ID = 1001
FIXTURE = (Path(__file__).parent / "fixtures" / "study.ics").read_bytes()


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod] = []
        self.message_ids = count(1)

    async def make_request(self, bot, method, timeout=None):
        self.requests.append(method)
        if isinstance(method, SendMessage | EditMessageText):
            return Message(
                message_id=next(self.message_ids),
                date=NOW,
                chat=Chat(id=method.chat_id or CHAT_ID, type="private"),
                text=method.text,
            )
        if isinstance(method, AnswerCallbackQuery):
            return True
        raise AssertionError(f"unexpected request {method!r}")

    async def stream_content(self, *args, **kwargs):
        raise AssertionError("no downloads expected")
        yield b""

    async def close(self) -> None:
        pass

    def texts(self) -> list[str]:
        return [r.text for r in self.requests if isinstance(r, SendMessage | EditMessageText)]


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


async def fetch_fixture(url: str) -> bytes:
    return FIXTURE


class ChatDriver:
    def __init__(self, dispatcher, bot, session, clock, storage) -> None:
        self.dispatcher = dispatcher
        self.bot = bot
        self.session = session
        self.clock = clock
        self.storage = storage
        self.update_ids = count(1)
        self.user = TelegramUser(id=CHAT_ID, is_bot=False, first_name="Вова")

    def message(self, text: str) -> Message:
        return Message(
            message_id=next(self.update_ids),
            date=self.clock.now,
            chat=Chat(id=CHAT_ID, type="private"),
            from_user=self.user,
            text=text,
        )

    async def send(self, text: str) -> str:
        await self.dispatcher.feed_update(
            self.bot, Update(update_id=next(self.update_ids), message=self.message(text))
        )
        return self.session.texts()[-1]

    async def press(self, data: str) -> str:
        callback = CallbackQuery(
            id=str(next(self.update_ids)),
            from_user=self.user,
            chat_instance="test",
            data=data,
            message=self.message("кнопки"),
        )
        await self.dispatcher.feed_update(
            self.bot, Update(update_id=next(self.update_ids), callback_query=callback)
        )
        return self.session.texts()[-1]


@pytest.fixture
def chat(dispatcher, storage):
    clock = Clock(NOW)
    dispatcher.workflow_data.update(
        db=storage, settings=Settings(_env_file=None), clock=clock, fetch=fetch_fixture
    )
    session = RecordingSession()
    return ChatDriver(dispatcher, Bot("42:TEST", session=session), session, clock, storage)


async def test_add_list_and_finish_with_button(chat):
    assert "Привет" in await chat.send("/start")

    reply = await chat.send("/add Курсовая | завтра 18:00 | высокий | Матан")
    assert reply.startswith("Записал:")
    [deadline] = await chat.storage.user_deadlines(CHAT_ID)

    listing = await chat.send("/list")
    assert "Курсовая (Матан) [важно]" in listing

    assert (await chat.press(f"deadline:done:{deadline.id}")).startswith("Отметил как сданное")
    assert "пусто" in await chat.send("/list")
    assert "Впереди дедлайнов: 0" in await chat.send("/stats")


async def test_reminders_follow_the_clock(chat):
    await chat.send("/start")
    await chat.send("/add Эссе | через 2 дня")
    sender = make_sender(chat.bot)

    for hours_left in (47, 23, 2):
        chat.clock.now = NOW + timedelta(days=2) - timedelta(hours=hours_left)
        await run_once(chat.storage, sender, fetch_fixture, chat.clock.now)

    reminders = [text for text in chat.session.texts() if text.startswith("Напоминаю")]
    assert len(reminders) == 3


async def test_subscribe_then_week(chat):
    await chat.send("/start")
    reply = await chat.send("/subscribe https://lms.example/calendar.ics дедлайны")
    assert reply.startswith("Подписка №")

    chat.clock.now = datetime(2027, 1, 14, 9, 0, tzinfo=UTC)
    week = await chat.send("/week")
    assert "Сдать курсовую" in week


async def test_wrong_input_gets_help(chat):
    await chat.send("/start")
    assert "Формат" in await chat.send("/add просто текст")
    assert "номер" in await chat.send("/done abc")
