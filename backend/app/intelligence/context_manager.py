"""Rolling conversation memory, topic tracking, and duplicate suppression."""

from __future__ import annotations

import difflib
import re
import time
from collections import deque
from dataclasses import dataclass, field


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()


@dataclass
class TurnSummary:
    question: str
    answer_summary: str
    topic: str
    timestamp: float = field(default_factory=time.monotonic)


class ConversationContextManager:
    """Maintains token-efficient rolling context and suppresses duplicate requests."""

    def __init__(self, max_turns: int = 6, dedup_window_sec: float = 12.0) -> None:
        self.turns: deque[TurnSummary] = deque(maxlen=max_turns)
        self.recent_utterances: deque[tuple[str, float]] = deque(maxlen=15)
        self.dedup_window_sec = dedup_window_sec
        self.last_topic: str = ""
        self.last_question: str = ""
        self.active_question_norm: str = ""

    def is_duplicate_question(self, question: str) -> bool:
        """Prevent firing duplicate or near-identical AI requests back-to-back."""
        norm = _normalize(question)
        if not norm:
            return True
        now = time.monotonic()

        if self.active_question_norm:
            ratio = difflib.SequenceMatcher(None, norm, self.active_question_norm).ratio()
            if ratio >= 0.88:
                return True

        for prev_norm, ts in self.recent_utterances:
            if now - ts <= self.dedup_window_sec:
                ratio = difflib.SequenceMatcher(None, norm, prev_norm).ratio()
                if ratio >= 0.88:
                    return True
        return False

    def mark_question_dispatched(self, question: str) -> None:
        norm = _normalize(question)
        self.active_question_norm = norm
        self.recent_utterances.append((norm, time.monotonic()))
        self.last_question = question.strip()
        self.last_topic = self._extract_topic(question)

    def clear_active_question(self) -> None:
        self.active_question_norm = ""

    def record_completed_turn(self, question: str, answer_text: str) -> None:
        # Keep only a concise 1-2 sentence digest of previous answers to optimize tokens
        clean_ans = re.sub(r"\s+", " ", answer_text).strip()
        if len(clean_ans) > 220:
            clean_ans = clean_ans[:217].rsplit(" ", 1)[0] + "..."
        topic = self._extract_topic(question)
        self.turns.append(
            TurnSummary(
                question=question.strip(),
                answer_summary=clean_ans,
                topic=topic,
            )
        )
        self.last_topic = topic
        self.last_question = question.strip()
        self.active_question_norm = ""

    def format_rolling_history(self, max_chars: int = 1200) -> str:
        if not self.turns:
            return "None yet."
        parts: list[str] = []
        total = 0
        for t in reversed(self.turns):
            entry = f"Q: {t.question}\nA summary: {t.answer_summary}"
            if total + len(entry) > max_chars and parts:
                break
            parts.append(entry)
            total += len(entry)
        parts.reverse()
        return "\n\n".join(parts)

    @staticmethod
    def _extract_topic(question: str) -> str:
        cleaned = re.sub(r"\[Context from previous question:.*?\]", "", question).strip()
        cleaned = re.sub(
            r"^(?:what\s+is|what\s+are|explain|describe|tell\s+me\s+about|how\s+does|why\s+is)\s+",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        return cleaned.rstrip("?.! ").strip()[:100]
