"""Incremental question detection, completeness gating, and follow-up resolution."""

from __future__ import annotations

import re

from app.models.schemas import InterviewMode, QuestionClassification

QUESTION_START_RE = re.compile(
    r"^(?:what|why|how|when|where|which|who|whom|whose|can|could|would|will|do|does|did|is|are|was|were|have|has|had|should|explain|describe|tell\s+me|walk\s+me\s+through|compare|contrast|design|implement|write|solve|optimize|debug|give\s+me)\b",
    re.IGNORECASE,
)

QUESTION_PHRASE_RE = re.compile(
    r"\b(?:what\s+is|what\s+are|how\s+does|how\s+do|how\s+would\s+you|why\s+do|why\s+is|difference\s+between|pros\s+and\s+cons|advantages|disadvantages|trade[- ]?offs?|tell\s+me\s+about|walk\s+me\s+through|can\s+you\s+explain|have\s+you\s+ever|design\s+a|implement\s+a)\b",
    re.IGNORECASE,
)

INCOMPLETE_ENDINGS = (
    "and",
    "or",
    "but",
    "the",
    "a",
    "an",
    "to",
    "of",
    "in",
    "on",
    "for",
    "with",
    "about",
    "like",
    "that",
    "which",
    "because",
    "if",
    "when",
    "where",
    "how",
    "what",
)

FILLER_ONLY_RE = re.compile(
    r"^(?:um+|uh+|ah+|okay|ok|right|yeah|yes|no|sure|alright|got\s+it|makes\s+sense|thank\s+you|thanks|hello|hi|good\s+morning|can\s+you\s+hear\s+me)[.!?,\s]*$",
    re.IGNORECASE,
)

FOLLOWUP_PRONOUN_RE = re.compile(
    r"\b(?:it|its|they|them|their|theirs|this|that|these|those|such|the\s+same)\b",
    re.IGNORECASE,
)

CODING_KEYWORDS = (
    "leetcode",
    "algorithm",
    "time complexity",
    "space complexity",
    "big o",
    "array",
    "linked list",
    "binary tree",
    "graph",
    "dynamic programming",
    "dfs",
    "bfs",
    "hash map",
    "sliding window",
    "two pointers",
    "write a function",
    "implement",
    "sort",
    "subarray",
    "palindrome",
    "recursion",
)

SYSTEM_DESIGN_KEYWORDS = (
    "system design",
    "architect",
    "architecture",
    "scale",
    "scalable",
    "million users",
    "qps",
    "throughput",
    "load balancer",
    "sharding",
    "partitioning",
    "rate limiter",
    "url shortener",
    "news feed",
    "chat system",
    "notification system",
    "distributed",
    "cache invalidation",
    "message queue",
    "kafka",
    "high availability",
)

HR_KEYWORDS = (
    "tell me about yourself",
    "weakness",
    "strength",
    "conflict",
    "disagreement",
    "challenging situation",
    "mistake",
    "failure",
    "leadership",
    "teamwork",
    "tight deadline",
    "why this company",
    "why do you want",
    "where do you see yourself",
    "proud of",
    "feedback",
    "manager",
    "stakeholder",
)

TECHNICAL_KEYWORDS = (
    "database",
    "index",
    "indexing",
    "sql",
    "nosql",
    "acid",
    "cap theorem",
    "http",
    "rest",
    "graphql",
    "websocket",
    "docker",
    "kubernetes",
    "microservice",
    "thread",
    "process",
    "async",
    "concurrency",
    "memory",
    "garbage collection",
    "react",
    "python",
    "fastapi",
    "typescript",
    "authentication",
    "jwt",
    "oauth",
    "cache",
    "redis",
    "ci/cd",
)


def classify_category(text: str, default_mode: InterviewMode) -> InterviewMode:
    low = text.lower()
    if any(k in low for k in SYSTEM_DESIGN_KEYWORDS):
        return InterviewMode.SYSTEM_DESIGN
    if any(k in low for k in CODING_KEYWORDS):
        return InterviewMode.CODING
    if any(k in low for k in HR_KEYWORDS):
        return InterviewMode.HR
    if any(k in low for k in TECHNICAL_KEYWORDS):
        return InterviewMode.TECHNICAL
    return default_mode


def detect_question(
    utterance: str,
    last_topic: str = "",
    last_question: str = "",
    default_mode: InterviewMode = InterviewMode.TECHNICAL,
    force: bool = False,
) -> QuestionClassification:
    """Determine if an utterance is a complete, answerable interview question."""
    text = re.sub(r"\s+", " ", utterance).strip()
    if not text:
        return QuestionClassification(
            is_question=False,
            is_complete=False,
            confidence=0.0,
            category=default_mode,
            resolved_question="",
            reason="Empty input",
        )

    if not force and FILLER_ONLY_RE.match(text):
        return QuestionClassification(
            is_question=False,
            is_complete=False,
            confidence=0.1,
            category=default_mode,
            resolved_question=text,
            reason="Conversational filler",
        )

    words = text.split()
    last_word = words[-1].rstrip(".,?!:;").lower()
    has_q_mark = text.endswith("?")
    starts_q = bool(QUESTION_START_RE.match(text))
    has_q_phrase = bool(QUESTION_PHRASE_RE.search(text))

    is_complete = True
    if not force:
        if len(words) < 3 and not has_q_mark:
            is_complete = False
        elif not has_q_mark and last_word in INCOMPLETE_ENDINGS:
            is_complete = False

    is_question = force or has_q_mark or starts_q or has_q_phrase
    confidence = 0.0
    if force:
        confidence = 0.98
    else:
        if has_q_mark:
            confidence += 0.45
        if starts_q:
            confidence += 0.35
        if has_q_phrase:
            confidence += 0.3
        if len(words) >= 5:
            confidence += 0.15
        if not is_complete:
            confidence *= 0.4
        confidence = min(1.0, round(confidence, 2))

    # Follow-up detection & lightweight coreference enrichment
    is_follow_up = False
    resolved = text
    if (last_topic or last_question) and FOLLOWUP_PRONOUN_RE.search(text):
        # Short or pronoun-dependent utterance likely builds on previous question
        if len(words) <= 14 or starts_q or has_q_mark:
            is_follow_up = True
            anchor = last_topic or last_question
            resolved = f"{text} [Context from previous question: {anchor}]"

    category = classify_category(resolved, default_mode)
    reason = "Explicit question" if is_question else "Statement without clear prompt"
    if not is_complete:
        reason = "Fragment looks incomplete; waiting for more speech"

    return QuestionClassification(
        is_question=is_question,
        is_complete=is_complete,
        confidence=confidence,
        category=category,
        is_follow_up=is_follow_up,
        resolved_question=resolved,
        reason=reason,
    )
