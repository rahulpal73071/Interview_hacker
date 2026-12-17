"""Low-latency streaming STT using lazy-loaded faster-whisper (int8 CPU) or cloud Whisper."""

from __future__ import annotations

import asyncio
import io
import logging
import re
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import numpy as np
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
    """Thread-safe STT engine supporting local faster-whisper and cloud Whisper APIs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: WhisperModel | None = None
        self._loaded_model_name: str = ""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")
        self._lock = asyncio.Lock()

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
        text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
        return text

    async def transcribe(
        self, audio_16k: np.ndarray, language: str = "en"
    ) -> tuple[str, float]:
        """Transcribe 16kHz mono float32 audio; returns (clean_text, latency_ms)."""
        t0 = time.perf_counter()
        engine = self.settings.stt_engine

        if engine in ("openai_whisper", "groq_whisper") and self.settings.openai_api_key:
            wav_bytes = float32_to_wav_bytes(audio_16k)
            wav_file = io.BytesIO(wav_bytes)
            wav_file.name = "chunk.wav"
            base_url = (
                "https://api.groq.com/openai/v1"
                if engine == "groq_whisper"
                else None
            )
            model_name = (
                "whisper-large-v3-turbo"
                if engine == "groq_whisper"
                else "whisper-1"
            )
            api_key = (
                self.settings.openai_compat_api_key or self.settings.openai_api_key
                if engine == "groq_whisper"
                else self.settings.openai_api_key
            )
            client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=15.0)
            resp = await client.audio.transcriptions.create(
                model=model_name,
                file=wav_file,
                language=language if language != "auto" else None,
            )
            raw_text = (getattr(resp, "text", "") or "").strip()
        else:
            loop = asyncio.get_running_loop()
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
