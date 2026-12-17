import { create } from "zustand";
import { api } from "../services/api";
import type {
  AnswerRecord,
  AudioDeviceInfo,
  DocumentRecord,
  KBSourceBadge,
  LatencyMetrics,
  LiveStatus,
  PublicSettings,
  SessionRecord,
  TranscriptSegment,
} from "../types";

export interface StreamingAnswerDraft {
  answer_id: string;
  question_text: string;
  resolved_question: string;
  category: string;
  provider: string;
  model: string;
  kb_sources: KBSourceBadge[];
  retrieval_ms: number;
  text: string;
}

interface AppState {
  backendHealthy: boolean;
  devices: AudioDeviceInfo[];
  settings: PublicSettings | null;
  documents: DocumentRecord[];
  sessions: SessionRecord[];
  activeSession: SessionRecord | null;
  transcripts: TranscriptSegment[];
  partials: Record<string, string>;
  answers: AnswerRecord[];
  streamingDraft: StreamingAnswerDraft | null;
  liveStatus: LiveStatus;
  audioLevels: Record<string, number>;
  lastDiagnostics: LatencyMetrics | null;
  lastError: string | null;

  refreshBootstrap: () => Promise<void>;
  loadSession: (sessionId: string) => Promise<void>;
  setLiveStatus: (s: LiveStatus) => void;
  setAudioLevel: (speaker: string, rms: number) => void;
  setPartialTranscript: (speaker: string, text: string) => void;
  addFinalTranscript: (seg: TranscriptSegment) => void;
  startAnswerStream: (draft: Omit<StreamingAnswerDraft, "text">) => void;
  appendAnswerChunk: (answerId: string, delta: string) => void;
  finishAnswerStream: (record: AnswerRecord) => void;
  cancelAnswerStream: (answerId: string) => void;
  setDiagnostics: (m: LatencyMetrics) => void;
  setError: (msg: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  backendHealthy: false,
  devices: [],
  settings: null,
  documents: [],
  sessions: [],
  activeSession: null,
  transcripts: [],
  partials: {},
  answers: [],
  streamingDraft: null,
  liveStatus: {
    audio_active: false,
    paused: false,
    stt_state: "idle",
    ai_state: "idle",
  },
  audioLevels: {},
  lastDiagnostics: null,
  lastError: null,

  refreshBootstrap: async () => {
    try {
      await api.health();
      const [devices, settings, documents, sessions] = await Promise.all([
        api.listDevices(),
        api.getSettings(),
        api.listDocuments(),
        api.listSessions(),
      ]);
      set({
        backendHealthy: true,
        devices,
        settings,
        documents,
        sessions,
        lastError: null,
      });
    } catch (err) {
      set({
        backendHealthy: false,
        lastError: err instanceof Error ? err.message : "Backend unreachable",
      });
    }
  },

  loadSession: async (sessionId: string) => {
    const detail = await api.getSessionDetail(sessionId);
    set({
      activeSession: detail.session,
      transcripts: detail.transcripts,
      answers: detail.answers,
      partials: {},
      streamingDraft: null,
      lastDiagnostics:
        detail.answers.length > 0
          ? detail.answers[detail.answers.length - 1].latency
          : null,
    });
    if (window.interviewPilot) {
      window.interviewPilot.setActiveSession(sessionId).catch(() => {});
    }
  },

  setLiveStatus: (liveStatus) => set({ liveStatus }),
  setAudioLevel: (speaker, rms) =>
    set((s) => ({ audioLevels: { ...s.audioLevels, [speaker]: rms } })),
  setPartialTranscript: (speaker, text) =>
    set((s) => ({ partials: { ...s.partials, [speaker]: text } })),
  addFinalTranscript: (seg) =>
    set((s) => {
      const nextPartials = { ...s.partials };
      delete nextPartials[seg.speaker];
      const exists = s.transcripts.some((t) => t.id === seg.id);
      return {
        partials: nextPartials,
        transcripts: exists ? s.transcripts : [...s.transcripts, seg],
      };
    }),
  startAnswerStream: (draft) =>
    set({ streamingDraft: { ...draft, text: "" }, lastError: null }),
  appendAnswerChunk: (answerId, delta) =>
    set((s) => {
      if (!s.streamingDraft || s.streamingDraft.answer_id !== answerId) return s;
      return {
        streamingDraft: {
          ...s.streamingDraft,
          text: s.streamingDraft.text + delta,
        },
      };
    }),
  finishAnswerStream: (record) =>
    set((s) => ({
      streamingDraft: null,
      answers: s.answers.some((a) => a.id === record.id)
        ? s.answers
        : [...s.answers, record],
      lastDiagnostics: record.latency,
    })),
  cancelAnswerStream: (answerId) =>
    set((s) =>
      s.streamingDraft?.answer_id === answerId ? { streamingDraft: null } : s
    ),
  setDiagnostics: (lastDiagnostics) => set({ lastDiagnostics }),
  setError: (lastError) => set({ lastError }),
}));
