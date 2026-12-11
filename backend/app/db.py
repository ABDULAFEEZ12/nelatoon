"""SQLite job store. One file, no server; plenty for a single operator."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ACTIVE = ("queued", "planning", "building", "render_queued", "rendering")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    prompt TEXT NOT NULL,
    mode TEXT NOT NULL,              -- 'ai' | 'smoke'
    aspect_ratio TEXT NOT NULL DEFAULT '16:9',
    duration_s REAL,
    status TEXT NOT NULL,            -- queued|planning|building|ready|render_queued|rendering|done|failed
    failed_step TEXT,                -- 'generate' | 'render'
    progress REAL NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    quality TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def create(self, **fields: Any) -> dict:
        fields.setdefault("status", "queued")
        fields["created_at"] = fields["updated_at"] = now()
        cols = ", ".join(fields)
        with self._lock, self._conn() as c:
            c.execute(f"INSERT INTO jobs ({cols}) VALUES ({', '.join('?' * len(fields))})", list(fields.values()))
        return self.get(fields["id"])  # type: ignore[return-value]

    def update(self, job_id: str, **fields: Any) -> None:
        fields["updated_at"] = now()
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self._conn() as c:
            c.execute(f"UPDATE jobs SET {sets} WHERE id = ?", [*fields.values(), job_id])

    def get(self, job_id: str) -> Optional[dict]:
        with self._conn() as c:
            row = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def fail_interrupted(self) -> int:
        """On startup: anything that was mid-flight when the server died is marked failed (retryable)."""
        with self._lock, self._conn() as c:
            cur = c.execute(
                f"UPDATE jobs SET status='failed', error='Interrupted by server restart - click Retry', "
                f"failed_step = CASE WHEN status IN ('render_queued','rendering') THEN 'render' ELSE 'generate' END, "
                f"updated_at=? WHERE status IN ({', '.join('?' * len(ACTIVE))})", (now(), *ACTIVE))
            return cur.rowcount
