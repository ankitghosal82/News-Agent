"""SQLite persistence layer (WAL mode) for DispatchOS."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.core.config import get_settings
from app.models.schemas import (
    AnalyticsOverview,
    BeatCreateRequest,
    BeatItem,
    ChatMessage,
    EditionDetail,
    EditionSummary,
    utc_now_iso,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS editions (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    editorial_format TEXT NOT NULL,
    audience TEXT NOT NULL,
    depth TEXT NOT NULL,
    time_window TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    is_bookmarked INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    trust_score INTEGER NOT NULL DEFAULT 80,
    reading_time_minutes INTEGER NOT NULL DEFAULT 3,
    word_count INTEGER NOT NULL DEFAULT 0,
    source_count INTEGER NOT NULL DEFAULT 0,
    beat_id TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_editions_created_at ON editions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_editions_bookmarked ON editions(is_bookmarked);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    edition_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    cited_source_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY(edition_id) REFERENCES editions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chat_edition ON chat_messages(edition_id, created_at ASC);

CREATE TABLE IF NOT EXISTS beats (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    topic_query TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Technology',
    editorial_format TEXT NOT NULL DEFAULT 'smart_brevity',
    audience TEXT NOT NULL DEFAULT 'executive',
    cadence TEXT NOT NULL DEFAULT 'daily',
    is_active INTEGER NOT NULL DEFAULT 1,
    run_count INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT,
    last_edition_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_preferences (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id TEXT PRIMARY KEY,
    edition_id TEXT,
    topic TEXT NOT NULL,
    provider TEXT NOT NULL,
    status TEXT NOT NULL,
    total_latency_ms INTEGER NOT NULL DEFAULT 0,
    source_count INTEGER NOT NULL DEFAULT 0,
    trust_score INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TEXT NOT NULL
);
"""


