"""Database persistence and session history search tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.database import Database
from app.models.schemas import (
    AnswerRecord,
    InterviewMode,
    LatencyMetrics,
    SessionCreateRequest,
    SessionUpdateRequest,
    TranscriptSegment,
)


@pytest.mark.asyncio
async def test_session_transcript_answer_lifecycle(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    await db.connect()
    try:
        sess = await db.create_session(
            SessionCreateRequest(
                title="Backend Engineer Interview",
                company="Acme",
                role="Senior Python Dev",
                mode=InterviewMode.TECHNICAL,
            ),
            default_provider="gemini",
            default_model="gemini-2.5-flash",
        )
        assert sess.company == "Acme"
        assert sess.status == "active"

        await db.add_transcript(
            TranscriptSegment(
                id="t1",
                session_id=sess.id,
                speaker="interviewer",
                text="How does PostgreSQL indexing work?",
                stt_latency_ms=142.5,
            )
        )
        await db.add_answer(
            AnswerRecord(
                id="a1",
                session_id=sess.id,
                question_text="How does PostgreSQL indexing work?",
                resolved_question="How does PostgreSQL indexing work?",
                category=InterviewMode.TECHNICAL,
                answer_text="PostgreSQL defaults to B-tree indexes for fast range and equality lookups.",
                provider="gemini",
                model="gemini-2.5-flash",
                latency=LatencyMetrics(stt_ms=142.5, retrieval_ms=3.1, ttft_ms=310.0, total_ms=650.0),
            )
        )

        # Search across answers/transcripts
        found = await db.list_sessions(query="PostgreSQL")
        assert len(found) == 1
        assert found[0].id == sess.id

        updated = await db.update_session(sess.id, SessionUpdateRequest(status="paused"))
        assert updated is not None
        assert updated.status == "paused"

        transcripts = await db.list_transcripts(sess.id)
        answers = await db.list_answers(sess.id)
        assert len(transcripts) == 1
        assert len(answers) == 1
        assert answers[0].latency.ttft_ms == 310.0

        assert await db.delete_session(sess.id) is True
        assert await db.get_session(sess.id) is None
    finally:
        await db.close()
