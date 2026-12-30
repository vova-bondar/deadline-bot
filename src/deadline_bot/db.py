import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

import aiosqlite

Params = Sequence[Any]

PLACEHOLDER_RE = re.compile(r"\?")


class Cursor(Protocol):
    async def fetchone(self) -> Any: ...

    async def fetchall(self) -> Iterable[Any]: ...


class Database(Protocol):
    dialect: str

    async def execute(self, sql: str, params: Params = ()) -> Cursor: ...

    async def executemany(self, sql: str, rows: Iterable[Params]) -> None: ...

    async def executescript(self, script: str) -> None: ...

    async def columns(self, table: str) -> set[str]: ...

    async def commit(self) -> None: ...

    async def close(self) -> None: ...


class SqliteDatabase:
    dialect = "sqlite"

    def __init__(self, connection: aiosqlite.Connection) -> None:
        self.connection = connection

    @classmethod
    async def connect(cls, path: str | Path) -> "SqliteDatabase":
        connection = await aiosqlite.connect(path)
        connection.row_factory = aiosqlite.Row
        await connection.execute("PRAGMA foreign_keys = ON")
        return cls(connection)

    async def execute(self, sql: str, params: Params = ()) -> Cursor:
        return await self.connection.execute(sql, params)

    async def executemany(self, sql: str, rows: Iterable[Params]) -> None:
        await self.connection.executemany(sql, rows)

    async def executescript(self, script: str) -> None:
        await self.connection.executescript(script)

    async def columns(self, table: str) -> set[str]:
        cursor = await self.execute(f"PRAGMA table_info({table})")
        return {row["name"] for row in await cursor.fetchall()}

    async def commit(self) -> None:
        await self.connection.commit()

    async def close(self) -> None:
        await self.connection.close()


class Rows:
    def __init__(self, rows: list[Any]) -> None:
        self.rows = rows

    async def fetchone(self) -> Any:
        return self.rows[0] if self.rows else None

    async def fetchall(self) -> list[Any]:
        return self.rows


def to_postgres(sql: str) -> str:
    counter = iter(range(1, sql.count("?") + 1))
    return PLACEHOLDER_RE.sub(lambda _: f"${next(counter)}", sql)


class PostgresDatabase:
    dialect = "postgres"

    def __init__(self, pool) -> None:
        self.pool = pool

    @classmethod
    async def connect(cls, url: str) -> "PostgresDatabase":
        import asyncpg

        return cls(await asyncpg.create_pool(url, min_size=1, max_size=5))

    async def execute(self, sql: str, params: Params = ()) -> Cursor:
        return Rows(await self.pool.fetch(to_postgres(sql), *params))

    async def executemany(self, sql: str, rows: Iterable[Params]) -> None:
        rows = list(rows)
        if rows:
            await self.pool.executemany(to_postgres(sql), rows)

    async def executescript(self, script: str) -> None:
        await self.pool.execute(script)

    async def columns(self, table: str) -> set[str]:
        cursor = await self.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", (table,)
        )
        return {row["column_name"] for row in await cursor.fetchall()}

    async def commit(self) -> None:
        pass

    async def close(self) -> None:
        await self.pool.close()


def is_postgres_url(url: str) -> bool:
    return url.startswith(("postgres://", "postgresql://"))


async def connect(target: str | Path) -> Database:
    if isinstance(target, str) and is_postgres_url(target):
        return await PostgresDatabase.connect(target)
    return await SqliteDatabase.connect(target)
