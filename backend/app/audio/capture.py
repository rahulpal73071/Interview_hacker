"""Dual-channel Windows WASAPI audio capture using thread-safe callback streams."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import sys
import threading
import time
from collections.abc import Callable
from typing import Literal

import numpy as np
import pyaudiowpatch as pyaudio

from app.audio.vad import AdaptiveVAD, VADSegmentEvent

logger = logging.getLogger(__name__)

TARGET_SR = 16000
FRAME_MS = 30
TARGET_FRAME_SAMPLES = TARGET_SR * FRAME_MS // 1000  # 480 samples


class _SharedPortAudio:
    """Serializes PortAudio C-API lifecycle calls across threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pa: pyaudio.PyAudio | None = None
        self._active_streams: int = 0

    def acquire(self) -> tuple[threading.Lock, pyaudio.PyAudio]:
        with self._lock:
            if self._pa is None:
                self._pa = pyaudio.PyAudio()
            self._active_streams += 1
            return self._lock, self._pa

    def release(self) -> None:
        with self._lock:
            self._active_streams = max(0, self._active_streams - 1)
            if self._active_streams == 0 and self._pa is not None:
                try:
                    self._pa.terminate()
                except Exception:
                    pass
                self._pa = None


_PORTAUDIO = _SharedPortAudio()


def resample_to_16k_mono(
    pcm_int16: bytes, src_rate: int, src_channels: int
) -> np.ndarray:
    """Convert raw int16 interleaved PCM bytes into 16kHz mono float32 [-1, 1]."""
    arr = np.frombuffer(pcm_int16, dtype=np.int16).astype(np.float32) / 32768.0
    if src_channels > 1:
        usable = (arr.size // src_channels) * src_channels
        if usable == 0:
            return np.empty(0, dtype=np.float32)
        arr = arr[:usable].reshape(-1, src_channels).mean(axis=1)

    if src_rate == TARGET_SR or arr.size == 0:
        return arr

    new_len = max(1, int(round(arr.size * TARGET_SR / src_rate)))
    x_old = np.linspace(0.0, 1.0, num=arr.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=new_len, endpoint=False)
    return np.interp(x_new, x_old, arr).astype(np.float32)


class AudioChannelCapture:
    """Non-blocking PyAudioWPatch callback capture pushing VAD events onto asyncio."""

    def __init__(
        self,
        speaker: Literal["interviewer", "candidate"],
        device_index: int,
        loop: asyncio.AbstractEventLoop,
        on_segment: Callable[[str, VADSegmentEvent], None],
        on_level: Callable[[str, float], None],
        on_error: Callable[[str, str], None],
        silence_ms: int = 550,
        min_speech_ms: int = 350,
    ) -> None:
        self.speaker = speaker
        self.device_index = device_index
        self.loop = loop
        self.on_segment = on_segment
        self.on_level = on_level
        self.on_error = on_error
        self.silence_ms = silence_ms
        self.vad = AdaptiveVAD(
            sample_rate=TARGET_SR,
            frame_ms=FRAME_MS,
            silence_ms=silence_ms,
            min_speech_ms=min_speech_ms,
        )
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._paused = False
        self._vad_lock = threading.Lock()
        self._residual = np.empty(0, dtype=np.float32)
        self._last_frame_at = 0.0
        self._last_level_emit = 0.0

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        if paused:
            with self._vad_lock:
                self.vad.reset()
                self._residual = np.empty(0, dtype=np.float32)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_capture,
            name=f"audio-{self.speaker}-{self.device_index}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None

    def _run_capture(self) -> None:
        com_initialized = False
        if sys.platform == "win32":
            try:
                ctypes.windll.ole32.CoInitializeEx(None, 0)
                com_initialized = True
            except Exception:
                pass
        pa_lock, pa = _PORTAUDIO.acquire()
        stream = None
        try:
            with pa_lock:
                dev = pa.get_device_info_by_index(self.device_index)
                channels = max(1, min(2, int(dev.get("maxInputChannels", 2))))
                src_rate = int(dev.get("defaultSampleRate", 48000))
                chunk_frames = max(256, int(src_rate * FRAME_MS / 1000))

                def callback(in_data: bytes | None, _frame_count: int, _time_info: dict, _status: int):
                    if self._stop_event.is_set():
                        return (None, pyaudio.paComplete)
                    if self._paused or not in_data:
                        return (None, pyaudio.paContinue)

                    samples = resample_to_16k_mono(in_data, src_rate, channels)
                    if samples.size == 0:
                        return (None, pyaudio.paContinue)

                    with self._vad_lock:
                        self._last_frame_at = time.monotonic()
                        buf = (
                            np.concatenate([self._residual, samples])
                            if self._residual.size
                            else samples
                        )
                        offset = 0
                        while offset + TARGET_FRAME_SAMPLES <= buf.size:
                            frame = buf[offset : offset + TARGET_FRAME_SAMPLES]
                            offset += TARGET_FRAME_SAMPLES
                            event, rms = self.vad.process_frame(frame)
                            now = time.monotonic()
                            if now - self._last_level_emit >= 0.12:
                                self._last_level_emit = now
                                self.loop.call_soon_threadsafe(
                                    self.on_level, self.speaker, rms
                                )
                            if event is not None:
                                self.loop.call_soon_threadsafe(
                                    self.on_segment, self.speaker, event
                                )
                        self._residual = buf[offset:]
                    return (None, pyaudio.paContinue)

                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=channels,
                    rate=src_rate,
                    input=True,
                    input_device_index=self.device_index,
                    frames_per_buffer=chunk_frames,
                    start=False,
                    stream_callback=callback,
                )
                stream.start_stream()

            silence_sec = max(0.35, self.silence_ms / 1000.0)
            while not self._stop_event.is_set():
                self._stop_event.wait(0.15)
                if self._stop_event.is_set():
                    break
                with self._vad_lock:
                    if (
                        self.vad.in_speech
                        and self._last_frame_at > 0
                        and (time.monotonic() - self._last_frame_at) >= silence_sec
                    ):
                        ev = self.vad.flush_if_active()
                        if ev is not None:
                            self.loop.call_soon_threadsafe(
                                self.on_segment, self.speaker, ev
                            )
                            self.loop.call_soon_threadsafe(
                                self.on_level, self.speaker, 0.0
                            )
        except Exception as exc:
            logger.exception("Audio capture error on %s", self.speaker)
            self.loop.call_soon_threadsafe(
                self.on_error,
                self.speaker,
                f"Failed to open audio device #{self.device_index}: {exc}",
            )
        finally:
            if stream is not None:
                with pa_lock:
                    try:
                        stream.stop_stream()
                    except Exception:
                        pass
                    try:
                        stream.close()
                    except Exception:
                        pass
            _PORTAUDIO.release()
            if com_initialized and sys.platform == "win32":
                try:
                    ctypes.windll.ole32.CoUninitialize()
                except Exception:
                    pass
