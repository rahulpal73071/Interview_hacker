"""Async SQLite storage with WAL mode and FTS5 indexing for InterviewPilot."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import aiosqlite

from app.models.schemas import (
    AnswerRecord,
    DocumentRecord,
    DocumentType,
    InterviewMode,
    LatencyMetrics,
    ResponseLength,
    SessionCreateRequest,
    SessionRecord,
    SessionUpdateRequest,
    SourceTier,
    TranscriptSegment,
    utc_now_iso,
)


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'technical',
    response_length TEXT NOT NULL DEFAULT 'balanced',
    provider TEXT NOT NULL DEFAULT 'gemini',
    model TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'en',
    system_device_index INTEGER,
    mic_device_index INTEGER,
    auto_answer INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transcripts (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    speaker TEXT NOT NULL,
    text TEXT NOT NULL,
    is_final INTEGER NOT NULL DEFAULT 1,
    confidence REAL NOT NULL DEFAULT 1.0,
    stt_latency_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_transcripts_session_time
    ON transcripts(session_id, created_at);

CREATE TABLE IF NOT EXISTS answers (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    resolved_question TEXT NOT NULL,
    category TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    kb_sources_json TEXT NOT NULL DEFAULT '[]',
    needs_confirmation INTEGER NOT NULL DEFAULT 0,
    latency_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_answers_session_time
    ON answers(session_id, created_at);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    pinned INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    section_hint TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    source_tier TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chunks_doc
    ON document_chunks(document_id, chunk_index);

CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
    chunk_id UNINDEXED,
    document_id UNINDEXED,
    content,
    section_hint,
    tokenize = 'porter unicode61'
);
"""


