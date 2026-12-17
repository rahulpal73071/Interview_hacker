"""Configuration and secure credential storage for InterviewPilot."""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import json
import os
import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_data_dir() -> Path:
    """Return the per-user application data directory on Windows."""
    override = os.environ.get("INTERVIEWPILOT_DATA_DIR", "").strip()
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "InterviewPilot"
    return Path.home() / ".interviewpilot"


def _dpapi_protect(plaintext: str) -> str:
    """Encrypt a UTF-8 string using Windows DPAPI (current user scope)."""
    if not plaintext:
        return ""
    if sys.platform != "win32":
        return "b64:" + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    raw = plaintext.encode("utf-8")
    in_blob = DATA_BLOB(len(raw), ctypes.create_string_buffer(raw, len(raw)))
    out_blob = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "InterviewPilotSecret",
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        raise OSError("CryptProtectData failed")
    try:
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(ciphertext: str) -> str:
    """Decrypt a DPAPI-protected string."""
    if not ciphertext:
        return ""
    if ciphertext.startswith("b64:"):
        return base64.b64decode(ciphertext[4:]).decode("utf-8")
    if not ciphertext.startswith("dpapi:") or sys.platform != "win32":
        return ciphertext

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    raw = base64.b64decode(ciphertext[6:])
    in_blob = DATA_BLOB(len(raw), ctypes.create_string_buffer(raw, len(raw)))
    out_blob = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        return ""
    try:
        decrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return decrypted.decode("utf-8")
    finally:
        kernel32.LocalFree(out_blob.pbData)


class Settings(BaseSettings):
    """Runtime settings loaded from environment / .env and local secret store."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="127.0.0.1", alias="INTERVIEWPILOT_HOST")
    port: int = Field(default=8765, alias="INTERVIEWPILOT_PORT")
    default_provider: Literal["gemini", "openai", "openai_compatible"] = Field(
        default="gemini", alias="INTERVIEWPILOT_DEFAULT_PROVIDER"
    )

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    openai_compat_base_url: str = Field(
        default="http://127.0.0.1:11434/v1", alias="OPENAI_COMPAT_BASE_URL"
    )
    openai_compat_api_key: str = Field(default="", alias="OPENAI_COMPAT_API_KEY")
    openai_compat_model: str = Field(
        default="llama3.2", alias="OPENAI_COMPAT_MODEL"
    )

    stt_engine: Literal[
        "faster_whisper",
        "gemini_stt",
        "openai_whisper",
        "groq_whisper",
        "windows_sapi",
    ] = Field(default="faster_whisper", alias="INTERVIEWPILOT_STT_ENGINE")
    whisper_model: str = Field(default="tiny.en", alias="INTERVIEWPILOT_WHISPER_MODEL")
    whisper_compute: str = Field(default="int8", alias="INTERVIEWPILOT_WHISPER_COMPUTE")
    whisper_cpu_threads: int = Field(
        default=4, alias="INTERVIEWPILOT_WHISPER_CPU_THREADS"
    )

    vad_silence_ms: int = Field(default=550, alias="INTERVIEWPILOT_VAD_SILENCE_MS")
    min_speech_ms: int = Field(default=350, alias="INTERVIEWPILOT_MIN_SPEECH_MS")
    auto_answer: bool = Field(default=True, alias="INTERVIEWPILOT_AUTO_ANSWER")

    @property
    def data_dir(self) -> Path:
        path = default_data_dir()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "interviewpilot.db"

    @property
    def uploads_dir(self) -> Path:
        path = self.data_dir / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def config_file(self) -> Path:
        return self.data_dir / "config.json"


class RuntimeConfigStore:
    """Persists user preferences and DPAPI-encrypted API keys locally."""

    SECRET_FIELDS = ("openai_api_key", "gemini_api_key", "openai_compat_api_key")
    PLAIN_FIELDS = (
        "default_provider",
        "openai_model",
        "gemini_model",
        "openai_compat_base_url",
        "openai_compat_model",
        "stt_engine",
        "whisper_model",
        "whisper_compute",
        "whisper_cpu_threads",
        "vad_silence_ms",
        "min_speech_ms",
        "auto_answer",
    )

    def __init__(self, base: Settings | None = None) -> None:
        self.settings = base or Settings()
        self._load_persisted()

    def _load_persisted(self) -> None:
        cfg_path = self.settings.config_file
        if not cfg_path.exists():
            return
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        for field in self.PLAIN_FIELDS:
            if field in data and data[field] is not None:
                setattr(self.settings, field, data[field])

        secrets = data.get("secrets", {})
        for field in self.SECRET_FIELDS:
            enc = secrets.get(field, "")
            if enc:
                decrypted = _dpapi_unprotect(enc)
                if decrypted:
                    setattr(self.settings, field, decrypted)

    def save(self, updates: dict[str, Any]) -> None:
        for key, value in updates.items():
            if value is None:
                continue
            if key in self.SECRET_FIELDS:
                if value == "__CLEAR__":
                    setattr(self.settings, key, "")
                elif value != "":
                    setattr(self.settings, key, str(value).strip())
            elif key in self.PLAIN_FIELDS:
                setattr(self.settings, key, value)

        payload: dict[str, Any] = {
            field: getattr(self.settings, field) for field in self.PLAIN_FIELDS
        }
        payload["secrets"] = {
            field: _dpapi_protect(getattr(self.settings, field))
            for field in self.SECRET_FIELDS
            if getattr(self.settings, field)
        }
        self.settings.config_file.write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )

    @staticmethod
    def _mask(key: str) -> str:
        if not key:
            return ""
        if len(key) <= 8:
            return "*" * len(key)
        return f"{key[:4]}...{key[-4:]}"

    def public_summary(self) -> dict[str, Any]:
        """Return non-secret settings + masked key status safe for UI rendering."""
        s = self.settings
        return {
            "default_provider": s.default_provider,
            "openai_model": s.openai_model,
            "gemini_model": s.gemini_model,
            "openai_compat_base_url": s.openai_compat_base_url,
            "openai_compat_model": s.openai_compat_model,
            "stt_engine": s.stt_engine,
            "whisper_model": s.whisper_model,
            "vad_silence_ms": s.vad_silence_ms,
            "min_speech_ms": s.min_speech_ms,
            "auto_answer": s.auto_answer,
            "providers": {
                "gemini": {
                    "configured": bool(s.gemini_api_key),
                    "masked_key": self._mask(s.gemini_api_key),
                    "model": s.gemini_model,
                },
                "openai": {
                    "configured": bool(s.openai_api_key),
                    "masked_key": self._mask(s.openai_api_key),
                    "model": s.openai_model,
                },
                "openai_compatible": {
                    "configured": bool(s.openai_compat_base_url),
                    "masked_key": self._mask(s.openai_compat_api_key),
                    "base_url": s.openai_compat_base_url,
                    "model": s.openai_compat_model,
                },
            },
        }
