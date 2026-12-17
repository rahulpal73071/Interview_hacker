import React, { useEffect, useState } from "react";
import { KeyRound, Mic, Save, Shield, Sliders, Volume2 } from "lucide-react";
import { api } from "../services/api";
import { useAppStore } from "../store/useAppStore";
import type { AIProvider, STTEngine } from "../types";

export const SessionSettings: React.FC = () => {
  const { settings, devices, refreshBootstrap } = useAppStore();

  const [defaultProvider, setDefaultProvider] = useState<AIProvider>("gemini");
  const [geminiModel, setGeminiModel] = useState("gemini-2.5-flash");
  const [openaiModel, setOpenaiModel] = useState("gpt-4o-mini");
  const [compatUrl, setCompatUrl] = useState("http://127.0.0.1:11434/v1");
  const [compatModel, setCompatModel] = useState("llama3.2");

  const [geminiKey, setGeminiKey] = useState("");
  const [openaiKey, setOpenaiKey] = useState("");
  const [compatKey, setCompatKey] = useState("");

  const [sttEngine, setSttEngine] = useState<STTEngine>("faster_whisper");
  const [whisperModel, setWhisperModel] = useState("tiny.en");
  const [vadSilenceMs, setVadSilenceMs] = useState(550);
  const [minSpeechMs, setMinSpeechMs] = useState(350);
  const [autoAnswer, setAutoAnswer] = useState(true);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) return;
    setDefaultProvider(settings.default_provider);
    setGeminiModel(settings.gemini_model);
    setOpenaiModel(settings.openai_model);
    setCompatUrl(settings.openai_compat_base_url);
    setCompatModel(settings.openai_compat_model);
    setSttEngine(settings.stt_engine);
    setWhisperModel(settings.whisper_model);
    setVadSilenceMs(settings.vad_silence_ms);
    setMinSpeechMs(settings.min_speech_ms);
    setAutoAnswer(settings.auto_answer);
  }, [settings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    const payload: Record<string, unknown> = {
      default_provider: defaultProvider,
      gemini_model: geminiModel,
      openai_model: openaiModel,
      openai_compat_base_url: compatUrl,
      openai_compat_model: compatModel,
      stt_engine: sttEngine,
      whisper_model: whisperModel,
      vad_silence_ms: Number(vadSilenceMs),
      min_speech_ms: Number(minSpeechMs),
      auto_answer: autoAnswer,
    };
    if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
    if (openaiKey.trim()) payload.openai_api_key = openaiKey.trim();
    if (compatKey.trim()) payload.openai_compat_api_key = compatKey.trim();

    await api.updateSettings(payload);
    setGeminiKey("");
    setOpenaiKey("");
    setCompatKey("");
    await refreshBootstrap();
    setSavedMsg("Settings saved securely with Windows DPAPI encryption.");
  };

  const loopbacks = devices.filter((d) => d.kind === "loopback");
  const mics = devices.filter((d) => d.kind === "microphone");

  return (
    <form onSubmit={handleSave} className="space-y-6">
      {/* AI Provider Credentials */}
      <div className="rounded-2xl border border-border bg-surface p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">AI Providers & Models</h2>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
            <Shield className="h-3.5 w-3.5" />
            DPAPI Encrypted · Never exposed to renderer
          </span>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-xs text-slate-400">Default AI Provider</label>
            <select
              value={defaultProvider}
              onChange={(e) => setDefaultProvider(e.target.value as AIProvider)}
              className="mt-1 w-full rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100 outline-none focus:border-accent"
            >
              <option value="gemini">Google Gemini</option>
              <option value="openai">OpenAI</option>
              <option value="openai_compatible">OpenAI-Compatible (Ollama / Groq / OpenRouter)</option>
            </select>
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm text-slate-200">
              <input
                type="checkbox"
                checked={autoAnswer}
                onChange={(e) => setAutoAnswer(e.target.checked)}
                className="h-4 w-4 accent-indigo-500"
              />
              Auto-generate answer when complete question detected
            </label>
          </div>
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-3">
          {/* Gemini */}
          <div className="rounded-xl border border-border/70 bg-elevated/60 p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs font-medium text-slate-200">
              <span>Google Gemini</span>
              <span
                className={
                  settings?.providers.gemini.configured ? "text-emerald-400" : "text-slate-500"
                }
              >
                {settings?.providers.gemini.configured
                  ? `Set (${settings.providers.gemini.masked_key})`
                  : "Not set"}
              </span>
            </div>
            <input
              type="password"
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="Enter new Gemini API key..."
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <input
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
              placeholder="Model (e.g. gemini-2.5-flash)"
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
          </div>

          {/* OpenAI */}
          <div className="rounded-xl border border-border/70 bg-elevated/60 p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs font-medium text-slate-200">
              <span>OpenAI</span>
              <span
                className={
                  settings?.providers.openai.configured ? "text-emerald-400" : "text-slate-500"
                }
              >
                {settings?.providers.openai.configured
                  ? `Set (${settings.providers.openai.masked_key})`
                  : "Not set"}
              </span>
            </div>
            <input
              type="password"
              value={openaiKey}
              onChange={(e) => setOpenaiKey(e.target.value)}
              placeholder="Enter new OpenAI API key..."
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <input
              value={openaiModel}
              onChange={(e) => setOpenaiModel(e.target.value)}
              placeholder="Model (e.g. gpt-4o-mini)"
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
          </div>

          {/* OpenAI-Compatible */}
          <div className="rounded-xl border border-border/70 bg-elevated/60 p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs font-medium text-slate-200">
              <span>OpenAI-Compatible</span>
              <span className="text-sky-400">Local / Custom</span>
            </div>
            <input
              value={compatUrl}
              onChange={(e) => setCompatUrl(e.target.value)}
              placeholder="Base URL (http://127.0.0.1:11434/v1)"
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <input
              type="password"
              value={compatKey}
              onChange={(e) => setCompatKey(e.target.value)}
              placeholder="Optional API key..."
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
            <input
              value={compatModel}
              onChange={(e) => setCompatModel(e.target.value)}
              placeholder="Model (e.g. llama3.2)"
              className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-accent"
            />
          </div>
        </div>
      </div>

      {/* Speech-to-Text & VAD Tuning */}
      <div className="rounded-2xl border border-border bg-surface p-5">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-indigo-400" />
          <h2 className="text-base font-semibold text-white">Speech-to-Text & VAD Latency Tuning</h2>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-4">
          <div>
            <label className="block text-xs text-slate-400">STT Engine</label>
            <select
              value={sttEngine}
              onChange={(e) => setSttEngine(e.target.value as STTEngine)}
              className="mt-1 w-full rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100"
            >
              <option value="faster_whisper">Local faster-whisper (auto-fallback if VC++ missing)</option>
              <option value="gemini_stt">Gemini Audio STT (Fast Cloud)</option>
              <option value="openai_whisper">OpenAI Whisper API</option>
              <option value="groq_whisper">Groq Whisper API</option>
              <option value="windows_sapi">Windows Built-in Speech (Offline)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Local Whisper Size</label>
            <select
              value={whisperModel}
              onChange={(e) => setWhisperModel(e.target.value)}
              className="mt-1 w-full rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100"
            >
              <option value="tiny.en">tiny.en (Fastest on CPU)</option>
              <option value="base.en">base.en (Higher accuracy)</option>
              <option value="small.en">small.en (Heavier CPU)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">End-of-Speech Silence (ms)</label>
            <input
              type="number"
              min={200}
              max={3000}
              step={50}
              value={vadSilenceMs}
              onChange={(e) => setVadSilenceMs(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Minimum Speech Burst (ms)</label>
            <input
              type="number"
              min={150}
              max={2000}
              step={50}
              value={minSpeechMs}
              onChange={(e) => setMinSpeechMs(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-border bg-elevated px-3 py-2 text-sm text-slate-100"
            />
          </div>
        </div>

        {/* Detected Windows Audio Hardware */}
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-border/70 bg-elevated/50 p-3 text-xs">
            <div className="mb-1.5 flex items-center gap-1.5 font-medium text-sky-300">
              <Volume2 className="h-3.5 w-3.5" />
              Detected WASAPI System Loopback Devices ({loopbacks.length})
            </div>
            <ul className="space-y-1 text-slate-400">
              {loopbacks.map((d) => (
                <li key={d.index}>
                  #{d.index} {d.name} {d.is_default ? "(Default)" : ""}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl border border-border/70 bg-elevated/50 p-3 text-xs">
            <div className="mb-1.5 flex items-center gap-1.5 font-medium text-emerald-300">
              <Mic className="h-3.5 w-3.5" />
              Detected Microphone Inputs ({mics.length})
            </div>
            <ul className="space-y-1 text-slate-400">
              {mics.map((d) => (
                <li key={d.index}>
                  #{d.index} {d.name} {d.is_default ? "(Default)" : ""}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
        >
          <Save className="h-4 w-4" />
          Save Settings
        </button>
        {savedMsg && <span className="text-xs text-emerald-400">{savedMsg}</span>}
      </div>
    </form>
  );
};
