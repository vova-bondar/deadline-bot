from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from deadline_bot.db import Database, connect, is_postgres_url
from deadline_bot.models import Deadline, DeadlineStats, Priority, Source, Subscription, User

Row = Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    chat_id INTEGER PRIMARY KEY,
    timezone TEXT NOT NULL,
    morning_at TEXT DEFAULT '08:00',
    last_morning TEXT,
    muted_hours TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(chat_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    course TEXT,
    due_at TEXT NOT NULL,
    priority TEXT NOT NULL,
    source TEXT NOT NULL,
    external_id TEXT,
    done_at TEXT,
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

CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(chat_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    synced_at TEXT,
    only_deadlines INTEGER NOT NULL DEFAULT 0,
    UNIQUE (user_id, url)
);
"""

USER_COLUMNS = "chat_id, timezone, morning_at, last_morning, muted_hours"

ADDED_COLUMNS = {
    "users": {
        "morning_at": "TEXT DEFAULT '08:00'",
        "last_morning": "TEXT",
        "muted_hours": "TEXT NOT NULL DEFAULT ''",
    },
    "deadlines": {"external_id": "TEXT", "done_at": "TEXT"},
}

INDEXES_ON_ADDED_COLUMNS = (
    "CREATE UNIQUE INDEX IF NOT EXISTS deadlines_external "
    "ON deadlines (user_id, external_id) WHERE external_id IS NOT NULL"
)

SUBSCRIPTION_COLUMNS = "id, user_id, url, synced_at, only_deadlines"

DEADLINE_COLUMNS = "id, user_id, title, course, due_at, priority, source, done"

BY_DUE_AND_PRIORITY = (
    "ORDER BY due_at, CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END"
)


def sqlite_path(database_url: str) -> str:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ValueError(f"not a sqlite url: {database_url}")
    return database_url.removeprefix(prefix) or ":memory:"


def database_target(database_url: str) -> str:
    return database_url if is_postgres_url(database_url) else sqlite_path(database_url)


def schema_for(dialect: str) -> str:
    if dialect != "postgres":
        return SCHEMA
    return SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace(
        "INTEGER", "BIGINT"
    )


def to_db_time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def row_to_user(row: Row) -> User:
    morning_at, last_morning = row["morning_at"], row["last_morning"]
    return User(
        chat_id=row["chat_id"],
        timezone=row["timezone"],
        morning_at=time.fromisoformat(morning_at) if morning_at else None,
        last_morning=date.fromisoformat(last_morning) if last_morning else None,
        muted=frozenset(
            timedelta(hours=int(hours)) for hours in row["muted_hours"].split(",") if hours
        ),
    )


def row_to_subscription(row: Row) -> Subscription:
    synced_at = row["synced_at"]
    return Subscription(
        id=row["id"],
        user_id=row["user_id"],
        url=row["url"],
        synced_at=datetime.fromisoformat(synced_at) if synced_at else None,
        only_deadlines=bool(row["only_deadlines"]),
    )


def row_to_deadline(row: Row) -> Deadline:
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
    def __init__(self, target: str | Path) -> None:
        self.target = target
        self._db: Database | None = None

    async def __aenter__(self) -> Self:
        self._db = await connect(self.target)
        await self._db.executescript(schema_for(self._db.dialect))
        await self._add_missing_columns()
        await self._db.execute(INDEXES_ON_ADDED_COLUMNS)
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

    async def _add_missing_columns(self) -> None:
        for table, columns in ADDED_COLUMNS.items():
            existing = await self.db.columns(table)
            for name, definition in columns.items():
                if name not in existing:
                    await self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    @property
    def db(self) -> Database:
        if self._db is None:
            raise RuntimeError("storage is not opened")
        return self._db

    async def save_user(self, user: User) -> None:
        await self.db.execute(
            f"INSERT INTO users ({USER_COLUMNS}) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (chat_id) DO UPDATE SET timezone = excluded.timezone, "
            "morning_at = excluded.morning_at, last_morning = excluded.last_morning, "
            "muted_hours = excluded.muted_hours",
            (
                user.chat_id,
                user.timezone,
                user.morning_at.strftime("%H:%M") if user.morning_at else None,
                user.last_morning.isoformat() if user.last_morning else None,
                ",".join(str(int(offset.total_seconds() // 3600)) for offset in sorted(user.muted)),
            ),
        )
        await self.db.commit()

    async def get_user(self, chat_id: int) -> User | None:
        cursor = await self.db.execute(
            f"SELECT {USER_COLUMNS} FROM users WHERE chat_id = ?", (chat_id,)
        )
        row = await cursor.fetchone()
        return row_to_user(row) if row else None

    async def users_with_morning(self) -> list[User]:
        cursor = await self.db.execute(
            f"SELECT {USER_COLUMNS} FROM users WHERE morning_at IS NOT NULL"
        )
        return [row_to_user(row) for row in await cursor.fetchall()]

    async def add_deadline(self, deadline: Deadline) -> Deadline:
        cursor = await self.db.execute(
            "INSERT INTO deadlines (user_id, title, course, due_at, priority, source, done) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                deadline.user_id,
                deadline.title,
                deadline.course,
                to_db_time(deadline.due_at),
                deadline.priority,
                deadline.source,
                int(deadline.done),
            ),
        )
        row = await cursor.fetchone()
        await self.db.commit()
        deadline.id = row["id"]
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
                int(deadline.done),
                deadline.id,
            ),
        )
        await self.db.commit()

    async def delete_deadline(self, deadline_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM deadlines WHERE id = ? RETURNING id", (deadline_id,)
        )
        deleted = await cursor.fetchone() is not None
        await self.db.commit()
        return deleted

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
            "INSERT INTO sent_reminders (deadline_id, offset_seconds, due_at, sent_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
            (
                deadline.id,
                int(offset.total_seconds()),
                to_db_time(deadline.due_at),
                to_db_time(sent_at),
            ),
        )
        await self.db.commit()

    async def save_imported(self, deadline: Deadline, external_id: str) -> bool:
        cursor = await self.db.execute(
            "SELECT id, title, course, due_at FROM deadlines WHERE user_id = ? AND external_id = ?",
            (deadline.user_id, external_id),
        )
        row = await cursor.fetchone()
        due_at = to_db_time(deadline.due_at)
        if row is None:
            await self.db.execute(
                "INSERT INTO deadlines "
                "(user_id, title, course, due_at, priority, source, done, external_id) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (
                    deadline.user_id,
                    deadline.title,
                    deadline.course,
                    due_at,
                    deadline.priority,
                    deadline.source,
                    external_id,
                ),
            )
            await self.db.commit()
            return True
        if (row["title"], row["course"], row["due_at"]) != (
            deadline.title,
            deadline.course,
            due_at,
        ):
            await self.db.execute(
                "UPDATE deadlines SET title = ?, course = ?, due_at = ? WHERE id = ?",
                (deadline.title, deadline.course, due_at, row["id"]),
            )
            await self.db.commit()
        return False

    async def delete_missing_imports(
        self, user_id: int, prefix: str, keep: set[str], now: datetime
    ) -> int:
        cursor = await self.db.execute(
            "SELECT id, external_id FROM deadlines "
            "WHERE user_id = ? AND external_id LIKE ? AND done = 0 AND due_at > ?",
            (user_id, prefix + "%", to_db_time(now)),
        )
        stale = [row["id"] for row in await cursor.fetchall() if row["external_id"] not in keep]
        await self.db.executemany("DELETE FROM deadlines WHERE id = ?", [(i,) for i in stale])
        await self.db.commit()
        return len(stale)

    async def add_subscription(
        self, user_id: int, url: str, only_deadlines: bool = False
    ) -> Subscription:
        await self.db.execute(
            "INSERT INTO subscriptions (user_id, url, only_deadlines) VALUES (?, ?, ?) "
            "ON CONFLICT (user_id, url) DO UPDATE SET only_deadlines = excluded.only_deadlines",
            (user_id, url, int(only_deadlines)),
        )
        await self.db.commit()
        cursor = await self.db.execute(
            f"SELECT {SUBSCRIPTION_COLUMNS} FROM subscriptions WHERE user_id = ? AND url = ?",
            (user_id, url),
        )
        return row_to_subscription(await cursor.fetchone())

    async def user_subscriptions(self, user_id: int) -> list[Subscription]:
        cursor = await self.db.execute(
            f"SELECT {SUBSCRIPTION_COLUMNS} FROM subscriptions WHERE user_id = ? ORDER BY id",
            (user_id,),
        )
        return [row_to_subscription(row) for row in await cursor.fetchall()]

    async def stale_subscriptions(self, older_than: datetime) -> list[Subscription]:
        cursor = await self.db.execute(
            f"SELECT {SUBSCRIPTION_COLUMNS} FROM subscriptions "
            "WHERE synced_at IS NULL OR synced_at < ? ORDER BY id",
            (to_db_time(older_than),),
        )
        return [row_to_subscription(row) for row in await cursor.fetchall()]

    async def mark_synced(self, subscription: Subscription, at: datetime) -> None:
        await self.db.execute(
            "UPDATE subscriptions SET synced_at = ? WHERE id = ?",
            (to_db_time(at), subscription.id),
        )
        await self.db.commit()

    async def delete_subscription(self, user_id: int, subscription_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM subscriptions WHERE id = ? AND user_id = ? RETURNING id",
            (subscription_id, user_id),
        )
        deleted = await cursor.fetchone() is not None
        await self.db.commit()
        return deleted

    async def mark_done(self, deadline: Deadline, at: datetime) -> None:
        deadline.done = True
        await self.db.execute(
            "UPDATE deadlines SET done = 1, done_at = ? WHERE id = ?",
            (to_db_time(at), deadline.id),
        )
        await self.db.commit()

    async def stats(self, user_id: int, since: datetime, now: datetime) -> DeadlineStats:
        cursor = await self.db.execute(
            "SELECT "
            "SUM(CASE WHEN done = 1 AND done_at <= due_at THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN done = 1 AND (done_at IS NULL OR done_at > due_at) THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN done = 0 THEN 1 ELSE 0 END) "
            "FROM deadlines WHERE user_id = ? AND due_at > ? AND due_at <= ?",
            (user_id, to_db_time(since), to_db_time(now)),
        )
        on_time, late, missed = await cursor.fetchone()
        cursor = await self.db.execute(
            "SELECT COUNT(*) FROM deadlines WHERE user_id = ? AND done = 0 AND due_at > ?",
            (user_id, to_db_time(now)),
        )
        (upcoming,) = await cursor.fetchone()
        return DeadlineStats(
            on_time=on_time or 0, late=late or 0, missed=missed or 0, upcoming=upcoming
        )
