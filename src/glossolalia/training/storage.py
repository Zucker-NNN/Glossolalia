"""Training history storage in glossolalia_ai.db (separate from the review database)."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glossolalia.training.models import Session

log = logging.getLogger("glossolalia.training.storage")
SCHEMA_VERSION = 2


class TrainingRepository:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("pragma journal_mode=wal")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            version = int(self._conn.execute("pragma user_version").fetchone()[0])
            if version < 2:
                self._conn.executescript(
                    """
                    create table if not exists training_sessions (
                        id integer primary key autoincrement,
                        created_at text not null,
                        source text not null,
                        types text not null default '[]',
                        words text not null default '[]',
                        total integer not null default 0,
                        correct integer not null default 0,
                        score real not null default 0,
                        duration_ms integer not null default 0,
                        provider text not null default '',
                        model text not null default ''
                    );
                    create table if not exists training_attempts (
                        id integer primary key autoincrement,
                        session_id integer not null,
                        created_at text not null,
                        word text not null default '',
                        exercise_type text not null default '',
                        prompt text not null default '',
                        user_answer text not null default '',
                        correct_answer text not null default '',
                        correct integer not null default 0,
                        score real not null default 0,
                        exercise_json text not null default '{}'
                    );
                    create index if not exists idx_training_attempts_word
                        on training_attempts(word);
                    pragma user_version = 2;
                    """
                )
                self._conn.commit()

    def save_session(self, session: Session) -> int:
        with self._lock:
            cursor = self._conn.execute(
                """
                insert into training_sessions
                (created_at, source, types, words, total, correct, score, duration_ms, provider, model)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.created_at
                    or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    session.source,
                    json.dumps(session.types, ensure_ascii=False),
                    json.dumps(session.words, ensure_ascii=False),
                    session.total,
                    session.correct,
                    session.score,
                    session.duration_ms,
                    session.provider,
                    session.model,
                ),
            )
            session_id = int(cursor.lastrowid or 0)
            session.id = session_id
            for attempt in session.attempts:
                self._conn.execute(
                    """
                    insert into training_attempts
                    (session_id, created_at, word, exercise_type, prompt, user_answer,
                     correct_answer, correct, score, exercise_json)
                    values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        attempt.exercise.word,
                        attempt.exercise.type.value,
                        attempt.exercise.prompt,
                        json.dumps(attempt.user_answer, ensure_ascii=False),
                        " | ".join(attempt.exercise.answers),
                        1 if attempt.correct else 0,
                        attempt.score,
                        json.dumps(attempt.exercise.to_dict(), ensure_ascii=False),
                    ),
                )
            self._conn.commit()
            return session_id

    def history(self, limit: int = 20, offset: int = 0) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                select s.*, (select count() from training_attempts a where a.session_id = s.id) as attempts
                from training_sessions s order by s.id desc limit ? offset ?
                """,
                (max(1, limit), max(0, offset)),
            ).fetchall()
        return [dict(row) for row in rows]

    def history_count(self) -> int:
        with self._lock:
            return int(
                self._conn.execute("select count() from training_sessions").fetchone()[
                    0
                ]
            )

    def practice_stats(self, days: int = 30) -> dict[str, tuple[int, int]]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
            timespec="seconds"
        )
        with self._lock:
            rows = self._conn.execute(
                """
                select lower(a.word), count(), sum(a.correct = 0)
                from training_attempts a join training_sessions s on s.id = a.session_id
                where s.created_at >= ?
                group by lower(a.word)
                """,
                (cutoff,),
            ).fetchall()
        return {
            str(word): (int(total), int(wrong or 0))
            for word, total, wrong in rows
            if word
        }

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("delete from training_attempts")
            self._conn.execute("delete from training_sessions")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
