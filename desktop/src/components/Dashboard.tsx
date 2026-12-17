import React, { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  BookOpen,
  Check,
  Copy,
  History,
  Layers,
  Mic,
  MicOff,
  Pause,
  Play,
  Plus,
  Send,
  Settings,
  Sparkles,
  Square,
  Volume2,
} from "lucide-react";
import { api } from "../services/api";
import { useAppStore } from "../store/useAppStore";
import type { AIProvider, InterviewMode, ResponseLength } from "../types";
import { DiagnosticsBar } from "./DiagnosticsBar";
import { InterviewHistory } from "./InterviewHistory";
import { KnowledgeBase } from "./KnowledgeBase";
import { SessionSettings } from "./SessionSettings";

type TabKey = "copilot" | "kb" | "settings" | "history";

export const Dashboard: React.FC = () => {
  const devices = useAppStore((s) => s.devices);
  const settings = useAppStore((s) => s.settings);
  const activeSession = useAppStore((s) => s.activeSession);
  const transcripts = useAppStore((s) => s.transcripts);
  const partials = useAppStore((s) => s.partials);
  const answers = useAppStore((s) => s.answers);
  const streamingDraft = useAppStore((s) => s.streamingDraft);
  const liveStatus = useAppStore((s) => s.liveStatus);
  const lastError = useAppStore((s) => s.lastError);
  const refreshBootstrap = useAppStore((s) => s.refreshBootstrap);
  const loadSession = useAppStore((s) => s.loadSession);
  const setError = useAppStore((s) => s.setError);

  const [tab, setTab] = useState<TabKey>("copilot");
  const [title, setTitle] = useState("Live Technical Interview");
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [mode, setMode] = useState<InterviewMode>("technical");
  const [length, setLength] = useState<ResponseLength>("balanced");
  const [provider, setProvider] = useState<AIProvider>("gemini");
  const [sysDevice, setSysDevice] = useState<number | "">("");
  const [micDevice, setMicDevice] = useState<number | "">("");
  const [manualQ, setManualQ] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const loopbacks = useMemo(() => devices.filter((d) => d.kind === "loopback"), [devices]);
  const mics = useMemo(() => devices.filter((d) => d.kind === "microphone"), [devices]);

  useEffect(() => {
    if (settings) {
      setProvider(settings.default_provider);
    }
  }, [settings]);

  useEffect(() => {
    if (sysDevice === "" && loopbacks.length > 0) {
      const def = loopbacks.find((d) => d.is_default) ?? loopbacks[0];
      setSysDevice(def.index);
    }
    if (micDevice === "" && mics.length > 0) {
      const def = mics.find((d) => d.is_default) ?? mics[0];
      setMicDevice(def.index);
    }
  }, [devices, sysDevice, micDevice, loopbacks, mics]);

  const handleStartSession = async (withAudio: boolean) => {
    setStarting(true);
    setError(null);
    try {
      const sysIdx = sysDevice === "" ? null : Number(sysDevice);
      const micIdx = micDevice === "" ? null : Number(micDevice);
      const sess = await api.createSession({
        title: title.trim() || "Live Interview Session",
        company: company.trim(),
        role: role.trim(),
        mode,
        response_length: length,
        provider,
        system_device_index: sysIdx,
        mic_device_index: micIdx,
        auto_answer: settings?.auto_answer ?? true,
      });
      await loadSession(sess.id);
      if (withAudio) {
        await api.startAudio(sess.id, sysIdx, micIdx);
      }
      await refreshBootstrap();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start session");
    } finally {
      setStarting(false);
    }
  };

  const handleToggleAudio = async () => {
    if (!activeSession) return;
    if (liveStatus.audio_active) {
      await api.stopAudio(activeSession.id);
    } else {
      const sysIdx = sysDevice === "" ? activeSession.system_device_index : Number(sysDevice);
      const micIdx = micDevice === "" ? activeSession.mic_device_index : Number(micDevice);
      await api.startAudio(activeSession.id, sysIdx, micIdx);
    }
  };

  const handleTogglePause = async () => {
    if (!activeSession) return;
    if (liveStatus.paused) await api.resumeSession(activeSession.id);
    else await api.pauseSession(activeSession.id);
  };

  const handleLiveSessionPatch = async (patch: Partial<typeof activeSession>) => {
    if (!activeSession || !patch) return;
    const updated = await api.updateSession(activeSession.id, patch);
    await loadSession(updated.id);
    if (
      liveStatus.audio_active &&
      ("system_device_index" in patch || "mic_device_index" in patch)
    ) {
      await api.startAudio(
        updated.id,
        updated.system_device_index,
        updated.mic_device_index
      );
    }
  };

  const handleManualAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSession || !manualQ.trim()) return;
    const q = manualQ.trim();
    setManualQ("");
    await api.manualAsk(activeSession.id, q);
  };

  const handleCopy = async (id: string, text: string) => {
    if (window.interviewPilot) await window.interviewPilot.copyToClipboard(text);
    else await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1300);
  };

  const navItems: { key: TabKey; label: string; icon: React.ReactNode }[] = [
    { key: "copilot", label: "Live Copilot", icon: <Sparkles className="h-4 w-4" /> },
    { key: "kb", label: "Knowledge Base", icon: <BookOpen className="h-4 w-4" /> },
    { key: "settings", label: "Session Settings", icon: <Settings className="h-4 w-4" /> },
    { key: "history", label: "History", icon: <History className="h-4 w-4" /> },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-canvas text-slate-100">
      {/* Left Navigation Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col justify-between border-r border-border/80 bg-surface/70 p-4">
        <div>
          <div className="flex items-center gap-2.5 px-2 py-1.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20">
              <Sparkles className="h-4 w-4 text-white" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">
                InterviewPilot
              </div>
              <div className="text-[11px] text-slate-400">Low-Latency AI Copilot</div>
            </div>
          </div>

          <nav className="mt-6 space-y-1">
            {navItems.map((item) => (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition ${
                  tab === item.key
                    ? "bg-accent/15 text-indigo-300 ring-1 ring-indigo-500/30"
                    : "text-slate-400 hover:bg-elevated hover:text-slate-200"
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="space-y-2.5">
          <button
            onClick={() => window.interviewPilot?.toggleOverlay(activeSession?.id ?? null)}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-3 py-2.5 text-xs font-medium text-indigo-200 transition hover:bg-indigo-500/20"
          >
            <Layers className="h-4 w-4" />
            Floating Overlay
          </button>
          <div className="rounded-xl border border-border/70 bg-elevated/50 px-3 py-2 text-[11px] text-slate-400 space-y-0.5">
            <div><span className="font-mono text-slate-300">Alt+Shift+Space</span> Overlay</div>
            <div><span className="font-mono text-slate-300">Alt+Shift+P</span> Pause/Resume</div>
            <div><span className="font-mono text-slate-300">Alt+Shift+C</span> Copy Answer</div>
          </div>
        </div>
      </aside>

      {/* Main Content Workspace */}
      <main className="flex flex-1 flex-col overflow-hidden">
        <div className="border-b border-border/70 px-6 py-3">
          <DiagnosticsBar />
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {lastError && (
            <div className="mb-4 flex items-center justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{lastError}</span>
              </div>
              <button onClick={() => setError(null)} className="text-rose-300 hover:text-white">
                Dismiss
              </button>
            </div>
          )}

          {tab === "kb" && <KnowledgeBase />}
          {tab === "settings" && <SessionSettings />}
          {tab === "history" && (
            <InterviewHistory
              onOpenSession={async (sid) => {
                await loadSession(sid);
                setTab("copilot");
              }}
            />
          )}

          {tab === "copilot" && (
            <div className="space-y-5">
              {/* Session Launcher Card */}
              <div className="rounded-2xl border border-border bg-surface p-5">
                <div className="grid gap-3 md:grid-cols-6">
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Session title"
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-white outline-none focus:border-accent md:col-span-2"
                  />
                  <input
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="Company (optional)"
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-white outline-none focus:border-accent"
                  />
                  <input
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    placeholder="Target role (optional)"
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-white outline-none focus:border-accent"
                  />
                  <select
                    value={mode}
                    onChange={(e) => setMode(e.target.value as InterviewMode)}
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-white"
                  >
                    <option value="technical">Technical Mode</option>
                    <option value="hr">HR / Behavioral</option>
                    <option value="coding">Coding Mode</option>
                    <option value="system_design">System Design</option>
                    <option value="general">General</option>
                  </select>
                  <select
                    value={length}
                    onChange={(e) => setLength(e.target.value as ResponseLength)}
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-white"
                  >
                    <option value="concise">Concise</option>
                    <option value="balanced">Balanced</option>
                    <option value="detailed">Detailed</option>
                  </select>
                </div>

                <div className="mt-3 grid gap-3 md:grid-cols-4">
                  <div className="flex items-center gap-2 rounded-lg border border-border bg-elevated px-2.5 py-1.5 text-xs">
                    <Volume2 className="h-4 w-4 shrink-0 text-sky-400" />
                    <select
                      value={sysDevice}
                      onChange={(e) =>
                        setSysDevice(e.target.value === "" ? "" : Number(e.target.value))
                      }
                      className="w-full bg-transparent text-slate-100 outline-none"
                    >
                      <option value="" className="bg-surface">
                        No system loopback
                      </option>
                      {loopbacks.map((d) => (
                        <option key={d.index} value={d.index} className="bg-surface">
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-2 rounded-lg border border-border bg-elevated px-2.5 py-1.5 text-xs">
                    <Mic className="h-4 w-4 shrink-0 text-emerald-400" />
                    <select
                      value={micDevice}
                      onChange={(e) =>
                        setMicDevice(e.target.value === "" ? "" : Number(e.target.value))
                      }
                      className="w-full bg-transparent text-slate-100 outline-none"
                    >
                      <option value="" className="bg-surface">
                        No microphone
                      </option>
                      {mics.map((d) => (
                        <option key={d.index} value={d.index} className="bg-surface">
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <select
                    value={provider}
                    onChange={(e) => setProvider(e.target.value as AIProvider)}
                    className="rounded-lg border border-border bg-elevated px-3 py-2 text-xs text-white"
                  >
                    <option value="gemini">Gemini ({settings?.gemini_model ?? "gemini-2.5-flash"})</option>
                    <option value="openai">OpenAI ({settings?.openai_model ?? "gpt-4o-mini"})</option>
                    <option value="openai_compatible">
                      Compatible ({settings?.openai_compat_model ?? "local"})
                    </option>
                  </select>

                  <div className="flex gap-2">
                    <button
                      onClick={() => handleStartSession(true)}
                      disabled={starting}
                      className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-accent px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                    >
                      <Plus className="h-4 w-4" />
                      {starting ? "Starting..." : "Start Live Session"}
                    </button>
                  </div>
                </div>
              </div>

              {/* Active Session Dual-Pane Workspace */}
              {activeSession ? (
                <div className="grid gap-5 lg:grid-cols-12">
                  {/* Left: Transcript & Controls */}
                  <div className="flex h-[470px] flex-col rounded-2xl border border-border bg-surface p-4 lg:col-span-5">
                    <div className="mb-3 flex items-center justify-between">
                      <div>
                        <h3 className="text-sm font-semibold text-white">{activeSession.title}</h3>
                        <span className="text-[11px] text-slate-400">
                          {activeSession.provider} · {activeSession.mode.replace("_", " ")}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <select
                          value={activeSession.mode}
                          onChange={(e) =>
                            void handleLiveSessionPatch({ mode: e.target.value as InterviewMode })
                          }
                          className="rounded-lg border border-border bg-elevated px-2 py-1 text-[11px] text-slate-200"
                          title="Switch interview mode mid-session"
                        >
                          <option value="technical">Technical</option>
                          <option value="hr">HR</option>
                          <option value="coding">Coding</option>
                          <option value="system_design">Sys Design</option>
                          <option value="general">General</option>
                        </select>
                        <select
                          value={activeSession.response_length}
                          onChange={(e) =>
                            void handleLiveSessionPatch({
                              response_length: e.target.value as ResponseLength,
                            })
                          }
                          className="rounded-lg border border-border bg-elevated px-2 py-1 text-[11px] text-slate-200"
                          title="Switch response length"
                        >
                          <option value="concise">Concise</option>
                          <option value="balanced">Balanced</option>
                          <option value="detailed">Detailed</option>
                        </select>
                        <button
                          onClick={handleToggleAudio}
                          className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium ${
                            liveStatus.audio_active
                              ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30"
                              : "bg-elevated text-slate-300 hover:text-white"
                          }`}
                        >
                          {liveStatus.audio_active ? (
                            <>
                              <Mic className="h-3.5 w-3.5" /> Listening
                            </>
                          ) : (
                            <>
                              <MicOff className="h-3.5 w-3.5" /> Capture Off
                            </>
                          )}
                        </button>
                        <button
                          onClick={handleTogglePause}
                          className="rounded-lg bg-elevated p-1.5 text-slate-300 hover:text-white"
                          title="Pause/Resume"
                        >
                          {liveStatus.paused ? (
                            <Play className="h-3.5 w-3.5 text-emerald-400" />
                          ) : (
                            <Pause className="h-3.5 w-3.5 text-amber-300" />
                          )}
                        </button>
                      </div>
                    </div>

                    <div className="flex-1 space-y-2.5 overflow-y-auto pr-1 text-xs">
                      {transcripts.map((t) => (
                        <div
                          key={t.id}
                          className="rounded-xl border border-border/60 bg-elevated/50 p-2.5"
                        >
                          <div className="mb-0.5 flex items-center justify-between text-[10px] text-slate-400">
                            <span
                              className={
                                t.speaker === "interviewer"
                                  ? "font-semibold text-sky-400"
                                  : t.speaker === "manual"
                                    ? "font-semibold text-indigo-300"
                                    : "font-semibold text-emerald-400"
                              }
                            >
                              {t.speaker.toUpperCase()}
                            </span>
                            {t.stt_latency_ms > 0 && (
                              <span className="font-mono">{Math.round(t.stt_latency_ms)}ms</span>
                            )}
                          </div>
                          <div className="text-slate-200">{t.text}</div>
                        </div>
                      ))}
                      {Object.entries(partials).map(([spk, txt]) => (
                        <div
                          key={`p-${spk}`}
                          className="rounded-xl border border-dashed border-sky-500/40 bg-sky-500/5 p-2.5 italic text-slate-300"
                        >
                          {spk}: {txt}...
                        </div>
                      ))}
                      {transcripts.length === 0 && Object.keys(partials).length === 0 && (
                        <div className="pt-12 text-center text-slate-500">
                          Speak into your meeting/mic or type a question below.
                        </div>
                      )}
                    </div>

                    <form onSubmit={handleManualAsk} className="mt-3 flex gap-2">
                      <input
                        value={manualQ}
                        onChange={(e) => setManualQ(e.target.value)}
                        placeholder="Manual question input (or audio fallback)..."
                        className="flex-1 rounded-lg border border-border bg-elevated px-3 py-2 text-xs text-white outline-none focus:border-accent"
                      />
                      <button
                        type="submit"
                        className="inline-flex items-center gap-1 rounded-lg bg-accent px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
                      >
                        <Send className="h-3.5 w-3.5" />
                        Ask
                      </button>
                    </form>
                  </div>

                  {/* Right: Streaming & Recent AI Suggestions */}
                  <div className="flex h-[470px] flex-col rounded-2xl border border-border bg-surface p-4 lg:col-span-7">
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-white">
                        Suggested Answers
                      </h3>
                      {streamingDraft && (
                        <button
                          onClick={() => api.cancelAi(activeSession.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/30"
                        >
                          <Square className="h-3 w-3" /> Cancel Stream
                        </button>
                      )}
                    </div>

                    <div className="flex-1 space-y-3 overflow-y-auto pr-1">
                      {streamingDraft && (
                        <motion.div
                          initial={{ opacity: 0, y: 6 }}
                          animate={{ opacity: 1, y: 0 }}
                          className="rounded-xl border border-indigo-500/50 bg-indigo-500/5 p-4"
                        >
                          <div className="mb-2 flex items-center justify-between text-xs">
                            <span className="font-medium text-indigo-300">
                              {streamingDraft.question_text}
                            </span>
                            <span className="rounded bg-indigo-500/20 px-2 py-0.5 text-[10px] uppercase text-indigo-200">
                              Streaming
                            </span>
                          </div>
                          <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                            {streamingDraft.text}
                            <span className="ml-1 inline-block h-4 w-1.5 animate-pulse bg-indigo-400 align-middle" />
                          </p>
                        </motion.div>
                      )}

                      {[...answers].reverse().map((ans) => (
                        <motion.div
                          key={ans.id}
                          initial={{ opacity: 0, y: 4 }}
                          animate={{ opacity: 1, y: 0 }}
                          className="rounded-xl border border-border/80 bg-elevated/60 p-4"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-xs font-medium text-indigo-300">
                              {ans.question_text}
                            </div>
                            <button
                              onClick={() => handleCopy(ans.id, ans.answer_text)}
                              className="inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                            >
                              {copiedId === ans.id ? (
                                <Check className="h-3 w-3 text-emerald-400" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                              {copiedId === ans.id ? "Copied" : "Copy"}
                            </button>
                          </div>

                          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                            {ans.answer_text}
                          </p>

                          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-2 text-[11px] text-slate-400">
                            <div className="flex flex-wrap gap-1.5">
                              {ans.kb_sources.slice(0, 3).map((src, i) => (
                                <span
                                  key={i}
                                  className={`rounded px-1.5 py-0.5 text-[10px] ${
                                    src.source_tier === "resume_explicit"
                                      ? "bg-emerald-500/15 text-emerald-300"
                                      : "bg-sky-500/15 text-sky-300"
                                  }`}
                                >
                                  {src.filename}
                                </span>
                              ))}
                              {ans.needs_confirmation && (
                                <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                                  Needs Confirmation
                                </span>
                              )}
                            </div>
                            <span className="font-mono text-[10px]">
                              TTFT {Math.round(ans.latency.ttft_ms)}ms · Total{" "}
                              {Math.round(ans.latency.total_ms)}ms
                            </span>
                          </div>
                        </motion.div>
                      ))}

                      {!streamingDraft && answers.length === 0 && (
                        <div className="pt-20 text-center text-xs text-slate-500">
                          Answers stream token-by-token here using your uploaded resume & projects.
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="rounded-2xl border border-dashed border-border bg-surface/40 p-10 text-center text-xs text-slate-400">
                  Configure your audio sources above and click <strong className="text-white">Start Live Session</strong> to begin.
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
