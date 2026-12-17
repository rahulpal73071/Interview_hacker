import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Check,
  Copy,
  Eye,
  EyeOff,
  Minus,
  Pause,
  Play,
  Send,
  Square,
  X,
  AlertTriangle,
} from "lucide-react";
import { api } from "../services/api";
import { useAppStore } from "../store/useAppStore";

export const FloatingOverlay: React.FC = () => {
  const {
    activeSession,
    transcripts,
    partials,
    answers,
    streamingDraft,
    liveStatus,
    lastDiagnostics,
    lastError,
  } = useAppStore();

  const [manualQ, setManualQ] = useState("");
  const [copied, setCopied] = useState(false);
  const [opacity, setOpacity] = useState(0.96);
  const [shield, setShield] = useState(false);

  const latestAnswer = answers[answers.length - 1] ?? null;
  const displayQuestion =
    streamingDraft?.question_text ?? latestAnswer?.question_text ?? "";
  const displayAnswer =
    streamingDraft?.text ?? latestAnswer?.answer_text ?? "";
  const isStreaming = Boolean(streamingDraft);

  const handleCopy = async () => {
    if (!displayAnswer) return;
    if (window.interviewPilot) {
      await window.interviewPilot.copyToClipboard(displayAnswer);
    } else {
      await navigator.clipboard.writeText(displayAnswer);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  };

  const handleTogglePause = async () => {
    if (!activeSession) return;
    if (liveStatus.paused) {
      await api.resumeSession(activeSession.id);
    } else {
      await api.pauseSession(activeSession.id);
    }
  };

  const handleCancelAi = async () => {
    if (!activeSession) return;
    await api.cancelAi(activeSession.id);
  };

  const handleSendManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSession || !manualQ.trim()) return;
    const q = manualQ.trim();
    setManualQ("");
    await api.manualAsk(activeSession.id, q);
  };

  useEffect(() => {
    if (!window.interviewPilot) return;
    return window.interviewPilot.onShortcut((action) => {
      if (action === "toggle-pause") void handleTogglePause();
      else if (action === "copy-answer") void handleCopy();
      else if (action === "cancel-ai") void handleCancelAi();
    });
  }, [activeSession?.id, liveStatus.paused, displayAnswer]);

  const handleOpacityChange = (val: number) => {
    setOpacity(val);
    window.interviewPilot?.setOverlayOpacity(val);
  };

  const handleToggleShield = () => {
    const next = !shield;
    setShield(next);
    window.interviewPilot?.setContentProtection(next);
  };

  return (
    <div className="flex h-screen flex-col overflow-hidden border border-border/90 bg-[#0D0F16] text-slate-100 shadow-2xl">
      {/* Compact Draggable Title Bar */}
      <div className="drag-region flex items-center justify-between border-b border-border/80 bg-surface/95 px-3 py-2">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              liveStatus.audio_active && !liveStatus.paused
                ? "animate-pulse bg-emerald-400"
                : liveStatus.paused
                  ? "bg-amber-400"
                  : "bg-slate-500"
            }`}
          />
          <span className="text-xs font-semibold tracking-tight text-white">
            InterviewPilot
          </span>
          {activeSession && (
            <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] uppercase text-indigo-300">
              {activeSession.mode.replace("_", " ")}
            </span>
          )}
        </div>

        <div className="no-drag flex items-center gap-1.5">
          <input
            type="range"
            min={0.5}
            max={1}
            step={0.05}
            value={opacity}
            onChange={(e) => handleOpacityChange(Number(e.target.value))}
            title="Overlay opacity"
            className="w-12 accent-indigo-500"
          />
          <button
            onClick={handleToggleShield}
            title={shield ? "Screen-share hide ON" : "Screen-share hide OFF"}
            className={`rounded p-1 transition ${
              shield
                ? "bg-indigo-500/20 text-indigo-300"
                : "text-slate-400 hover:bg-elevated hover:text-white"
            }`}
          >
            {shield ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          </button>
          <button
            onClick={handleTogglePause}
            disabled={!activeSession}
            title="Pause / Resume (Alt+Shift+P)"
            className="rounded p-1 text-slate-300 hover:bg-elevated disabled:opacity-40"
          >
            {liveStatus.paused ? (
              <Play className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <Pause className="h-3.5 w-3.5 text-amber-300" />
            )}
          </button>
          <button
            onClick={() => window.interviewPilot?.overlayWindowAction("minimize")}
            title="Hide overlay (Alt+Shift+Space)"
            className="rounded p-1 text-slate-400 hover:bg-elevated hover:text-white"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => window.interviewPilot?.overlayWindowAction("close")}
            title="Close overlay"
            className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-400"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {!activeSession ? (
        <div className="flex flex-1 items-center justify-center p-6 text-center text-xs text-slate-400">
          Start or select a session in the main InterviewPilot dashboard to activate live assistance.
        </div>
      ) : (
        <div className="flex flex-1 flex-col gap-2.5 overflow-hidden p-3">
          {lastError && (
            <div className="flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{lastError}</span>
            </div>
          )}

          {/* Compact Live Transcript Strip */}
          <div className="max-h-24 shrink-0 overflow-y-auto rounded-xl border border-border/70 bg-surface/80 p-2.5 text-xs">
            <div className="mb-1 flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-500">
              <span>Live Transcript ({liveStatus.stt_state})</span>
              <span>Alt+Shift+Space toggle</span>
            </div>
            {transcripts.slice(-2).map((t) => (
              <div key={t.id} className="mb-1 text-slate-300">
                <span className="mr-1.5 font-semibold text-sky-400">
                  {t.speaker === "interviewer" ? "Q:" : t.speaker === "manual" ? "Ask:" : "You:"}
                </span>
                {t.text}
              </div>
            ))}
            {partials.interviewer && (
              <div className="italic text-slate-400">Q (live): {partials.interviewer}...</div>
            )}
            {transcripts.length === 0 && !partials.interviewer && (
              <div className="text-slate-500">Listening for interviewer question...</div>
            )}
          </div>

          {/* Streaming Answer Card */}
          <motion.div
            layout
            className="flex flex-1 flex-col overflow-hidden rounded-xl border border-border bg-surface p-3"
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="truncate text-xs font-medium text-indigo-300">
                {displayQuestion || "Ready for question"}
              </div>
              <div className="flex shrink-0 items-center gap-1">
                {isStreaming && (
                  <button
                    onClick={handleCancelAi}
                    title="Stop generating (Alt+Shift+X)"
                    className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-0.5 text-[10px] font-medium text-rose-300 hover:bg-rose-500/30"
                  >
                    <Square className="h-2.5 w-2.5" /> Stop
                  </button>
                )}
                <button
                  onClick={handleCopy}
                  disabled={!displayAnswer}
                  title="Copy answer (Alt+Shift+C)"
                  className="inline-flex items-center gap-1 rounded bg-elevated px-2 py-0.5 text-[11px] text-slate-200 hover:bg-indigo-500/20 disabled:opacity-40"
                >
                  {copied ? (
                    <Check className="h-3 w-3 text-emerald-400" />
                  ) : (
                    <Copy className="h-3 w-3" />
                  )}
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto pr-1 text-[13px] leading-relaxed text-slate-100 whitespace-pre-wrap">
              {displayAnswer || (
                <span className="text-xs text-slate-500">
                  Suggested natural response will stream here as soon as a question finishes.
                </span>
              )}
              {isStreaming && (
                <span className="ml-1 inline-block h-3.5 w-1.5 animate-pulse bg-indigo-400 align-middle" />
              )}
            </div>

            {(lastDiagnostics || isStreaming) && (
              <div className="mt-2 flex items-center justify-between border-t border-border/60 pt-1.5 font-mono text-[10px] text-slate-400">
                <span>
                  {isStreaming ? "Streaming..." : `${latestAnswer?.provider ?? ""}/${latestAnswer?.model ?? ""}`}
                </span>
                {lastDiagnostics && (
                  <span>
                    TTFT {Math.round(lastDiagnostics.ttft_ms)}ms · Total{" "}
                    {Math.round(lastDiagnostics.total_ms)}ms
                  </span>
                )}
              </div>
            )}
          </motion.div>

          {/* Manual Fallback Input */}
          <form onSubmit={handleSendManual} className="flex gap-1.5">
            <input
              value={manualQ}
              onChange={(e) => setManualQ(e.target.value)}
              placeholder="Manual question fallback..."
              className="flex-1 rounded-lg border border-border bg-elevated px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <button
              type="submit"
              className="rounded-lg bg-accent px-2.5 py-1.5 text-white hover:bg-indigo-500"
              title="Ask AI"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
