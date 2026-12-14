from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator
import uuid


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class AgentSession:
    """Chat session holding metadata and turn history."""

    id: str
    title: str = "Yangi suhbat"
    created_at: str = field(default_factory=_utc_now_iso)
    updated_at: str = field(default_factory=_utc_now_iso)
    history: list[dict[str, Any]] = field(default_factory=list)


class SQLiteSessionStore:
    """Thread-safe SQLite-backed conversation store."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    tool_steps_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id, id)"
            )

    def get_or_create(self, session_id: str | None = None) -> AgentSession:
        with self._lock, self._connect() as conn:
            if session_id:
                existing = self._fetch_session(conn, session_id)
                if existing is not None:
                    return existing
            new_id = session_id or uuid.uuid4().hex
            now = _utc_now_iso()
            conn.execute(
                "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (new_id, "Yangi suhbat", now, now),
            )
            return AgentSession(id=new_id, title="Yangi suhbat", created_at=now, updated_at=now, history=[])

    def _fetch_session(self, conn: sqlite3.Connection, session_id: str) -> AgentSession | None:
        row = conn.execute(
            "SELECT id, title, created_at, updated_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None

        msg_rows = conn.execute(
            "SELECT role, text, tool_steps_json FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()

        history: list[dict[str, Any]] = []
        for msg in msg_rows:
            entry: dict[str, Any] = {"role": msg["role"], "text": msg["text"]}
            if msg["role"] == "assistant":
                try:
                    entry["tool_steps"] = json.loads(msg["tool_steps_json"] or "[]")
                except json.JSONDecodeError:
                    entry["tool_steps"] = []
            history.append(entry)

        return AgentSession(
            id=row["id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            history=history,
        )

    def get(self, session_id: str) -> AgentSession | None:
        with self._lock, self._connect() as conn:
            return self._fetch_session(conn, session_id)

    def append_turn(
        self,
        session_id: str,
        *,
        user_text: str,
        assistant_text: str,
        tool_steps: list[dict[str, Any]],
        title: str | None = None,
    ) -> None:
        now = _utc_now_iso()
        steps_json = json.dumps(tool_steps, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            if title is not None:
                conn.execute(
                    "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                    (title, now, session_id),
                )
            else:
                conn.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?",
                    (now, session_id),
                )
            conn.execute(
                "INSERT INTO messages (session_id, role, text, tool_steps_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, "user", user_text, "[]", now),
            )
            conn.execute(
                "INSERT INTO messages (session_id, role, text, tool_steps_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, "assistant", assistant_text, steps_json, now),
            )

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.id, s.title, s.created_at, s.updated_at, COUNT(m.id) AS message_count
                FROM sessions s
                LEFT JOIN messages m ON m.session_id = s.id
                GROUP BY s.id
                ORDER BY s.updated_at DESC, s.rowid DESC
                """
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "message_count": row["message_count"],
                }
                for row in rows
            ]

    def delete(self, session_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cur.rowcount > 0

    def truncate_history(self, session_id: str, keep_count: int) -> None:
        """Trim messages in a session to the first keep_count entries (for edit/regenerate)."""
        safe_keep = max(0, keep_count)
        now = _utc_now_iso()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id FROM messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
            if len(rows) <= safe_keep:
                return
            drop_ids = [r["id"] for r in rows[safe_keep:]]
            placeholders = ",".join("?" for _ in drop_ids)
            conn.execute(f"DELETE FROM messages WHERE id IN ({placeholders})", drop_ids)
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
