import type {
  AnswerRecord,
  AudioDeviceInfo,
  DocumentRecord,
  DocumentType,
  PublicSettings,
  SessionRecord,
  TranscriptSegment,
} from "../types";

const BASE_URL = "http://127.0.0.1:8765";
export const WS_BASE_URL = "ws://127.0.0.1:8765";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const json = await res.json();
      detail = json.detail || detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    request<{ status: string; version: string; uptime_sec: number; data_dir: string }>(
      "/api/health"
    ),

  listDevices: () => request<AudioDeviceInfo[]>("/api/devices"),

  getSettings: () => request<PublicSettings>("/api/settings"),
  updateSettings: (payload: Record<string, unknown>) =>
    request<PublicSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listDocuments: () => request<DocumentRecord[]>("/api/documents"),
  uploadDocument: (file: File, docType: DocumentType, pinned = true) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("doc_type", docType);
    fd.append("pinned", String(pinned));
    return request<DocumentRecord>("/api/documents", { method: "POST", body: fd });
  },
  deleteDocument: (docId: string) =>
    request<{ deleted: boolean }>(`/api/documents/${docId}`, { method: "DELETE" }),
  searchKnowledge: (q: string) =>
    request<{ query: string; retrieval_ms: number; results: unknown[] }>(
      `/api/knowledge/search?q=${encodeURIComponent(q)}`
    ),

  listSessions: (query = "") =>
    request<SessionRecord[]>(`/api/sessions?q=${encodeURIComponent(query)}`),
  createSession: (payload: Partial<SessionRecord>) =>
    request<SessionRecord>("/api/sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSessionDetail: (sessionId: string) =>
    request<{
      session: SessionRecord;
      transcripts: TranscriptSegment[];
      answers: AnswerRecord[];
    }>(`/api/sessions/${sessionId}`),
  updateSession: (sessionId: string, payload: Partial<SessionRecord>) =>
    request<SessionRecord>(`/api/sessions/${sessionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSession: (sessionId: string) =>
    request<{ deleted: boolean }>(`/api/sessions/${sessionId}`, { method: "DELETE" }),

  startAudio: (sessionId: string, sysIdx: number | null, micIdx: number | null) => {
    const params = new URLSearchParams();
    if (sysIdx !== null) params.set("system_device_index", String(sysIdx));
    if (micIdx !== null) params.set("mic_device_index", String(micIdx));
    return request<{ audio_active: boolean }>(
      `/api/sessions/${sessionId}/start-audio?${params.toString()}`,
      { method: "POST" }
    );
  },
  stopAudio: (sessionId: string) =>
    request<{ audio_active: boolean }>(`/api/sessions/${sessionId}/stop-audio`, {
      method: "POST",
    }),
  pauseSession: (sessionId: string) =>
    request<{ paused: boolean }>(`/api/sessions/${sessionId}/pause`, { method: "POST" }),
  resumeSession: (sessionId: string) =>
    request<{ paused: boolean }>(`/api/sessions/${sessionId}/resume`, { method: "POST" }),
  manualAsk: (sessionId: string, question: string) =>
    request<{ status: string }>(`/api/sessions/${sessionId}/ask`, {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, question, force: true }),
    }),
  cancelAi: (sessionId: string) =>
    request<{ cancelled: boolean }>(`/api/sessions/${sessionId}/cancel-ai`, {
      method: "POST",
    }),
};
