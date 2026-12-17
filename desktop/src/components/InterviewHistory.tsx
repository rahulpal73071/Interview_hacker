import React, { useState } from "react";
import { Clock, Copy, Search, Trash2, MessageSquare } from "lucide-react";
import { api } from "../services/api";
import { useAppStore } from "../store/useAppStore";
import type { AnswerRecord, SessionRecord, TranscriptSegment } from "../types";

interface Props {
  onOpenSession: (sessionId: string) => void;
}

export const InterviewHistory: React.FC<Props> = ({ onOpenSession }) => {
  const { sessions, refreshBootstrap } = useAppStore();
  const [query, setQuery] = useState("");
  const [filtered, setFiltered] = useState<SessionRecord[] | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<{
    session: SessionRecord;
    transcripts: TranscriptSegment[];
    answers: AnswerRecord[];
  } | null>(null);

  const list = filtered ?? sessions;

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await api.listSessions(query.trim());
    setFiltered(res);
  };

  const handleInspect = async (id: string) => {
    const detail = await api.getSessionDetail(id);
    setSelectedDetail(detail);
  };

  const handleDelete = async (id: string) => {
    await api.deleteSession(id);
    if (selectedDetail?.session.id === id) setSelectedDetail(null);
    await refreshBootstrap();
    if (filtered) {
      setFiltered(filtered.filter((s) => s.id !== id));
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-4 lg:col-span-5">
        <div className="rounded-2xl border border-border bg-surface p-4">
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search sessions, questions, answers..."
              className="flex-1 rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100 outline-none focus:border-accent"
            />
            <button
              type="submit"
              className="rounded-lg border border-border bg-elevated px-3 py-2 text-slate-200 hover:border-accent"
            >
              <Search className="h-4 w-4" />
            </button>
          </form>
        </div>

        <div className="rounded-2xl border border-border bg-surface divide-y divide-border/60">
          {list.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">
              No saved interview sessions match your query.
            </div>
          ) : (
            list.map((s) => (
              <div
                key={s.id}
                onClick={() => handleInspect(s.id)}
                className={`cursor-pointer p-4 transition hover:bg-elevated/60 ${
                  selectedDetail?.session.id === s.id ? "bg-elevated/80" : ""
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-white">{s.title}</div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      {s.company || "General"} · {s.role || s.mode} · {s.provider}
                    </div>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(s.id);
                    }}
                    className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                    title="Delete session"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="mt-2 flex items-center gap-2 text-[11px] text-slate-500">
                  <Clock className="h-3 w-3" />
                  {new Date(s.updated_at).toLocaleString()}
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="lg:col-span-7">
        {!selectedDetail ? (
          <div className="flex h-full min-h-[320px] items-center justify-center rounded-2xl border border-dashed border-border bg-surface/50 text-xs text-slate-500">
            Select a session on the left to review transcripts and suggested answers.
          </div>
        ) : (
          <div className="space-y-4 rounded-2xl border border-border bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
              <div>
                <h3 className="text-base font-semibold text-white">
                  {selectedDetail.session.title}
                </h3>
                <p className="text-xs text-slate-400">
                  {selectedDetail.transcripts.length} transcript turns ·{" "}
                  {selectedDetail.answers.length} AI answers
                </p>
              </div>
              <button
                onClick={() => onOpenSession(selectedDetail.session.id)}
                className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
              >
                Resume Session
              </button>
            </div>

            <div className="max-h-[460px] space-y-4 overflow-y-auto pr-1">
              {selectedDetail.answers.map((ans) => (
                <div key={ans.id} className="rounded-xl border border-border/80 bg-elevated/60 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-indigo-300">
                      <MessageSquare className="h-3.5 w-3.5" />
                      {ans.question_text}
                    </div>
                    <button
                      onClick={() => navigator.clipboard.writeText(ans.answer_text)}
                      className="rounded p-1 text-slate-400 hover:bg-surface hover:text-white"
                      title="Copy answer"
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                    {ans.answer_text}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2 text-[11px] font-mono text-slate-400">
                    <span>{ans.provider}/{ans.model}</span>
                    <span>·</span>
                    <span>TTFT {Math.round(ans.latency.ttft_ms)}ms</span>
                    <span>·</span>
                    <span>Total {Math.round(ans.latency.total_ms)}ms</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
