import React, { useEffect, useMemo, useState } from "react";
import { Dashboard } from "./components/Dashboard";
import { FloatingOverlay } from "./components/FloatingOverlay";
import { useSessionSocket } from "./hooks/useSessionSocket";
import { useAppStore } from "./store/useAppStore";

export const App: React.FC = () => {
  const params = useMemo(() => new URLSearchParams(window.location.search), []);
  const view = params.get("view") === "overlay" ? "overlay" : "dashboard";
  const initialSessionId = params.get("sessionId");

  const { activeSession, refreshBootstrap, loadSession } = useAppStore();
  const [boundSessionId, setBoundSessionId] = useState<string | null>(initialSessionId);

  useEffect(() => {
    refreshBootstrap();
    const timer = window.setInterval(() => {
      if (!useAppStore.getState().backendHealthy) {
        refreshBootstrap();
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [refreshBootstrap]);

  useEffect(() => {
    if (initialSessionId) {
      loadSession(initialSessionId).catch(() => {});
    } else if (window.interviewPilot) {
      window.interviewPilot.getActiveSession().then((sid) => {
        if (sid) {
          setBoundSessionId(sid);
          loadSession(sid).catch(() => {});
        }
      });
    }
  }, [initialSessionId, loadSession]);

  useEffect(() => {
    if (!window.interviewPilot) return;
    return window.interviewPilot.onActiveSessionChanged((sid) => {
      setBoundSessionId(sid);
      if (sid) {
        loadSession(sid).catch(() => {});
      }
    });
  }, [loadSession]);

  const socketSessionId = activeSession?.id ?? boundSessionId;
  useSessionSocket(socketSessionId);

  return view === "overlay" ? <FloatingOverlay /> : <Dashboard />;
};

export default App;
