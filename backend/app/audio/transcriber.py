"""Crash-proof streaming STT supporting faster-whisper, Gemini Audio, OpenAI/Groq Whisper, and Windows SAPI."""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from google import genai
from google.genai import types as genai_types
from openai import AsyncOpenAI

from app.config import Settings

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

HALLUCINATIONS = {
    "thank you.",
    "thank you",
    "thanks for watching.",
    "thanks for watching",
    "you",
    "bye.",
    "subtitles by the amara.org community",
    ".",
}


def float32_to_wav_bytes(audio_16k: np.ndarray, sample_rate: int = 16000) -> bytes:
    pcm16 = np.clip(audio_16k * 32767.0, -32768, 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


class StreamingTranscriber:
    """Thread-safe STT engine with automatic crash-proof fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: WhisperModel | None = None
        self._loaded_model_name: str = ""
        self._whisper_probe_ok: bool | None = None
        self._fallback_notice: str | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")
        self._lock = asyncio.Lock()
        self._gemini_clients: dict[str, genai.Client] = {}

    @property
    def fallback_notice(self) -> str | None:
        return self._fallback_notice

    def _probe_faster_whisper_sync(self) -> bool:
        """Probe faster-whisper in a disposable subprocess so native ABI faults never kill the server."""
        if self._whisper_probe_ok is not None:
            return self._whisper_probe_ok

        env = {
            **os.environ,
            "INTERVIEWPILOT_PROBE_MODEL": self.settings.whisper_model,
        }
        try:
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--probe-whisper"]
            else:
                run_server = Path(__file__).resolve().parents[2] / "run_server.py"
                cmd = [sys.executable, str(run_server), "--probe-whisper"]
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                timeout=45,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._whisper_probe_ok = proc.returncode == 0
        except Exception as exc:
            logger.warning("faster-whisper probe failed: %s", exc)
            self._whisper_probe_ok = False

        if not self._whisper_probe_ok:
            self._fallback_notice = (
                "Local faster-whisper is unavailable on this Windows VC++ runtime; "
                "using automatic STT fallback (Gemini Audio / Windows Speech)."
            )
            logger.warning(self._fallback_notice)
        return self._whisper_probe_ok

    def _ensure_local_model(self) -> WhisperModel:
        from faster_whisper import WhisperModel

        desired = self.settings.whisper_model
        if self._model is None or self._loaded_model_name != desired:
            logger.info(
                "Loading faster-whisper model '%s' (%s, threads=%d)...",
                desired,
                self.settings.whisper_compute,
                self.settings.whisper_cpu_threads,
            )
            self._model = WhisperModel(
                desired,
                device="cpu",
                compute_type=self.settings.whisper_compute,
                cpu_threads=self.settings.whisper_cpu_threads,
            )
            self._loaded_model_name = desired
        return self._model

    def _transcribe_local_sync(self, audio_16k: np.ndarray, language: str) -> str:
        model = self._ensure_local_model()
        lang = language if language and language != "auto" else None
        segments, _ = model.transcribe(
            audio_16k,
            language=lang,
            beam_size=1,
            best_of=1,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
        )
        return " ".join(seg.text.strip() for seg in segments if seg.text).strip()

    def _transcribe_sapi_sync(self, audio_16k: np.ndarray) -> str:
        """Offline Windows System.Speech fallback requiring zero third-party C++ DLLs."""
        if sys.platform != "win32":
            return ""
        wav_bytes = float32_to_wav_bytes(audio_16k)
        tmp_path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tf.write(wav_bytes)
                tmp_path = tf.name
            safe_path = tmp_path.replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
                "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
                f"$rec.SetInputToWaveFile('{safe_path}'); "
                "$res = $rec.Recognize(); "
                "if ($res -and $res.Text) { Write-Output $res.Text }; "
                "$rec.Dispose()"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=12,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return (proc.stdout or "").strip()
        except Exception as exc:
            logger.warning("Windows SAPI STT failed: %s", exc)
            return ""
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    async def _transcribe_gemini(self, audio_16k: np.ndarray, language: str) -> str:
        api_key = self.settings.gemini_api_key
        if not api_key:
            return ""
        if api_key not in self._gemini_clients:
            self._gemini_clients[api_key] = genai.Client(api_key=api_key)
        client = self._gemini_clients[api_key]
        wav_bytes = float32_to_wav_bytes(audio_16k)
        lang_hint = f" in language '{language}'" if language and language != "auto" else ""
        prompt = (
            f"Transcribe the spoken audio{lang_hint} verbatim as plain text. "
            "If there is no clear speech or only noise, return an empty string. "
            "Do not add labels, timestamps, or commentary."
        )
        resp = await client.aio.models.generate_content(
            model=self.settings.gemini_model or "gemini-2.5-flash",
            contents=[
                prompt,
                genai_types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
            ],
            config=genai_types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=200,
            ),
        )
        return (getattr(resp, "text", None) or "").strip()

    async def _transcribe_openai_whisper(
        self, audio_16k: np.ndarray, language: str, groq: bool = False
    ) -> str:
        api_key = (
            self.settings.openai_compat_api_key or self.settings.openai_api_key
            if groq
            else self.settings.openai_api_key
        )
        if not api_key:
            return ""
        wav_file = io.BytesIO(float32_to_wav_bytes(audio_16k))
        wav_file.name = "chunk.wav"
        client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1" if groq else None,
            timeout=15.0,
        )
        resp = await client.audio.transcriptions.create(
            model="whisper-large-v3-turbo" if groq else "whisper-1",
            file=wav_file,
            language=language if language != "auto" else None,
        )
        return (getattr(resp, "text", "") or "").strip()

    def _resolve_effective_engine(self) -> str:
        engine = self.settings.stt_engine
        if engine != "faster_whisper":
            return engine
        if self._probe_faster_whisper_sync():
            return "faster_whisper"
        if self.settings.gemini_api_key:
            return "gemini_stt"
        if self.settings.openai_api_key:
            return "openai_whisper"
        return "windows_sapi"

    async def transcribe(
        self, audio_16k: np.ndarray, language: str = "en"
    ) -> tuple[str, float]:
        """Transcribe 16kHz mono float32 audio; returns (clean_text, latency_ms)."""
        t0 = time.perf_counter()
        loop = asyncio.get_running_loop()
        engine = await loop.run_in_executor(
            self._executor, self._resolve_effective_engine
        )

        raw_text = ""
        if engine == "gemini_stt":
            raw_text = await self._transcribe_gemini(audio_16k, language)
        elif engine in ("openai_whisper", "groq_whisper"):
            raw_text = await self._transcribe_openai_whisper(
                audio_16k, language, groq=(engine == "groq_whisper")
            )
        elif engine == "windows_sapi":
            async with self._lock:
                raw_text = await loop.run_in_executor(
                    self._executor, self._transcribe_sapi_sync, audio_16k
                )
        else:
            async with self._lock:
                raw_text = await loop.run_in_executor(
                    self._executor, self._transcribe_local_sync, audio_16k, language
                )

        cleaned = re.sub(r"\s+", " ", raw_text).strip()
        if cleaned.lower() in HALLUCINATIONS:
            cleaned = ""
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return cleaned, latency_ms

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)
