from deadline_bot.app import build_dispatcher
from deadline_bot.config import Settings
from deadline_bot.handlers import help_command, start
from tests.fakes import FakeChat, FakeMessage

SETTINGS = Settings(_env_file=None, tz="Asia/Yekaterinburg")


async def test_start_registers_new_user(storage):
    message = FakeMessage("/start", chat=FakeChat(id=77))
    await start(message, db=storage, settings=SETTINGS)

    user = await storage.get_user(77)
    assert user.timezone == "Asia/Yekaterinburg"
    assert "/add" in message.answers[0]


async def test_start_keeps_existing_user(storage):
    message = FakeMessage("/start", chat=FakeChat(id=1))
    await start(message, db=storage, settings=SETTINGS)
    assert (await storage.get_user(1)).timezone == "Europe/Moscow"


async def test_help_lists_commands():
    message = FakeMessage("/help")
    await help_command(message)
    assert all(command in message.answers[0] for command in ("/add", "/list", "/week"))


def test_dispatcher_has_dependencies(storage):
    dispatcher = build_dispatcher(storage, SETTINGS)
    assert dispatcher["db"] is storage
    assert dispatcher["settings"] is SETTINGS
