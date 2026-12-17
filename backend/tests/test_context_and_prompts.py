"""Context deduplication, rolling history, and natural prompt tests."""

from __future__ import annotations

from app.intelligence.context_manager import ConversationContextManager
from app.intelligence.prompt_builder import build_messages
from app.models.schemas import (
    DocumentType,
    InterviewMode,
    KnowledgeSearchResult,
    ResponseLength,
    SourceTier,
)


def test_duplicate_suppression_and_rolling_history() -> None:
    ctx = ConversationContextManager(max_turns=3, dedup_window_sec=10.0)
    ctx.mark_question_dispatched("What is Redis?")
    assert ctx.is_duplicate_question("What is Redis?") is True
    assert ctx.is_duplicate_question("what is redis") is True
    assert ctx.is_duplicate_question("How does Kafka partitioning work?") is False

    ctx.record_completed_turn("What is Redis?", "Redis is an in-memory key-value data store used for caching.")
    history = ctx.format_rolling_history()
    assert "What is Redis?" in history
    assert "in-memory key-value" in history


def test_prompt_builder_enforces_grounding_and_natural_style() -> None:
    kb = [
        KnowledgeSearchResult(
            chunk_id="c1",
            document_id="d1",
            filename="resume.pdf",
            doc_type=DocumentType.RESUME,
            source_tier=SourceTier.RESUME_EXPLICIT,
            section_hint="Experience",
            content="Built FastAPI microservices with SQLite WAL caching.",
            score=2.5,
        )
    ]
    sys_p, usr_p = build_messages(
        question="Tell me about a backend optimization you built.",
        resolved_question="Tell me about a backend optimization you built.",
        mode=InterviewMode.HR,
        response_length=ResponseLength.CONCISE,
        kb_results=kb,
        rolling_history="None yet.",
        company="Linear",
        role="Backend Engineer",
    )
    assert "NEVER invent" in sys_p
    assert "Great question" in sys_p
    assert "EXPLICIT RESUME FACT" in usr_p
    assert "FastAPI microservices" in usr_p
    assert "Linear" in usr_p
