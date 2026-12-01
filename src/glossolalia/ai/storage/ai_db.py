"""SQLite storage for AI history and cache (separate from the core's collection).

The AI database is ``<base>/data/glossolalia_ai.db``.  It is intentionally
independent from ``collection.anki2``: AI failures, cache resets or history
deletion can never corrupt scheduling data.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from glossolalia.ai.schemas import GenerationRecord

log = logging.getLogger("glossolalia.ai.storage")
SCHEMA_VERSION = 1


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


class AiDatabase:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("pragma journal_mode=wal")
        self._migrate()

    # Schema ------------------------------------------------------------
    def _migrate(self) -> None:
        with self._lock:
            version = int(self._conn.execute("pragma user_version").fetchone()[0])
            if version < 1:
                self._conn.executescript(
                    """
                    create table if not exists generations (
                        id integer primary key autoincrement,
                        created_at text not null,
                        provider text not null,
                        model text not null,
                        kind text not null,
                        words text not null default '[]',
                        note_ids text not null default '[]',
                        params text not null default '{}',
                        content text not null default '{}',
                        raw text not null default '',
                        quality text not null default '{}',
                        status text not null default 'success',
                        error text not null default '',
                        cached integer not null default 0,
                        duration_ms integer not null default 0
                    );
                    create index if not exists idx_generations_created
                        on generations(created_at desc);
                    create table if not exists cache (
                        key text primary key,
                        created_at text not null,
                        expires_at text not null,
                        kind text not null,
                        provider text not null,
                        model text not null,
                        words text not null default '[]',
                        params text not null default '{}',
                        content text not null default '{}',
                        quality text not null default '{}',
                        hits integer not null default 0,
                        last_hit_at text not null default ''
                    );
                    pragma user_version = 1;
                    """
                )
                self._conn.commit()

    # History -----------------------------------------------------------
    def add_generation(  # noqa: PLR0913 - explicit storage fields
        self,
        *,
        provider: str,
        model: str,
        kind: str,
        words: list[str],
        note_ids: list[int],
        params: dict[str, Any],
        content: dict[str, Any],
        raw: str,
        quality: dict[str, Any],
        status: str,
        error: str = "",
        cached: bool = False,
        duration_ms: int = 0,
    ) -> int:
        with self._lock:
            cursor = self._conn.execute(
                """
                insert into generations
                (created_at, provider, model, kind, words, note_ids, params,
                 content, raw, quality, status, error, cached, duration_ms)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _iso(_now()),
                    provider,
                    model,
                    kind,
                    json.dumps(words, ensure_ascii=False),
                    json.dumps(note_ids),
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(content, ensure_ascii=False),
                    raw,
                    json.dumps(quality, ensure_ascii=False),
                    status,
                    error,
                    1 if cached else 0,
                    duration_ms,
                ),
            )
            self._conn.commit()
            return int(cursor.lastrowid or 0)

    def list_generations(
        self, limit: int = 30, kind: str | None = None, offset: int = 0
    ) -> list[GenerationRecord]:
        query = "select * from generations"
        args: list[Any] = []
        if kind:
            query += " where kind = ?"
            args.append(kind)
        query += " order by id desc limit ? offset ?"
        args.extend([limit, max(0, offset)])
        with self._lock:
            rows = self._conn.execute(query, args).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_generation(self, generation_id: int) -> GenerationRecord | None:
        with self._lock:
            row = self._conn.execute(
                "select * from generations where id = ?", (generation_id,)
            ).fetchone()
        return self._row_to_record(row) if row else None

    def delete_generation(self, generation_id: int) -> None:
        with self._lock:
            self._conn.execute("delete from generations where id = ?", (generation_id,))
            self._conn.commit()

    def clear_history(self) -> None:
        with self._lock:
            self._conn.execute("delete from generations")
            self._conn.commit()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> GenerationRecord:
        return GenerationRecord(
            id=int(row["id"]),
            created_at=str(row["created_at"]),
            provider=str(row["provider"]),
            model=str(row["model"]),
            kind=str(row["kind"]),
            words=list(json.loads(row["words"])),
            content=dict(json.loads(row["content"])),
            quality=dict(json.loads(row["quality"])),
            status=str(row["status"]),
            error=str(row["error"]),
            cached=bool(row["cached"]),
            duration_ms=int(row["duration_ms"]),
            params=dict(json.loads(row["params"])),
        )

    # Cache -------------------------------------------------------------
    def cache_get(self, key: str) -> dict[str, Any] | None:
        now = _iso(_now())
        with self._lock:
            row = self._conn.execute(
                "select * from cache where key = ? and expires_at > ?", (key, now)
            ).fetchone()
            if row is None:
                return None
            self._conn.execute(
                "update cache set hits = hits + 1, last_hit_at = ? where key = ?",
                (now, key),
            )
            self._conn.commit()
            return {
                "content": json.loads(row["content"]),
                "quality": json.loads(row["quality"]),
                "words": json.loads(row["words"]),
                "created_at": str(row["created_at"]),
            }

    def cache_put(
        self,
        *,
        key: str,
        kind: str,
        provider: str,
        model: str,
        words: list[str],
        params: dict[str, Any],
        content: dict[str, Any],
        quality: dict[str, Any],
        ttl_hours: int,
    ) -> None:
        now = _now()
        expires = now + timedelta(hours=max(1, ttl_hours))
        with self._lock:
            self._conn.execute(
                """
                insert into cache
                (key, created_at, expires_at, kind, provider, model, words, params, content, quality)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(key) do update set
                    created_at=excluded.created_at,
                    expires_at=excluded.expires_at,
                    content=excluded.content,
                    quality=excluded.quality
                """,
                (
                    key,
                    _iso(now),
                    _iso(expires),
                    kind,
                    provider,
                    model,
                    json.dumps(words, ensure_ascii=False),
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(content, ensure_ascii=False),
                    json.dumps(quality, ensure_ascii=False),
                ),
            )
            self._conn.commit()

    def cache_prune(self) -> int:
        with self._lock:
            cursor = self._conn.execute(
                "delete from cache where expires_at <= ?", (_iso(_now()),)
            )
            self._conn.commit()
            return int(cursor.rowcount or 0)

    def cache_clear(self) -> None:
        with self._lock:
            self._conn.execute("delete from cache")
            self._conn.commit()

    def stats(self) -> dict[str, int]:
        with self._lock:
            generations = int(
                self._conn.execute("select count() from generations").fetchone()[0]
            )
            cache_entries = int(
                self._conn.execute("select count() from cache").fetchone()[0]
            )
            hits = int(
                self._conn.execute(
                    "select coalesce(sum(hits),0) from cache"
                ).fetchone()[0]
            )
        return {
            "generations": generations,
            "cache_entries": cache_entries,
            "cache_hits": hits,
        }

    def close(self) -> None:
        with self._lock:
            self._conn.close()
