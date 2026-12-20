from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Self

import aiosqlite

from deadline_bot.models import Deadline, Priority, Source, User

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    chat_id INTEGER PRIMARY KEY,
    timezone TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(chat_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    course TEXT,
    due_at TEXT NOT NULL,
    priority TEXT NOT NULL,
    source TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS deadlines_user_due ON deadlines (user_id, due_at);

CREATE TABLE IF NOT EXISTS sent_reminders (
    deadline_id INTEGER NOT NULL REFERENCES deadlines(id) ON DELETE CASCADE,
    offset_seconds INTEGER NOT NULL,
    due_at TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (deadline_id, offset_seconds, due_at)
);
"""

DEADLINE_COLUMNS = "id, user_id, title, course, due_at, priority, source, done"

BY_DUE_AND_PRIORITY = (
    "ORDER BY due_at, CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END"
)


def sqlite_path(database_url: str) -> str:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ValueError(f"not a sqlite url: {database_url}")
    return database_url.removeprefix(prefix) or ":memory:"


def to_db_time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def row_to_deadline(row: aiosqlite.Row) -> Deadline:
    return Deadline(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        course=row["course"],
        due_at=datetime.fromisoformat(row["due_at"]),
        priority=Priority(row["priority"]),
        source=Source(row["source"]),
        done=bool(row["done"]),
    )


class Storage:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._db: aiosqlite.Connection | None = None

    async def __aenter__(self) -> Self:
        self._db = await aiosqlite.connect(self.path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA foreign_keys = ON")
        await self._db.executescript(SCHEMA)
        await self._db.commit()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("storage is not opened")
        return self._db

    async def save_user(self, user: User) -> None:
        await self.db.execute(
            "INSERT INTO users (chat_id, timezone) VALUES (?, ?) "
            "ON CONFLICT (chat_id) DO UPDATE SET timezone = excluded.timezone",
            (user.chat_id, user.timezone),
        )
        await self.db.commit()

    async def get_user(self, chat_id: int) -> User | None:
        cursor = await self.db.execute(
            "SELECT chat_id, timezone FROM users WHERE chat_id = ?", (chat_id,)
        )
        row = await cursor.fetchone()
        return User(chat_id=row["chat_id"], timezone=row["timezone"]) if row else None

    async def add_deadline(self, deadline: Deadline) -> Deadline:
        cursor = await self.db.execute(
            "INSERT INTO deadlines (user_id, title, course, due_at, priority, source, done) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                deadline.user_id,
                deadline.title,
                deadline.course,
                to_db_time(deadline.due_at),
                deadline.priority,
                deadline.source,
                deadline.done,
            ),
        )
        await self.db.commit()
        deadline.id = cursor.lastrowid
        return deadline

    async def get_deadline(self, deadline_id: int) -> Deadline | None:
        cursor = await self.db.execute(
            f"SELECT {DEADLINE_COLUMNS} FROM deadlines WHERE id = ?", (deadline_id,)
        )
        row = await cursor.fetchone()
        return row_to_deadline(row) if row else None

    async def user_deadlines(self, user_id: int) -> list[Deadline]:
        cursor = await self.db.execute(
            f"SELECT {DEADLINE_COLUMNS} FROM deadlines WHERE user_id = ? ORDER BY due_at",
            (user_id,),
        )
        return [row_to_deadline(row) for row in await cursor.fetchall()]

    async def update_deadline(self, deadline: Deadline) -> None:
        if deadline.id is None:
            raise ValueError("deadline is not saved yet")
        await self.db.execute(
            "UPDATE deadlines SET title = ?, course = ?, due_at = ?, priority = ?, done = ? "
            "WHERE id = ?",
            (
                deadline.title,
                deadline.course,
                to_db_time(deadline.due_at),
                deadline.priority,
                deadline.done,
                deadline.id,
            ),
        )
        await self.db.commit()

    async def delete_deadline(self, deadline_id: int) -> bool:
        cursor = await self.db.execute("DELETE FROM deadlines WHERE id = ?", (deadline_id,))
        await self.db.commit()
        return cursor.rowcount > 0

    async def _pending(self, where: str, params: tuple) -> list[Deadline]:
        cursor = await self.db.execute(
            f"SELECT {DEADLINE_COLUMNS} FROM deadlines "
            f"WHERE user_id = ? AND done = 0 AND {where} {BY_DUE_AND_PRIORITY}",
            params,
        )
        return [row_to_deadline(row) for row in await cursor.fetchall()]

    async def upcoming(self, user_id: int, now: datetime, limit: int = 10) -> list[Deadline]:
        deadlines = await self._pending("due_at > ?", (user_id, to_db_time(now)))
        return deadlines[:limit]

    async def due_within(self, user_id: int, now: datetime, period: timedelta) -> list[Deadline]:
        return await self._pending(
            "due_at > ? AND due_at <= ?",
            (user_id, to_db_time(now), to_db_time(now + period)),
        )

    async def week_ahead(self, user_id: int, now: datetime) -> list[Deadline]:
        return await self.due_within(user_id, now, timedelta(days=7))

    async def overdue(self, user_id: int, now: datetime) -> list[Deadline]:
        return await self._pending("due_at <= ?", (user_id, to_db_time(now)))

    async def reminder_candidates(self, now: datetime, horizon: timedelta) -> list[Deadline]:
        cursor = await self.db.execute(
            f"SELECT {DEADLINE_COLUMNS} FROM deadlines "
            "WHERE done = 0 AND due_at > ? AND due_at <= ? ORDER BY due_at",
            (to_db_time(now), to_db_time(now + horizon)),
        )
        return [row_to_deadline(row) for row in await cursor.fetchall()]

    async def was_reminded(self, deadline: Deadline, offset: timedelta) -> bool:
        cursor = await self.db.execute(
            "SELECT 1 FROM sent_reminders "
            "WHERE deadline_id = ? AND offset_seconds = ? AND due_at = ?",
            (deadline.id, int(offset.total_seconds()), to_db_time(deadline.due_at)),
        )
        return await cursor.fetchone() is not None

    async def mark_reminded(self, deadline: Deadline, offset: timedelta, sent_at: datetime) -> None:
        await self.db.execute(
            "INSERT OR IGNORE INTO sent_reminders (deadline_id, offset_seconds, due_at, sent_at) "
            "VALUES (?, ?, ?, ?)",
            (
                deadline.id,
                int(offset.total_seconds()),
                to_db_time(deadline.due_at),
                to_db_time(sent_at),
            ),
        )
        await self.db.commit()
