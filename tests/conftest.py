import os

import pytest

from deadline_bot.app import build_dispatcher
from deadline_bot.config import Settings
from deadline_bot.models import User
from deadline_bot.storage import Storage

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")

BACKENDS = ["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]


async def reset_postgres(url: str) -> None:
    import asyncpg

    connection = await asyncpg.connect(url)
    try:
        await connection.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    finally:
        await connection.close()


@pytest.fixture(params=BACKENDS)
async def storage(request, tmp_path):
    if request.param == "postgres":
        if not POSTGRES_URL:
            pytest.skip("TEST_DATABASE_URL is not set")
        await reset_postgres(POSTGRES_URL)
        target = POSTGRES_URL
    else:
        target = tmp_path / "test.db"
    async with Storage(target) as opened:
        await opened.save_user(User(chat_id=1))
        yield opened


@pytest.fixture(scope="session")
def dispatcher():
    return build_dispatcher(storage=None, settings=Settings(_env_file=None))