class Database:
    """Thread-safe async SQLite repository."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.db_path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    async def create_session(
        self, req: SessionCreateRequest, default_provider: str, default_model: str
    ) -> SessionRecord:
        now = utc_now_iso()
        session_id = uuid.uuid4().hex[:12]
        provider = req.provider.value if req.provider else default_provider
        model = req.model or default_model
        await self.conn.execute(
            """
            INSERT INTO sessions (
                id, title, company, role, mode, response_length, provider, model,
                language, system_device_index, mic_device_index, auto_answer, status,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                session_id,
                req.title,
                req.company,
                req.role,
                req.mode.value,
                req.response_length.value,
                provider,
                model,
                req.language,
                req.system_device_index,
                req.mic_device_index,
                1 if req.auto_answer else 0,
                now,
                now,
            ),
        )
        await self.conn.commit()
        rec = await self.get_session(session_id)
        assert rec is not None
        return rec

    async def get_session(self, session_id: str) -> SessionRecord | None:
        cur = await self.conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        )
        row = await cur.fetchone()
        return self._row_to_session(row) if row else None

    async def list_sessions(self, query: str = "", limit: int = 50) -> list[SessionRecord]:
        q = query.strip()
        if not q:
            cur = await self.conn.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)
            )
        else:
            like = f"%{q}%"
            cur = await self.conn.execute(
                """
                SELECT DISTINCT s.*
                FROM sessions s
                LEFT JOIN transcripts t ON t.session_id = s.id
                LEFT JOIN answers a ON a.session_id = s.id
                WHERE s.title LIKE ?
                   OR s.company LIKE ?
                   OR s.role LIKE ?
                   OR t.text LIKE ?
                   OR a.question_text LIKE ?
                   OR a.answer_text LIKE ?
                ORDER BY s.updated_at DESC
                LIMIT ?
                """,
                (like, like, like, like, like, like, limit),
            )
        rows = await cur.fetchall()
        return [self._row_to_session(r) for r in rows]

    async def update_session(
        self, session_id: str, req: SessionUpdateRequest
    ) -> SessionRecord | None:
        existing = await self.get_session(session_id)
        if not existing:
            return None
        updates: dict[str, Any] = {"updated_at": utc_now_iso()}
        if req.title is not None:
            updates["title"] = req.title
        if req.mode is not None:
            updates["mode"] = req.mode.value
        if req.response_length is not None:
            updates["response_length"] = req.response_length.value
        if req.provider is not None:
            updates["provider"] = req.provider.value
        if req.model is not None:
            updates["model"] = req.model
        if req.language is not None:
            updates["language"] = req.language
        if req.system_device_index is not None:
            updates["system_device_index"] = req.system_device_index
        if req.mic_device_index is not None:
            updates["mic_device_index"] = req.mic_device_index
        if req.auto_answer is not None:
            updates["auto_answer"] = 1 if req.auto_answer else 0
        if req.status is not None:
            updates["status"] = req.status

        cols = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values()) + [session_id]
        await self.conn.execute(f"UPDATE sessions SET {cols} WHERE id = ?", vals)
        await self.conn.commit()
        return await self.get_session(session_id)

    async def delete_session(self, session_id: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM sessions WHERE id = ?", (session_id,)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    @staticmethod
    def _row_to_session(row: aiosqlite.Row) -> SessionRecord:
        return SessionRecord(
            id=row["id"],
            title=row["title"],
            company=row["company"],
            role=row["role"],
            mode=InterviewMode(row["mode"]),
            response_length=ResponseLength(row["response_length"]),
            provider=row["provider"],
            model=row["model"],
            language=row["language"],
            system_device_index=row["system_device_index"],
            mic_device_index=row["mic_device_index"],
            auto_answer=bool(row["auto_answer"]),
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ------------------------------------------------------------------
    # Transcripts & Answers
    # ------------------------------------------------------------------
    async def add_transcript(self, seg: TranscriptSegment) -> None:
        await self.conn.execute(
            """
            INSERT INTO transcripts (
                id, session_id, speaker, text, is_final, confidence, stt_latency_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                seg.id,
                seg.session_id,
                seg.speaker,
                seg.text,
                1 if seg.is_final else 0,
                seg.confidence,
                seg.stt_latency_ms,
                seg.created_at,
            ),
        )
        await self.conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (utc_now_iso(), seg.session_id),
        )
        await self.conn.commit()

    async def list_transcripts(self, session_id: str) -> list[TranscriptSegment]:
        cur = await self.conn.execute(
            "SELECT * FROM transcripts WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        rows = await cur.fetchall()
        return [
            TranscriptSegment(
                id=r["id"],
                session_id=r["session_id"],
                speaker=r["speaker"],
                text=r["text"],
                is_final=bool(r["is_final"]),
                confidence=r["confidence"],
                stt_latency_ms=r["stt_latency_ms"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def add_answer(self, ans: AnswerRecord) -> None:
        await self.conn.execute(
            """
            INSERT INTO answers (
                id, session_id, question_text, resolved_question, category,
                answer_text, provider, model, kb_sources_json, needs_confirmation,
                latency_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ans.id,
                ans.session_id,
                ans.question_text,
                ans.resolved_question,
                ans.category.value,
                ans.answer_text,
                ans.provider,
                ans.model,
                json.dumps(ans.kb_sources),
                1 if ans.needs_confirmation else 0,
                ans.latency.model_dump_json(),
                ans.created_at,
            ),
        )
        await self.conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (utc_now_iso(), ans.session_id),
        )
        await self.conn.commit()

    async def list_answers(self, session_id: str) -> list[AnswerRecord]:
        cur = await self.conn.execute(
            "SELECT * FROM answers WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        rows = await cur.fetchall()
        return [
            AnswerRecord(
                id=r["id"],
                session_id=r["session_id"],
                question_text=r["question_text"],
                resolved_question=r["resolved_question"],
                category=InterviewMode(r["category"]),
                answer_text=r["answer_text"],
                provider=r["provider"],
                model=r["model"],
                kb_sources=json.loads(r["kb_sources_json"] or "[]"),
                needs_confirmation=bool(r["needs_confirmation"]),
                latency=LatencyMetrics.model_validate_json(r["latency_json"] or "{}"),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Knowledge Base Documents & Chunks
    # ------------------------------------------------------------------
    async def save_document(
        self,
        doc_id: str,
        filename: str,
        doc_type: DocumentType,
        file_path: str,
        raw_text: str,
        chunks: list[dict[str, Any]],
        pinned: bool = True,
    ) -> DocumentRecord:
        now = utc_now_iso()
        await self.conn.execute(
            """
            INSERT INTO documents (
                id, filename, doc_type, file_path, raw_text, char_count, chunk_count, pinned, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                filename,
                doc_type.value,
                file_path,
                raw_text,
                len(raw_text),
                len(chunks),
                1 if pinned else 0,
                now,
            ),
        )
        for idx, ch in enumerate(chunks):
            chunk_id = ch["id"]
            await self.conn.execute(
                """
                INSERT INTO document_chunks (
                    id, document_id, chunk_index, section_hint, content, source_tier
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk_id,
                    doc_id,
                    idx,
                    ch["section_hint"],
                    ch["content"],
                    ch["source_tier"],
                ),
            )
            await self.conn.execute(
                """
                INSERT INTO document_chunks_fts (chunk_id, document_id, content, section_hint)
                VALUES (?, ?, ?, ?)
                """,
                (chunk_id, doc_id, ch["content"], ch["section_hint"]),
            )
        await self.conn.commit()
        return DocumentRecord(
            id=doc_id,
            filename=filename,
            doc_type=doc_type,
            char_count=len(raw_text),
            chunk_count=len(chunks),
            pinned=pinned,
            created_at=now,
        )

    async def list_documents(self) -> list[DocumentRecord]:
        cur = await self.conn.execute(
            "SELECT * FROM documents ORDER BY created_at DESC"
        )
        rows = await cur.fetchall()
        return [
            DocumentRecord(
                id=r["id"],
                filename=r["filename"],
                doc_type=DocumentType(r["doc_type"]),
                char_count=r["char_count"],
                chunk_count=r["chunk_count"],
                pinned=bool(r["pinned"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def delete_document(self, doc_id: str) -> bool:
        await self.conn.execute(
            "DELETE FROM document_chunks_fts WHERE document_id = ?", (doc_id,)
        )
        cur = await self.conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        await self.conn.commit()
        return cur.rowcount > 0

    async def get_all_chunks(self) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            """
            SELECT c.id AS chunk_id, c.document_id, c.chunk_index, c.section_hint,
                   c.content, c.source_tier, d.filename, d.doc_type, d.pinned
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            ORDER BY d.pinned DESC, c.chunk_index ASC
            """
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def fts_search_chunks(self, fts_query: str, limit: int = 12) -> list[dict[str, Any]]:
        if not fts_query.strip():
            return []
        cur = await self.conn.execute(
            """
            SELECT c.id AS chunk_id, c.document_id, c.chunk_index, c.section_hint,
                   c.content, c.source_tier, d.filename, d.doc_type, d.pinned,
                   bm25(document_chunks_fts) AS rank
            FROM document_chunks_fts f
            JOIN document_chunks c ON c.id = f.chunk_id
            JOIN documents d ON d.id = c.document_id
            WHERE document_chunks_fts MATCH ?
            ORDER BY rank ASC
            LIMIT ?
            """,
            (fts_query, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]
