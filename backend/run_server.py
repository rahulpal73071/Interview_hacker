"""Launcher entrypoint used for PyInstaller packaging of InterviewPilot backend."""

from __future__ import annotations

import os
import sys

import uvicorn

from app.config import RuntimeConfigStore
from app.main import app


def main() -> None:
    cfg = RuntimeConfigStore().settings
    host = os.environ.get("INTERVIEWPILOT_HOST", cfg.host)
    port = int(os.environ.get("INTERVIEWPILOT_PORT", str(cfg.port)))
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        import multiprocessing

        multiprocessing.freeze_support()
    main()