class NewsroomDB:
    """Thread-safe SQLite repository with WAL mode."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or str(get_settings().db_file)
        self._lock = threading.RLock()
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._lock, self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    # --- Editions ---

    def save_edition(self, edition: EditionDetail) -> EditionDetail:
        now = utc_now_iso()
        edition.updated_at = now
        if not edition.created_at:
            edition.created_at = now
        payload = edition.model_dump_json()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO editions (
                    id, topic, title, subtitle, category, editorial_format, audience,
                    depth, time_window, provider, model, is_demo, is_bookmarked,
                    tags_json, trust_score, reading_time_minutes, word_count,
                    source_count, beat_id, payload_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    subtitle=excluded.subtitle,
                    category=excluded.category,
                    editorial_format=excluded.editorial_format,
                    is_bookmarked=excluded.is_bookmarked,
                    tags_json=excluded.tags_json,
                    trust_score=excluded.trust_score,
                    reading_time_minutes=excluded.reading_time_minutes,
                    word_count=excluded.word_count,
                    source_count=excluded.source_count,
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (
                    edition.id,
                    edition.topic,
                    edition.title,
                    edition.subtitle,
                    edition.category,
                    edition.editorial_format,
                    edition.audience,
                    edition.depth,
                    edition.time_window,
                    edition.provider,
                    edition.model,
                    1 if edition.is_demo else 0,
                    1 if edition.is_bookmarked else 0,
                    json.dumps(edition.tags),
                    edition.metrics.trust_score,
                    edition.metrics.reading_time_minutes,
                    edition.metrics.word_count,
                    len(edition.sources),
                    edition.beat_id,
                    payload,
                    edition.created_at,
                    edition.updated_at,
                ),
            )
            if edition.beat_id:
                conn.execute(
                    """
                    UPDATE beats
                    SET run_count = run_count + 1, last_run_at = ?, last_edition_id = ?
                    WHERE id = ?
                    """,
                    (now, edition.id, edition.beat_id),
                )
        return edition

    def list_editions(
        self,
        *,
        search: str = "",
        bookmarked_only: bool = False,
        editorial_format: str = "",
        category: str = "",
        limit: int = 50,
    ) -> list[EditionSummary]:
        clauses: list[str] = []
        params: list[Any] = []
        if bookmarked_only:
            clauses.append("is_bookmarked = 1")
        if editorial_format:
            clauses.append("editorial_format = ?")
            params.append(editorial_format)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(topic LIKE ? OR title LIKE ? OR subtitle LIKE ? OR tags_json LIKE ?)")
            params.extend([like, like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, topic, title, subtitle, category, editorial_format, audience,
                   depth, time_window, provider, model, is_demo, is_bookmarked,
                   tags_json, trust_score, reading_time_minutes, word_count,
                   source_count, created_at
            FROM editions
            {where}
            ORDER BY created_at DESC
            LIMIT ?
        """
        params.append(limit)
        with self._lock, self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            EditionSummary(
                id=r["id"],
                topic=r["topic"],
                title=r["title"],
                subtitle=r["subtitle"],
                category=r["category"],
                editorial_format=r["editorial_format"],
                audience=r["audience"],
                depth=r["depth"],
                time_window=r["time_window"],
                provider=r["provider"],
                model=r["model"],
                is_demo=bool(r["is_demo"]),
                is_bookmarked=bool(r["is_bookmarked"]),
                tags=json.loads(r["tags_json"]),
                trust_score=r["trust_score"],
                reading_time_minutes=r["reading_time_minutes"],
                word_count=r["word_count"],
                source_count=r["source_count"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_edition(self, edition_id: str) -> EditionDetail | None:
        with self._lock, self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json, is_bookmarked, tags_json, title FROM editions WHERE id = ?",
                (edition_id,),
            ).fetchone()
        if not row:
            return None
        ed = EditionDetail.model_validate_json(row["payload_json"])
        ed.is_bookmarked = bool(row["is_bookmarked"])
        ed.tags = json.loads(row["tags_json"])
        ed.title = row["title"]
        return ed

    def update_edition(
        self,
        edition_id: str,
        *,
        is_bookmarked: bool | None = None,
        tags: list[str] | None = None,
        title: str | None = None,
    ) -> EditionDetail | None:
        ed = self.get_edition(edition_id)
        if not ed:
            return None
        if is_bookmarked is not None:
            ed.is_bookmarked = is_bookmarked
        if tags is not None:
            ed.tags = [t.strip() for t in tags if t.strip()][:10]
        if title is not None and title.strip():
            ed.title = title.strip()
        return self.save_edition(ed)

    def delete_edition(self, edition_id: str) -> bool:
        with self._lock, self.connect() as conn:
            cur = conn.execute("DELETE FROM editions WHERE id = ?", (edition_id,))
            return cur.rowcount > 0

    def count_editions(self) -> int:
        with self._lock, self.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM editions").fetchone()[0])

    # --- Chat ---

    def add_chat_message(
        self,
        edition_id: str,
        role: str,
        content: str,
        cited_source_ids: list[int] | None = None,
    ) -> ChatMessage:
        msg = ChatMessage(
            id=str(uuid.uuid4()),
            edition_id=edition_id,
            role=role,  # type: ignore[arg-type]
            content=content,
            cited_source_ids=cited_source_ids or [],
            created_at=utc_now_iso(),
        )
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages (id, edition_id, role, content, cited_source_ids_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.id,
                    msg.edition_id,
                    msg.role,
                    msg.content,
                    json.dumps(msg.cited_source_ids),
                    msg.created_at,
                ),
            )
        return msg

    def list_chat_messages(self, edition_id: str) -> list[ChatMessage]:
        with self._lock, self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, edition_id, role, content, cited_source_ids_json, created_at
                FROM chat_messages
                WHERE edition_id = ?
                ORDER BY created_at ASC
                """,
                (edition_id,),
            ).fetchall()
        return [
            ChatMessage(
                id=r["id"],
                edition_id=r["edition_id"],
                role=r["role"],
                content=r["content"],
                cited_source_ids=json.loads(r["cited_source_ids_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Beats ---

    def create_beat(self, req: BeatCreateRequest) -> BeatItem:
        beat = BeatItem(
            id=f"beat_{uuid.uuid4().hex[:10]}",
            name=req.name.strip(),
            topic_query=req.topic_query.strip(),
            category=req.category.strip() or "Technology",
            editorial_format=req.editorial_format,
            audience=req.audience,
            cadence=req.cadence,
            is_active=True,
            run_count=0,
            last_run_at=None,
            last_edition_id=None,
            created_at=utc_now_iso(),
        )
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO beats (
                    id, name, topic_query, category, editorial_format, audience,
                    cadence, is_active, run_count, last_run_at, last_edition_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    beat.id,
                    beat.name,
                    beat.topic_query,
                    beat.category,
                    beat.editorial_format,
                    beat.audience,
                    beat.cadence,
                    1,
                    0,
                    None,
                    None,
                    beat.created_at,
                ),
            )
        return beat

    def list_beats(self) -> list[BeatItem]:
        with self._lock, self.connect() as conn:
            rows = conn.execute("SELECT * FROM beats ORDER BY created_at DESC").fetchall()
        return [
            BeatItem(
                id=r["id"],
                name=r["name"],
                topic_query=r["topic_query"],
                category=r["category"],
                editorial_format=r["editorial_format"],
                audience=r["audience"],
                cadence=r["cadence"],
                is_active=bool(r["is_active"]),
                run_count=r["run_count"],
                last_run_at=r["last_run_at"],
                last_edition_id=r["last_edition_id"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_beat(self, beat_id: str) -> BeatItem | None:
        with self._lock, self.connect() as conn:
            r = conn.execute("SELECT * FROM beats WHERE id = ?", (beat_id,)).fetchone()
        if not r:
            return None
        return BeatItem(
            id=r["id"],
            name=r["name"],
            topic_query=r["topic_query"],
            category=r["category"],
            editorial_format=r["editorial_format"],
            audience=r["audience"],
            cadence=r["cadence"],
            is_active=bool(r["is_active"]),
            run_count=r["run_count"],
            last_run_at=r["last_run_at"],
            last_edition_id=r["last_edition_id"],
            created_at=r["created_at"],
        )

    def delete_beat(self, beat_id: str) -> bool:
        with self._lock, self.connect() as conn:
            cur = conn.execute("DELETE FROM beats WHERE id = ?", (beat_id,))
            return cur.rowcount > 0

    # --- Preferences ---

    def set_preference(self, key: str, value: Any) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_preferences (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json=excluded.value_json,
                    updated_at=excluded.updated_at
                """,
                (key, json.dumps(value), utc_now_iso()),
            )

    def get_preferences(self) -> dict[str, Any]:
        with self._lock, self.connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM app_preferences").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}

    # --- Pipeline runs & analytics ---

    def record_pipeline_run(
        self,
        *,
        edition_id: str | None,
        topic: str,
        provider: str,
        status: str,
        total_latency_ms: int,
        source_count: int,
        trust_score: int,
        error_message: str | None = None,
    ) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO pipeline_runs (
                    id, edition_id, topic, provider, status,
                    total_latency_ms, source_count, trust_score, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"run_{uuid.uuid4().hex[:10]}",
                    edition_id,
                    topic,
                    provider,
                    status,
                    total_latency_ms,
                    source_count,
                    trust_score,
                    error_message,
                    utc_now_iso(),
                ),
            )

    def get_analytics(self) -> AnalyticsOverview:
        with self._lock, self.connect() as conn:
            ed_rows = conn.execute(
                "SELECT editorial_format, category, is_bookmarked, trust_score, source_count, payload_json FROM editions"
            ).fetchall()
            total_beats = int(conn.execute("SELECT COUNT(*) FROM beats").fetchone()[0])
            run_rows = conn.execute(
                "SELECT id, edition_id, topic, provider, status, total_latency_ms, source_count, trust_score, created_at FROM pipeline_runs ORDER BY created_at DESC LIMIT 12"
            ).fetchall()

        formats_breakdown: dict[str, int] = {}
        categories_breakdown: dict[str, int] = {}
        total_sources = 0
        total_claims = 0
        bookmarked = 0
        trust_scores: list[int] = []

        for r in ed_rows:
            fmt = r["editorial_format"]
            cat = r["category"]
            formats_breakdown[fmt] = formats_breakdown.get(fmt, 0) + 1
            categories_breakdown[cat] = categories_breakdown.get(cat, 0) + 1
            if r["is_bookmarked"]:
                bookmarked += 1
            total_sources += int(r["source_count"])
            trust_scores.append(int(r["trust_score"]))
            try:
                payload = json.loads(r["payload_json"])
                total_claims += len(payload.get("claims", []))
            except json.JSONDecodeError:
                pass

        return AnalyticsOverview(
            total_editions=len(ed_rows),
            bookmarked_editions=bookmarked,
            total_sources_verified=total_sources,
            total_claims_audited=total_claims,
            average_trust_score=round(sum(trust_scores) / len(trust_scores), 1) if trust_scores else 0.0,
            total_beats=total_beats,
            formats_breakdown=formats_breakdown,
            categories_breakdown=categories_breakdown,
            recent_runs=[dict(r) for r in run_rows],
        )


_db_instance: Any = None


def get_db() -> Any:
    global _db_instance
    if _db_instance is None:
        from app.db.firebase_db import build_firebase_db_if_configured

        _db_instance = build_firebase_db_if_configured() or NewsroomDB()
    return _db_instance
