import React from "react";
import { Activity, Cpu, Mic, Volume2, Zap } from "lucide-react";
import { useAppStore } from "../store/useAppStore";

export const DiagnosticsBar: React.FC = () => {
  const { liveStatus, audioLevels, lastDiagnostics, backendHealthy } = useAppStore();
  const sysLevel = Math.min(100, Math.round((audioLevels.interviewer ?? 0) * 600));
  const micLevel = Math.min(100, Math.round((audioLevels.candidate ?? 0) * 600));

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/80 bg-surface/90 px-4 py-2 text-xs text-slate-300">
      <div className="flex items-center gap-4">
        <span className="flex items-center gap-1.5">
          <span
            className={`h-2 w-2 rounded-full ${
              backendHealthy ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-rose-500"
            }`}
          />
          <span className="font-medium text-slate-200">
            {backendHealthy ? "Backend Ready" : "Offline"}
          </span>
        </span>

        <span className="flex items-center gap-1.5 text-slate-400">
          <Activity className="h-3.5 w-3.5 text-indigo-400" />
          STT:
          <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[11px] text-slate-200">
            {liveStatus.stt_state}
          </span>
        </span>

        <span className="flex items-center gap-1.5 text-slate-400">
          <Zap className="h-3.5 w-3.5 text-amber-400" />
          AI:
          <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[11px] text-slate-200">
            {liveStatus.ai_state}
          </span>
        </span>

        <div className="hidden items-center gap-3 md:flex">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Volume2 className="h-3.5 w-3.5 text-sky-400" />
            <span className="h-1.5 w-14 overflow-hidden rounded-full bg-elevated">
              <span
                className="block h-full bg-sky-400 transition-all duration-100"
                style={{ width: `${sysLevel}%` }}
              />
            </span>
          </span>
          <span className="flex items-center gap-1.5 text-slate-400">
            <Mic className="h-3.5 w-3.5 text-emerald-400" />
            <span className="h-1.5 w-14 overflow-hidden rounded-full bg-elevated">
              <span
                className="block h-full bg-emerald-400 transition-all duration-100"
                style={{ width: `${micLevel}%` }}
              />
            </span>
          </span>
        </div>
      </div>

      <div className="flex items-center gap-2 font-mono text-[11px] text-slate-400">
        <Cpu className="h-3.5 w-3.5 text-slate-500" />
        <span>STT {lastDiagnostics?.stt_ms ? `${Math.round(lastDiagnostics.stt_ms)}ms` : "—"}</span>
        <span>·</span>
        <span>KB {lastDiagnostics?.retrieval_ms ? `${lastDiagnostics.retrieval_ms.toFixed(1)}ms` : "—"}</span>
        <span>·</span>
        <span className="text-indigo-300">
          TTFT {lastDiagnostics?.ttft_ms ? `${Math.round(lastDiagnostics.ttft_ms)}ms` : "—"}
        </span>
        <span>·</span>
        <span>Total {lastDiagnostics?.total_ms ? `${Math.round(lastDiagnostics.total_ms)}ms` : "—"}</span>
      </div>
    </div>
  );
};
