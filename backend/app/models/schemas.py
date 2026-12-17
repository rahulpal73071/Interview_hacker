"""Pydantic v2 data contracts for REST API and WebSocket streaming."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AIProvider(str, Enum):
    GEMINI = "gemini"
    OPENAI = "openai"
    OPENAI_COMPATIBLE = "openai_compatible"


class InterviewMode(str, Enum):
    TECHNICAL = "technical"
    HR = "hr"
    CODING = "coding"
    SYSTEM_DESIGN = "system_design"
    GENERAL = "general"


class ResponseLength(str, Enum):
    CONCISE = "concise"
    BALANCED = "balanced"
    DETAILED = "detailed"


class STTEngine(str, Enum):
    FASTER_WHISPER = "faster_whisper"
    GEMINI_STT = "gemini_stt"
    OPENAI_WHISPER = "openai_whisper"
    GROQ_WHISPER = "groq_whisper"
    WINDOWS_SAPI = "windows_sapi"


class DocumentType(str, Enum):
    RESUME = "resume"
    JOB_DESCRIPTION = "job_description"
    PROJECT = "project"
    NOTES = "notes"
    PREP = "prep"


class SourceTier(str, Enum):
    RESUME_EXPLICIT = "resume_explicit"
    DOCUMENT_INFERRED = "document_inferred"
    GENERAL_KNOWLEDGE = "general_knowledge"


class AudioDeviceInfo(BaseModel):
    index: int
    name: str
    kind: Literal["loopback", "microphone"]
    channels: int
    sample_rate: int
    is_default: bool = False


class SessionCreateRequest(BaseModel):
    title: str = Field(default="Live Interview Session", max_length=120)
    company: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=120)
    mode: InterviewMode = InterviewMode.TECHNICAL
    response_length: ResponseLength = ResponseLength.BALANCED
    provider: AIProvider | None = None
    model: str | None = None
    language: str = "en"
    system_device_index: int | None = None
    mic_device_index: int | None = None
    auto_answer: bool = True


class SessionUpdateRequest(BaseModel):
    title: str | None = None
    mode: InterviewMode | None = None
    response_length: ResponseLength | None = None
    provider: AIProvider | None = None
    model: str | None = None
    language: str | None = None
    system_device_index: int | None = None
    mic_device_index: int | None = None
    auto_answer: bool | None = None
    status: Literal["active", "paused", "ended"] | None = None


class SessionRecord(BaseModel):
    id: str
    title: str
    company: str = ""
    role: str = ""
    mode: InterviewMode = InterviewMode.TECHNICAL
    response_length: ResponseLength = ResponseLength.BALANCED
    provider: AIProvider = AIProvider.GEMINI
    model: str = ""
    language: str = "en"
    system_device_index: int | None = None
    mic_device_index: int | None = None
    auto_answer: bool = True
    status: Literal["active", "paused", "ended"] = "active"
    created_at: str
    updated_at: str


class TranscriptSegment(BaseModel):
    id: str
    session_id: str
    speaker: Literal["interviewer", "candidate", "manual"]
    text: str
    is_final: bool = True
    confidence: float = 1.0
    stt_latency_ms: float = 0.0
    created_at: str = Field(default_factory=utc_now_iso)


class QuestionClassification(BaseModel):
    is_question: bool
    is_complete: bool
    confidence: float = Field(ge=0.0, le=1.0)
    category: InterviewMode = InterviewMode.GENERAL
    is_follow_up: bool = False
    resolved_question: str
    reason: str = ""


class LatencyMetrics(BaseModel):
    stt_ms: float = 0.0
    retrieval_ms: float = 0.0
    ttft_ms: float = 0.0
    total_ms: float = 0.0
    tokens_approx: int = 0
    cancelled: bool = False


class AnswerRecord(BaseModel):
    id: str
    session_id: str
    question_text: str
    resolved_question: str
    category: InterviewMode
    answer_text: str
    provider: str
    model: str
    kb_sources: list[dict[str, Any]] = Field(default_factory=list)
    needs_confirmation: bool = False
    latency: LatencyMetrics = Field(default_factory=LatencyMetrics)
    created_at: str = Field(default_factory=utc_now_iso)


class ManualAskRequest(BaseModel):
    session_id: str
    question: str = Field(min_length=1, max_length=4000)
    speaker: Literal["interviewer", "manual"] = "manual"
    force: bool = True


class DocumentRecord(BaseModel):
    id: str
    filename: str
    doc_type: DocumentType
    char_count: int
    chunk_count: int
    pinned: bool = True
    created_at: str


class KnowledgeSearchResult(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    doc_type: DocumentType
    source_tier: SourceTier
    section_hint: str
    content: str
    score: float


class SettingsUpdateRequest(BaseModel):
    default_provider: AIProvider | None = None
    openai_api_key: str | None = None
    openai_model: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    openai_compat_base_url: str | None = None
    openai_compat_api_key: str | None = None
    openai_compat_model: str | None = None
    stt_engine: STTEngine | None = None
    whisper_model: str | None = None
    vad_silence_ms: int | None = Field(default=None, ge=200, le=3000)
    min_speech_ms: int | None = Field(default=None, ge=150, le=2000)
    auto_answer: bool | None = None
