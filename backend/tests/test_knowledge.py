"""Knowledge base chunking and hybrid FTS5 + BM25 retrieval tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.database import Database
from app.knowledge.parser import chunk_document
from app.knowledge.retriever import KnowledgeRetriever
from app.models.schemas import DocumentType, SourceTier


@pytest.mark.asyncio
async def test_kb_chunking_and_tiered_retrieval(tmp_path: Path) -> None:
    db = Database(tmp_path / "kb.db")
    await db.connect()
    try:
        resume_text = (
            "EXPERIENCE\n"
            "Software Engineer at FinStack (2023-2025)\n"
            "Built a Redis caching layer and PostgreSQL partial indexes that cut p95 latency by 42%.\n\n"
            "PROJECTS\n"
            "StreamFlow: Real-time FastAPI WebSocket pipeline handling 5k concurrent connections."
        )
        jd_text = (
            "REQUIREMENTS\n"
            "Looking for strong Python, FastAPI, SQLite/PostgreSQL indexing, and low-latency streaming APIs."
        )

        r_chunks = chunk_document(resume_text, DocumentType.RESUME)
        j_chunks = chunk_document(jd_text, DocumentType.JOB_DESCRIPTION)
        assert r_chunks and all(c["source_tier"] == SourceTier.RESUME_EXPLICIT.value for c in r_chunks)
        assert j_chunks and all(c["source_tier"] == SourceTier.DOCUMENT_INFERRED.value for c in j_chunks)

        await db.save_document("doc_res", "resume.txt", DocumentType.RESUME, "resume.txt", resume_text, r_chunks)
        await db.save_document("doc_jd", "jd.txt", DocumentType.JOB_DESCRIPTION, "jd.txt", jd_text, j_chunks)

        retriever = KnowledgeRetriever(db)
        await retriever.rebuild_index()

        results, elapsed_ms = await retriever.search("PostgreSQL indexing latency")
        assert elapsed_ms < 200.0
        assert len(results) >= 1
        assert results[0].source_tier == SourceTier.RESUME_EXPLICIT
        assert "42%" in results[0].content

        formatted = retriever.format_context_block(results)
        assert "EXPLICIT RESUME FACT" in formatted
    finally:
        await db.close()
