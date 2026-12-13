import pytest

from deadline_bot.models import User
from deadline_bot.storage import Storage


@pytest.fixture
async def storage(tmp_path):
    async with Storage(tmp_path / "test.db") as opened:
        await opened.save_user(User(chat_id=1))
        yield opened
