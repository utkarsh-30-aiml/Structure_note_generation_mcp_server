"""
repository.py — Database persistence for Learning Progress Checkpoints.

Provides parameterized SQL queries, UPSERT operations, and atomic state persistence.
Supports PostgreSQL (via asyncpg or connection string) and an embedded fallback engine
for standalone or test environments.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class ProgressRepository:
    """Repository handling database operations for learning progress."""

    def __init__(self, db_url: Optional[str] = None, sqlite_path: Optional[str] = None) -> None:
        self.db_url = db_url or os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
        self.sqlite_path = sqlite_path
        self._pg_pool = None
        self._sqlite_conn: Optional[sqlite3.Connection] = None

        if not self.db_url:
            # Setup local SQLite database for isolated test/dev persistence
            from notes_mcp.config import settings
            default_path = str(settings.output_path / "learning_progress.db")
            db_file = self.sqlite_path or os.getenv("LEARNING_PROGRESS_DB", default_path)
            if db_file != ":memory:":
                Path(db_file).parent.mkdir(parents=True, exist_ok=True)
            self._init_sqlite(db_file)

    def _init_sqlite(self, db_file: str) -> None:
        """Initialize SQLite database with identical schema and constraints."""
        self._sqlite_conn = sqlite3.connect(db_file, check_same_thread=False)
        self._sqlite_conn.row_factory = sqlite3.Row
        with self._sqlite_conn:
            self._sqlite_conn.execute("""
                CREATE TABLE IF NOT EXISTS learning_progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    subtopic_id TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    subtopic_title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'zero'
                        CHECK (status IN ('zero', 'partial', 'complete')),
                    revision_note TEXT DEFAULT '',
                    created_at TEXT DEFAULT (datetime('now')),
                    updated_at TEXT DEFAULT (datetime('now')),
                    UNIQUE (user_id, document_id, subtopic_id)
                );
            """)
            self._sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_lp_user ON learning_progress(user_id);")
            self._sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_lp_doc ON learning_progress(document_id);")
            self._sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_lp_sub_top ON learning_progress(subject, topic);")

    async def _get_pg_pool(self):
        if self._pg_pool is None and self.db_url:
            try:
                import asyncpg
                self._pg_pool = await asyncpg.create_pool(self.db_url)
            except Exception as e:
                logger.warning("Could not connect to PostgreSQL pool (%s). Falling back to SQLite.", e)
                self.db_url = None
                self._init_sqlite(":memory:")
        return self._pg_pool

    async def initialize_checkpoints(
        self,
        user_id: str,
        document_id: str,
        subject: str,
        topic: str,
        subtopics: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Idempotently create checkpoint records for subtopics with status 'zero'.
        Does NOT overwrite any existing progress records.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        pool = await self._get_pg_pool()

        if pool:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    for sub in subtopics:
                        sub_id = sub["subtopic_id"]
                        sub_title = sub["subtopic_title"]
                        await conn.execute(
                            """
                            INSERT INTO learning_progress
                            (user_id, document_id, subtopic_id, subject, topic, subtopic_title, status, revision_note, created_at, updated_at)
                            VALUES ($1, $2, $3, $4, $5, $6, 'zero', '', NOW(), NOW())
                            ON CONFLICT (user_id, document_id, subtopic_id) DO NOTHING;
                            """,
                            user_id, document_id, sub_id, subject, topic, sub_title,
                        )
            return await self.get_document_checkpoints(user_id, document_id)

        # SQLite execution
        with self._sqlite_conn:
            for sub in subtopics:
                self._sqlite_conn.execute(
                    """
                    INSERT INTO learning_progress
                    (user_id, document_id, subtopic_id, subject, topic, subtopic_title, status, revision_note, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'zero', '', ?, ?)
                    ON CONFLICT (user_id, document_id, subtopic_id) DO NOTHING;
                    """,
                    (user_id, document_id, sub["subtopic_id"], subject, topic, sub["subtopic_title"], now_iso, now_iso),
                )
        return await self.get_document_checkpoints(user_id, document_id)

    async def update_subtopic_progress(
        self,
        user_id: str,
        document_id: str,
        subtopic_id: str,
        status: str,
        revision_note: str = "",
        subject: str = "",
        topic: str = "",
        subtopic_title: str = "",
    ) -> Optional[dict[str, Any]]:
        """
        Update or upsert progress for a specific subtopic.
        Guarantees isolation by user_id.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        pool = await self._get_pg_pool()

        if pool:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    INSERT INTO learning_progress
                    (user_id, document_id, subtopic_id, subject, topic, subtopic_title, status, revision_note, created_at, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW(), NOW())
                    ON CONFLICT (user_id, document_id, subtopic_id)
                    DO UPDATE SET
                        status = EXCLUDED.status,
                        revision_note = EXCLUDED.revision_note,
                        updated_at = NOW()
                    RETURNING subtopic_id, subtopic_title, status, updated_at, revision_note;
                    """,
                    user_id, document_id, subtopic_id, subject, topic, subtopic_title, status, revision_note,
                )
                if row:
                    return {
                        "subtopic_id": row["subtopic_id"],
                        "subtopic_title": row["subtopic_title"],
                        "status": row["status"],
                        "updated_at": row["updated_at"].isoformat() if hasattr(row["updated_at"], "isoformat") else str(row["updated_at"]),
                        "revision_note": row["revision_note"] or "",
                    }
                return None

        # SQLite execution
        with self._sqlite_conn:
            # Check if record already exists to retain existing metadata if not provided
            existing = self._sqlite_conn.execute(
                "SELECT subject, topic, subtopic_title FROM learning_progress WHERE user_id = ? AND document_id = ? AND subtopic_id = ?",
                (user_id, document_id, subtopic_id),
            ).fetchone()

            if existing:
                subj = subject or existing["subject"]
                top = topic or existing["topic"]
                title = subtopic_title or existing["subtopic_title"]
            else:
                subj = subject
                top = topic
                title = subtopic_title

            self._sqlite_conn.execute(
                """
                INSERT INTO learning_progress
                (user_id, document_id, subtopic_id, subject, topic, subtopic_title, status, revision_note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (user_id, document_id, subtopic_id)
                DO UPDATE SET
                    status = excluded.status,
                    revision_note = excluded.revision_note,
                    updated_at = excluded.updated_at;
                """,
                (user_id, document_id, subtopic_id, subj, top, title, status, revision_note, now_iso, now_iso),
            )

            row = self._sqlite_conn.execute(
                "SELECT subtopic_id, subtopic_title, status, updated_at, revision_note FROM learning_progress WHERE user_id = ? AND document_id = ? AND subtopic_id = ?",
                (user_id, document_id, subtopic_id),
            ).fetchone()
            if row:
                return dict(row)
            return None

    async def get_document_checkpoints(
        self,
        user_id: str,
        document_id: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all checkpoints for a user and document."""
        pool = await self._get_pg_pool()
        if pool:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT subtopic_id, subtopic_title, status, updated_at, revision_note, subject, topic
                    FROM learning_progress
                    WHERE user_id = $1 AND document_id = $2
                    ORDER BY id ASC;
                    """,
                    user_id, document_id,
                )
                return [
                    {
                        "subtopic_id": r["subtopic_id"],
                        "subtopic_title": r["subtopic_title"],
                        "status": r["status"],
                        "updated_at": r["updated_at"].isoformat() if hasattr(r["updated_at"], "isoformat") else str(r["updated_at"]),
                        "revision_note": r["revision_note"] or "",
                        "subject": r["subject"],
                        "topic": r["topic"],
                    }
                    for r in rows
                ]

        with self._sqlite_conn:
            cursor = self._sqlite_conn.execute(
                """
                SELECT subtopic_id, subtopic_title, status, updated_at, revision_note, subject, topic
                FROM learning_progress
                WHERE user_id = ? AND document_id = ?
                ORDER BY id ASC;
                """,
                (user_id, document_id),
            )
            return [dict(r) for r in cursor.fetchall()]

    async def get_topic_progress(
        self,
        user_id: str,
        subject: str,
        topic: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all progress records for a user, subject, and topic."""
        pool = await self._get_pg_pool()
        if pool:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT document_id, subtopic_id, subtopic_title, status, updated_at, revision_note
                    FROM learning_progress
                    WHERE user_id = $1 AND subject = $2 AND topic = $3
                    ORDER BY updated_at DESC;
                    """,
                    user_id, subject, topic,
                )
                return [
                    {
                        "document_id": r["document_id"],
                        "subtopic_id": r["subtopic_id"],
                        "subtopic_title": r["subtopic_title"],
                        "status": r["status"],
                        "updated_at": r["updated_at"].isoformat() if hasattr(r["updated_at"], "isoformat") else str(r["updated_at"]),
                        "revision_note": r["revision_note"] or "",
                    }
                    for r in rows
                ]

        with self._sqlite_conn:
            cursor = self._sqlite_conn.execute(
                """
                SELECT document_id, subtopic_id, subtopic_title, status, updated_at, revision_note
                FROM learning_progress
                WHERE user_id = ? AND subject = ? AND topic = ?
                ORDER BY updated_at DESC;
                """,
                (user_id, subject, topic),
            )
            return [dict(r) for r in cursor.fetchall()]

    async def get_student_all_progress(
        self,
        user_id: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all learning progress records for a given user."""
        pool = await self._get_pg_pool()
        if pool:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT document_id, subtopic_id, subtopic_title, subject, topic, status, updated_at, revision_note
                    FROM learning_progress
                    WHERE user_id = $1
                    ORDER BY updated_at DESC;
                    """,
                    user_id,
                )
                return [
                    {
                        "document_id": r["document_id"],
                        "subtopic_id": r["subtopic_id"],
                        "subtopic_title": r["subtopic_title"],
                        "subject": r["subject"],
                        "topic": r["topic"],
                        "status": r["status"],
                        "updated_at": r["updated_at"].isoformat() if hasattr(r["updated_at"], "isoformat") else str(r["updated_at"]),
                        "revision_note": r["revision_note"] or "",
                    }
                    for r in rows
                ]

        with self._sqlite_conn:
            cursor = self._sqlite_conn.execute(
                """
                SELECT document_id, subtopic_id, subtopic_title, subject, topic, status, updated_at, revision_note
                FROM learning_progress
                WHERE user_id = ?
                ORDER BY updated_at DESC;
                """,
                (user_id,),
            )
            return [dict(r) for r in cursor.fetchall()]
