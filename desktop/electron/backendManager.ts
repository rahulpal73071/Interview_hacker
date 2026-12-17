import { ChildProcess, execFile, spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { app } from "electron";

export class BackendManager {
  private proc: ChildProcess | null = null;
  private readonly host = "127.0.0.1";
  private readonly port = 8765;
  private logs: string[] = [];

  get baseUrl(): string {
    return `http://${this.host}:${this.port}`;
  }

  get wsBaseUrl(): string {
    return `ws://${this.host}:${this.port}`;
  }

  get recentLogs(): string[] {
    return this.logs.slice(-40);
  }

  private pushLog(line: string): void {
    const trimmed = line.trim();
    if (!trimmed) return;
    this.logs.push(trimmed);
    if (this.logs.length > 150) {
      this.logs.shift();
    }
  }

  async isHealthy(): Promise<boolean> {
    return new Promise((resolve) => {
      const req = http.get(`${this.baseUrl}/api/health`, { timeout: 1200 }, (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      });
      req.on("error", () => resolve(false));
      req.on("timeout", () => {
        req.destroy();
        resolve(false);
      });
    });
  }

  async start(): Promise<boolean> {
    if (await this.isHealthy()) {
      this.pushLog("Backend already running on port 8765.");
      return true;
    }

    if (app.isPackaged) {
      const exePath = path.join(
        process.resourcesPath,
        "backend",
        "interviewpilot-backend.exe"
      );
      if (!fs.existsSync(exePath)) {
        this.pushLog(`Packaged backend binary not found: ${exePath}`);
        return false;
      }
      this.proc = spawn(exePath, [], {
        cwd: path.dirname(exePath),
        env: {
          ...process.env,
          INTERVIEWPILOT_HOST: this.host,
          INTERVIEWPILOT_PORT: String(this.port),
        },
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
      });
    } else {
      const backendDir = path.resolve(__dirname, "..", "..", "backend");
      const venvPython = path.join(backendDir, ".venv", "Scripts", "python.exe");
      const pythonBin = fs.existsSync(venvPython) ? venvPython : "python";
      this.proc = spawn(
        pythonBin,
        ["-m", "uvicorn", "app.main:app", "--host", this.host, "--port", String(this.port)],
        {
          cwd: backendDir,
          env: {
            ...process.env,
            INTERVIEWPILOT_HOST: this.host,
            INTERVIEWPILOT_PORT: String(this.port),
          },
          windowsHide: true,
          stdio: ["ignore", "pipe", "pipe"],
        }
      );
    }

    this.proc.stdout?.on("data", (chunk: Buffer) => this.pushLog(chunk.toString("utf8")));
    this.proc.stderr?.on("data", (chunk: Buffer) => this.pushLog(chunk.toString("utf8")));
    this.proc.on("exit", (code) => {
      this.pushLog(`Backend process exited with code ${code ?? "null"}`);
      this.proc = null;
    });

    const deadline = Date.now() + 25000;
    while (Date.now() < deadline) {
      if (await this.isHealthy()) {
        return true;
      }
      await new Promise((r) => setTimeout(r, 250));
    }
    return false;
  }

  stop(): void {
    if (!this.proc || !this.proc.pid) return;
    const pid = this.proc.pid;
    if (process.platform === "win32") {
      execFile("taskkill", ["/PID", String(pid), "/T", "/F"], () => {});
    } else {
      this.proc.kill("SIGTERM");
    }
    this.proc = null;
  }
}
