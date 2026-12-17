"""Launcher entrypoint used for PyInstaller packaging of InterviewPilot backend."""

from __future__ import annotations

import os
import sys


def _probe_whisper() -> int:
    """Safely test ctranslate2/faster-whisper in an isolated child process."""
    try:
        from faster_whisper import WhisperModel

        model_name = os.environ.get("INTERVIEWPILOT_PROBE_MODEL", "tiny.en")
        WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=1)
        return 0
    except Exception:
        return 2


def main() -> None:
    if "--probe-whisper" in sys.argv:
        sys.exit(_probe_whisper())

    import uvicorn

    from app.config import RuntimeConfigStore
    from app.main import app

    cfg = RuntimeConfigStore().settings
    host = os.environ.get("INTERVIEWPILOT_HOST", cfg.host)
    port = int(os.environ.get("INTERVIEWPILOT_PORT", str(cfg.port)))
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        import multiprocessing

        multiprocessing.freeze_support()
    main()
