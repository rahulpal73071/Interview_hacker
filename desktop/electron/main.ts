import path from "node:path";
import { pathToFileURL } from "node:url";
import {
  BrowserWindow,
  Menu,
  Tray,
  app,
  clipboard,
  globalShortcut,
  ipcMain,
  nativeImage,
} from "electron";
import { BackendManager } from "./backendManager";

const backend = new BackendManager();

let mainWindow: BrowserWindow | null = null;
let overlayWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let activeSessionId: string | null = null;
let overlayOpacity = 0.96;
let contentProtection = false;

function getRendererUrl(view: "dashboard" | "overlay", sessionId?: string | null): string {
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  const params = new URLSearchParams({ view });
  if (sessionId) params.set("sessionId", sessionId);

  if (devUrl) {
    return `${devUrl}/?${params.toString()}`;
  }
  const indexHtml = path.join(__dirname, "..", "dist", "index.html");
  const fileUrl = pathToFileURL(indexHtml);
  fileUrl.search = params.toString();
  return fileUrl.toString();
}

function createMainWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 780,
    minWidth: 960,
    minHeight: 640,
    backgroundColor: "#090A0F",
    title: "InterviewPilot",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWindow.loadURL(getRendererUrl("dashboard", activeSessionId));
  mainWindow.on("closed", () => {
    mainWindow = null;
    if (overlayWindow && !overlayWindow.isDestroyed()) {
      overlayWindow.close();
    }
  });
}

function createOverlayWindow(sessionId?: string | null): void {
  if (sessionId !== undefined) {
    activeSessionId = sessionId;
  }
  if (overlayWindow && !overlayWindow.isDestroyed()) {
    overlayWindow.show();
    overlayWindow.focus();
    overlayWindow.webContents.send("session:activeChanged", activeSessionId);
    return;
  }

  overlayWindow = new BrowserWindow({
    width: 470,
    height: 560,
    minWidth: 360,
    minHeight: 380,
    x: 48,
    y: 48,
    frame: false,
    alwaysOnTop: true,
    resizable: true,
    backgroundColor: "#0D0F16",
    opacity: overlayOpacity,
    title: "InterviewPilot Assistant",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  overlayWindow.setAlwaysOnTop(true, "screen-saver");
  overlayWindow.setContentProtection(contentProtection);
  overlayWindow.loadURL(getRendererUrl("overlay", activeSessionId));
  overlayWindow.on("closed", () => {
    overlayWindow = null;
  });
}

function broadcastToWindows(channel: string, payload: unknown): void {
  for (const win of [mainWindow, overlayWindow]) {
    if (win && !win.isDestroyed()) {
      win.webContents.send(channel, payload);
    }
  }
}

function registerShortcuts(): void {
  globalShortcut.register("Alt+Shift+Space", () => {
    if (overlayWindow && !overlayWindow.isDestroyed() && overlayWindow.isVisible()) {
      overlayWindow.hide();
    } else {
      createOverlayWindow(activeSessionId);
    }
  });
  globalShortcut.register("Alt+Shift+P", () => {
    broadcastToWindows("shortcut:triggered", "toggle-pause");
  });
  globalShortcut.register("Alt+Shift+C", () => {
    broadcastToWindows("shortcut:triggered", "copy-answer");
  });
  globalShortcut.register("Alt+Shift+X", () => {
    broadcastToWindows("shortcut:triggered", "cancel-ai");
  });
}

function createTray(): void {
  const icon = nativeImage.createEmpty();
  tray = new Tray(icon);
  tray.setToolTip("InterviewPilot");
  tray.setContextMenu(
    Menu.buildFromTemplate([
      {
        label: "Open Dashboard",
        click: () => {
          if (!mainWindow) createMainWindow();
          else mainWindow.show();
        },
      },
      {
        label: "Toggle Floating Assistant (Alt+Shift+Space)",
        click: () => createOverlayWindow(activeSessionId),
      },
      { type: "separator" },
      { label: "Quit InterviewPilot", click: () => app.quit() },
    ])
  );
}

function setupIpc(): void {
  ipcMain.handle("backend:status", async () => ({
    healthy: await backend.isHealthy(),
    baseUrl: backend.baseUrl,
    wsBaseUrl: backend.wsBaseUrl,
    logs: backend.recentLogs,
  }));

  ipcMain.handle("backend:restart", async () => {
    backend.stop();
    return backend.start();
  });

  ipcMain.handle("overlay:open", (_e, sessionId: string | null) => {
    createOverlayWindow(sessionId ?? activeSessionId);
  });

  ipcMain.handle("overlay:close", () => {
    if (overlayWindow && !overlayWindow.isDestroyed()) {
      overlayWindow.close();
    }
  });

  ipcMain.handle("overlay:toggle", (_e, sessionId: string | null) => {
    if (overlayWindow && !overlayWindow.isDestroyed() && overlayWindow.isVisible()) {
      overlayWindow.hide();
      return false;
    }
    createOverlayWindow(sessionId ?? activeSessionId);
    return true;
  });

  ipcMain.handle("overlay:setOpacity", (_e, opacity: number) => {
    overlayOpacity = Math.max(0.45, Math.min(1, Number(opacity) || 0.96));
    if (overlayWindow && !overlayWindow.isDestroyed()) {
      overlayWindow.setOpacity(overlayOpacity);
    }
  });

  ipcMain.handle("overlay:setContentProtection", (_e, enabled: boolean) => {
    contentProtection = Boolean(enabled);
    if (overlayWindow && !overlayWindow.isDestroyed()) {
      overlayWindow.setContentProtection(contentProtection);
    }
  });

  ipcMain.handle("session:setActive", (_e, sessionId: string | null) => {
    activeSessionId = sessionId;
    broadcastToWindows("session:activeChanged", activeSessionId);
  });

  ipcMain.handle("session:getActive", () => activeSessionId);

  ipcMain.handle("clipboard:writeText", (_e, text: string) => {
    clipboard.writeText(String(text ?? ""));
  });

  ipcMain.handle("overlay:windowAction", (_e, action: "minimize" | "close") => {
    if (!overlayWindow || overlayWindow.isDestroyed()) return;
    if (action === "minimize") overlayWindow.hide();
    else overlayWindow.close();
  });
}

app.whenReady().then(async () => {
  setupIpc();
  await backend.start();
  createMainWindow();
  registerShortcuts();
  try {
    createTray();
  } catch {
    // Empty icon tray may be skipped on minimal shells
  }
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
  backend.stop();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
