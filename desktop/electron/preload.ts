import { contextBridge, ipcRenderer } from "electron";

export type ShortcutAction = "toggle-pause" | "copy-answer" | "cancel-ai";

const api = {
  getBackendStatus: (): Promise<{ healthy: boolean; baseUrl: string; wsBaseUrl: string; logs: string[] }> =>
    ipcRenderer.invoke("backend:status"),
  restartBackend: (): Promise<boolean> => ipcRenderer.invoke("backend:restart"),

  openOverlay: (sessionId?: string | null): Promise<void> =>
    ipcRenderer.invoke("overlay:open", sessionId ?? null),
  closeOverlay: (): Promise<void> => ipcRenderer.invoke("overlay:close"),
  toggleOverlay: (sessionId?: string | null): Promise<boolean> =>
    ipcRenderer.invoke("overlay:toggle", sessionId ?? null),
  setOverlayOpacity: (opacity: number): Promise<void> =>
    ipcRenderer.invoke("overlay:setOpacity", opacity),
  setContentProtection: (enabled: boolean): Promise<void> =>
    ipcRenderer.invoke("overlay:setContentProtection", enabled),

  setActiveSession: (sessionId: string | null): Promise<void> =>
    ipcRenderer.invoke("session:setActive", sessionId),
  getActiveSession: (): Promise<string | null> =>
    ipcRenderer.invoke("session:getActive"),
  onActiveSessionChanged: (cb: (sessionId: string | null) => void): (() => void) => {
    const handler = (_event: Electron.IpcRendererEvent, sid: string | null) => cb(sid);
    ipcRenderer.on("session:activeChanged", handler);
    return () => ipcRenderer.removeListener("session:activeChanged", handler);
  },

  onShortcut: (cb: (action: ShortcutAction) => void): (() => void) => {
    const handler = (_event: Electron.IpcRendererEvent, action: ShortcutAction) => cb(action);
    ipcRenderer.on("shortcut:triggered", handler);
    return () => ipcRenderer.removeListener("shortcut:triggered", handler);
  },

  copyToClipboard: (text: string): Promise<void> =>
    ipcRenderer.invoke("clipboard:writeText", text),

  overlayWindowAction: (action: "minimize" | "close"): Promise<void> =>
    ipcRenderer.invoke("overlay:windowAction", action),
};

contextBridge.exposeInMainWorld("interviewPilot", api);

export type InterviewPilotBridge = typeof api;
