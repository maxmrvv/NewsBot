from __future__ import annotations

import aiosqlite
from pathlib import Path

from config.settings import Settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    title TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    added_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS collected_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_username TEXT NOT NULL,
    message_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    collected_at TEXT NOT NULL DEFAULT (datetime('now')),
    used_in_digest INTEGER NOT NULL DEFAULT 0,
    UNIQUE(channel_username, message_id)
);

CREATE TABLE IF NOT EXISTS digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,
    source_count INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost_usd REAL,
    status TEXT NOT NULL DEFAULT 'sent',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS check_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    posts_collected INTEGER NOT NULL DEFAULT 0,
    digest_created INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);
"""


POST_COLUMNS = (
    "id, channel_username, message_id, text, posted_at, "
    "media_type, media_path"
)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._migrate()
        await self._conn.commit()

    async def _migrate(self) -> None:
        cursor = await self.conn.execute("PRAGMA table_info(collected_posts)")
        rows = await cursor.fetchall()
        names = {row[1] for row in rows}
        if "media_type" not in names:
            await self.conn.execute(
                "ALTER TABLE collected_posts ADD COLUMN media_type TEXT"
            )
        if "media_path" not in names:
            await self.conn.execute(
                "ALTER TABLE collected_posts ADD COLUMN media_path TEXT"
            )

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        cursor = await self.conn.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        )
        row = await cursor.fetchone()
        if row is None:
            return default
        return row["value"]

    async def set_setting(self, key: str, value: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO app_settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        await self.conn.commit()

    async def add_channel(self, username: str, title: str | None = None) -> bool:
        username = username.lstrip("@").lower()
        try:
            await self.conn.execute(
                "INSERT INTO source_channels (username, title) VALUES (?, ?)",
                (username, title),
            )
            await self.conn.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def remove_channel(self, username: str) -> bool:
        username = username.lstrip("@").lower()
        cursor = await self.conn.execute(
            "DELETE FROM source_channels WHERE username = ?", (username,)
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def set_channel_enabled(self, username: str, enabled: bool) -> bool:
        username = username.lstrip("@").lower()
        cursor = await self.conn.execute(
            "UPDATE source_channels SET enabled = ? WHERE username = ?",
            (1 if enabled else 0, username),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def list_channels(self) -> list[dict]:
        cursor = await self.conn.execute(
            "SELECT username, title, enabled, added_at FROM source_channels ORDER BY username"
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_enabled_channels(self) -> list[str]:
        cursor = await self.conn.execute(
            "SELECT username FROM source_channels WHERE enabled = 1 ORDER BY username"
        )
        rows = await cursor.fetchall()
        return [row["username"] for row in rows]

    async def save_post(
        self,
        channel_username: str,
        message_id: int,
        text: str,
        posted_at: str,
        *,
        media_type: str | None = None,
        media_path: str | None = None,
    ) -> bool:
        try:
            await self.conn.execute(
                """
                INSERT INTO collected_posts (
                    channel_username, message_id, text, posted_at, media_type, media_path
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (channel_username, message_id, text, posted_at, media_type, media_path),
            )
            await self.conn.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    def _row_to_post(self, row: aiosqlite.Row) -> dict:
        data = dict(row)
        data.setdefault("media_type", None)
        data.setdefault("media_path", None)
        return data

    async def get_unused_posts(self, since_iso: str) -> list[dict]:
        cursor = await self.conn.execute(
            f"""
            SELECT {POST_COLUMNS}
            FROM collected_posts
            WHERE used_in_digest = 0 AND posted_at >= ?
            ORDER BY posted_at ASC
            """,
            (since_iso,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_post(row) for row in rows]

    async def get_latest_posts(self, limit: int, *, only_unused: bool = True) -> list[dict]:
        query = f"SELECT {POST_COLUMNS} FROM collected_posts"
        if only_unused:
            query += " WHERE used_in_digest = 0"
        query += " ORDER BY posted_at DESC LIMIT ?"
        cursor = await self.conn.execute(query, (limit,))
        rows = await cursor.fetchall()
        posts = [self._row_to_post(row) for row in rows]
        posts.reverse()
        return posts

    async def get_posts_by_ids(self, post_ids: list[int]) -> list[dict]:
        if not post_ids:
            return []
        placeholders = ",".join("?" for _ in post_ids)
        cursor = await self.conn.execute(
            f"SELECT {POST_COLUMNS} FROM collected_posts WHERE id IN ({placeholders})",
            post_ids,
        )
        rows = await cursor.fetchall()
        by_id = {row["id"]: self._row_to_post(row) for row in rows}
        return [by_id[i] for i in post_ids if i in by_id]

    async def reset_posts_used(self) -> int:
        cursor = await self.conn.execute(
            "UPDATE collected_posts SET used_in_digest = 0 WHERE used_in_digest = 1"
        )
        await self.conn.commit()
        return cursor.rowcount

    async def mark_posts_used(self, post_ids: list[int]) -> None:
        if not post_ids:
            return
        placeholders = ",".join("?" for _ in post_ids)
        await self.conn.execute(
            f"UPDATE collected_posts SET used_in_digest = 1 WHERE id IN ({placeholders})",
            post_ids,
        )
        await self.conn.commit()

    async def save_digest(
        self,
        content: str,
        source_count: int,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        cost_usd: float | None,
    ) -> int:
        cursor = await self.conn.execute(
            """
            INSERT INTO digests (content, source_count, prompt_tokens, completion_tokens, cost_usd)
            VALUES (?, ?, ?, ?, ?)
            """,
            (content, source_count, prompt_tokens, completion_tokens, cost_usd),
        )
        await self.conn.commit()
        return cursor.lastrowid or 0

    async def start_check_run(self) -> int:
        cursor = await self.conn.execute("INSERT INTO check_runs DEFAULT VALUES")
        await self.conn.commit()
        return cursor.lastrowid or 0

    async def finish_check_run(
        self,
        run_id: int,
        posts_collected: int,
        digest_created: int,
        error: str | None = None,
    ) -> None:
        await self.conn.execute(
            """
            UPDATE check_runs
            SET posts_collected = ?, digest_created = ?, error = ?, finished_at = datetime('now')
            WHERE id = ?
            """,
            (posts_collected, digest_created, error, run_id),
        )
        await self.conn.commit()

    async def get_stats(self) -> dict:
        channels = await self.conn.execute("SELECT COUNT(*) AS c FROM source_channels")
        posts = await self.conn.execute("SELECT COUNT(*) AS c FROM collected_posts")
        unused = await self.conn.execute(
            "SELECT COUNT(*) AS c FROM collected_posts WHERE used_in_digest = 0"
        )
        digests = await self.conn.execute("SELECT COUNT(*) AS c FROM digests")
        total_cost = await self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) AS s FROM digests"
        )
        return {
            "channels": (await channels.fetchone())["c"],
            "posts_total": (await posts.fetchone())["c"],
            "posts_unused": (await unused.fetchone())["c"],
            "digests": (await digests.fetchone())["c"],
            "total_cost_usd": (await total_cost.fetchone())["s"],
        }


_db: Database | None = None


async def init_db(settings: Settings) -> Database:
    global _db
    _db = Database(settings.database_path)
    await _db.connect()
    return _db


def get_db() -> Database:
    if _db is None:
        raise RuntimeError("Database not initialized")
    return _db
