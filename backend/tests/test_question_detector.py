"""Question detection, completeness, category routing, and follow-up coreference tests."""

from __future__ import annotations

from app.intelligence.question_detector import detect_question
from app.models.schemas import InterviewMode


def test_detects_technical_question_and_followup_coreference() -> None:
    q1 = detect_question("What is database indexing?")
    assert q1.is_question is True
    assert q1.is_complete is True
    assert q1.category == InterviewMode.TECHNICAL
    assert q1.confidence >= 0.7

    q2 = detect_question(
        "What are its disadvantages?",
        last_topic="database indexing",
        last_question="What is database indexing?",
    )
    assert q2.is_question is True
    assert q2.is_complete is True
    assert q2.is_follow_up is True
    assert "database indexing" in q2.resolved_question.lower()


def test_gates_incomplete_fragment_and_filler() -> None:
    frag = detect_question("How does the")
    assert frag.is_complete is False
    assert frag.confidence < 0.45

    filler = detect_question("Okay, got it, thanks.")
    assert filler.is_question is False


def test_classifies_coding_hr_and_system_design() -> None:
    coding = detect_question("Write a function to detect a cycle in a linked list and give time complexity.")
    assert coding.category == InterviewMode.CODING

    hr = detect_question("Tell me about a time you resolved a conflict with a stakeholder.")
    assert hr.category == InterviewMode.HR

    sys_design = detect_question("How would you design a scalable URL shortener for 10 million users?")
    assert sys_design.category == InterviewMode.SYSTEM_DESIGN
