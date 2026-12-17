import { useEffect, useRef } from "react";
import { WS_BASE_URL } from "../services/api";
import { useAppStore } from "../store/useAppStore";

export function useSessionSocket(sessionId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const {
    setLiveStatus,
    setAudioLevel,
    setPartialTranscript,
    addFinalTranscript,
    startAnswerStream,
    appendAnswerChunk,
    finishAnswerStream,
    cancelAnswerStream,
    setDiagnostics,
    setError,
  } = useAppStore();

  useEffect(() => {
    if (!sessionId) return;
    let closed = false;
    let reconnectTimer: number | undefined;
    let pingTimer: number | undefined;

    const connect = () => {
      if (closed) return;
      const ws = new WebSocket(`${WS_BASE_URL}/ws/${sessionId}`);
      wsRef.current = ws;

      ws.onopen = () => {
        pingTimer = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping", ts: Date.now() }));
          }
        }, 15000);
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          const { type, data } = msg;
          if (type === "status_update") setLiveStatus(data);
          else if (type === "audio_level") setAudioLevel(data.speaker, data.rms);
          else if (type === "transcript_partial")
            setPartialTranscript(data.speaker, data.text);
          else if (type === "transcript_final") addFinalTranscript(data);
          else if (type === "ai_stream_start") startAnswerStream(data);
          else if (type === "ai_stream_chunk")
            appendAnswerChunk(data.answer_id, data.delta);
          else if (type === "ai_stream_done") finishAnswerStream(data);
          else if (type === "ai_stream_cancelled")
            cancelAnswerStream(data.answer_id);
          else if (type === "diagnostics") setDiagnostics(data);
          else if (type === "error") setError(data.message);
        } catch {
          // ignore malformed event
        }
      };

      ws.onclose = () => {
        if (pingTimer) window.clearInterval(pingTimer);
        if (!closed) {
          useAppStore.setState({ backendHealthy: false });
          reconnectTimer = window.setTimeout(connect, 1200);
        }
      };
    };

    connect();

    return () => {
      closed = true;
      if (pingTimer) window.clearInterval(pingTimer);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [
    sessionId,
    setLiveStatus,
    setAudioLevel,
    setPartialTranscript,
    addFinalTranscript,
    startAnswerStream,
    appendAnswerChunk,
    finishAnswerStream,
    cancelAnswerStream,
    setDiagnostics,
    setError,
  ]);
}
