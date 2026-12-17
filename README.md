# InterviewPilot

**InterviewPilot** is a high-speed, local-first Windows desktop AI interview assistant built with **Electron + React + TypeScript + Vite + Tailwind CSS + Framer Motion** and a **Python + FastAPI + WebSockets + SQLite** backend.

## Key Features

- **Dual-Channel Windows Audio Capture:** Native WASAPI loopback (`PyAudioWPatch`) for interviewer/meeting audio plus separate microphone input — no third-party virtual audio cables required.
- **Low-Latency Streaming Pipeline:** Adaptive RMS/ZCR Voice Activity Detection (VAD) with pre-roll, incremental `faster-whisper` (`int8` CPU) or cloud Whisper STT, question completeness gating, follow-up coreference resolution, duplicate suppression, and immediate cancellation of superseded AI streams.
- **Natural Answer Engine:** Speaks in concise, direct, conversational English without generic AI intros, buzzword spam, or fabricated experience. Supports **Technical**, **HR/Behavioral**, **Coding**, **System Design**, and **General** modes.
- **Personal Knowledge Base:** Upload Resume PDF/DOCX/TXT/MD, Job Descriptions, Project Write-ups, and Technical Notes. Indexed locally in SQLite FTS5 + BM25, distinguishing explicit resume facts from inferred document context.
- **Multi-Provider AI Router:** Supports **Google Gemini**, **OpenAI**, and **OpenAI-compatible** endpoints (Ollama, Groq, OpenRouter, LM Studio). API keys are encrypted locally via Windows DPAPI and never exposed to the Electron renderer process.
- **Dual Interface:** Full Main Dashboard + compact always-on-top draggable/resizable Floating Overlay (`Alt+Shift+Space`) with opacity control, optional screen-share protection (`setContentProtection`), copy shortcut (`Alt+Shift+C`), pause/resume (`Alt+Shift+P`), and manual text-input fallback.

## Project Structure

```text
InterviewPilot/
├── .env.example
├── README.md
├── backend/
│   ├── app/
│   │   ├── audio/          # WASAPI device discovery, adaptive VAD, dual capture, faster-whisper STT
│   │   ├── intelligence/   # Question detector, context manager, prompt builder, LLM router
│   │   ├── knowledge/      # PDF/DOCX/TXT parser & SQLite FTS5 + BM25 retriever
│   │   ├── models/         # Pydantic v2 schemas
│   │   ├── pipeline/       # Real-time session orchestrator
│   │   ├── config.py       # Settings + Windows DPAPI secret storage
│   │   ├── database.py     # Async SQLite repository (WAL + FTS5)
│   │   └── main.py         # FastAPI REST + WebSocket server
│   ├── tests/              # Pytest unit, integration, and latency benchmark suite
│   ├── interviewpilot_backend.spec
│   └── requirements.txt
└── desktop/
    ├── electron/           # Context-isolated Electron main, preload, and backend process manager
    └── src/                # React + TypeScript + Tailwind + Framer Motion UI
```

## Development Setup

1. **Backend**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   .\.venv\Scripts\python.exe -m pytest -v
   ```

2. **Desktop App**
   ```powershell
   cd desktop
   npm install
   npm run dev
   ```
   Electron automatically starts and stops the Python backend on `http://127.0.0.1:8765`.

3. **Configure API Keys**
   Open **Session Settings** inside InterviewPilot to add your Gemini, OpenAI, or OpenAI-compatible API key (saved locally using Windows DPAPI), or copy `.env.example` to `.env`.

## Building the Windows Installer (`.exe`)

1. Package the Python backend with PyInstaller:
   ```powershell
   cd backend
   .\.venv\Scripts\pyinstaller.exe --noconfirm interviewpilot_backend.spec
   ```
2. Build the Electron NSIS Windows installer:
   ```powershell
   cd desktop
   npm run package:exe
   ```
   The installer is generated under `desktop/release/`.

## Attribution & Open-Source Libraries

InterviewPilot's architecture was informed by open-source desktop copilots (`innovatorved/realtime-interview-copilot` MIT, `elias-soykat/interview-copilot`, `ericwang915/interview-copilot`) and uses permissive-license packages including `PyAudioWPatch` (MIT), `faster-whisper` (MIT), `FastAPI` (MIT), `Electron` (MIT), and `React` (MIT).
