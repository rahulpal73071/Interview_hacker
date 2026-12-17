export type AIProvider = "gemini" | "openai" | "openai_compatible";
export type InterviewMode = "technical" | "hr" | "coding" | "system_design" | "general";
export type ResponseLength = "concise" | "balanced" | "detailed";
export type STTEngine =
  | "faster_whisper"
  | "gemini_stt"
  | "openai_whisper"
  | "groq_whisper"
  | "windows_sapi";
export type DocumentType = "resume" | "job_description" | "project" | "notes" | "prep";

export interface AudioDeviceInfo {
  index: number;
  name: string;
  kind: "loopback" | "microphone";
  channels: number;
  sample_rate: number;
  is_default: boolean;
}

export interface SessionRecord {
  id: string;
  title: string;
  company: string;
  role: string;
  mode: InterviewMode;
  response_length: ResponseLength;
  provider: AIProvider;
  model: string;
  language: string;
  system_device_index: number | null;
  mic_device_index: number | null;
  auto_answer: boolean;
  status: "active" | "paused" | "ended";
  created_at: string;
  updated_at: string;
}

export interface TranscriptSegment {
  id: string;
  session_id: string;
  speaker: "interviewer" | "candidate" | "manual";
  text: string;
  is_final: boolean;
  confidence: number;
  stt_latency_ms: number;
  created_at: string;
}

export interface LatencyMetrics {
  stt_ms: number;
  retrieval_ms: number;
  ttft_ms: number;
  total_ms: number;
  tokens_approx: number;
  cancelled: boolean;
}

export interface KBSourceBadge {
  filename: string;
  doc_type: DocumentType;
  source_tier: "resume_explicit" | "document_inferred" | "general_knowledge";
  section_hint: string;
  score: number;
}

export interface AnswerRecord {
  id: string;
  session_id: string;
  question_text: string;
  resolved_question: string;
  category: InterviewMode;
  answer_text: string;
  provider: string;
  model: string;
  kb_sources: KBSourceBadge[];
  needs_confirmation: boolean;
  latency: LatencyMetrics;
  created_at: string;
}

export interface DocumentRecord {
  id: string;
  filename: string;
  doc_type: DocumentType;
  char_count: number;
  chunk_count: number;
  pinned: boolean;
  created_at: string;
}

export interface PublicSettings {
  default_provider: AIProvider;
  openai_model: string;
  gemini_model: string;
  openai_compat_base_url: string;
  openai_compat_model: string;
  stt_engine: STTEngine;
  whisper_model: string;
  vad_silence_ms: number;
  min_speech_ms: number;
  auto_answer: boolean;
  providers: {
    gemini: { configured: boolean; masked_key: string; model: string };
    openai: { configured: boolean; masked_key: string; model: string };
    openai_compatible: {
      configured: boolean;
      masked_key: string;
      base_url: string;
      model: string;
    };
  };
}

export interface LiveStatus {
  audio_active: boolean;
  paused: boolean;
  stt_state: string;
  ai_state: string;
}
