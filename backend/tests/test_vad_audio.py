"""Adaptive VAD and audio resampling tests."""

from __future__ import annotations

import numpy as np

from app.audio.capture import TARGET_FRAME_SAMPLES, resample_to_16k_mono
from app.audio.vad import AdaptiveVAD


def test_resample_48k_stereo_to_16k_mono() -> None:
    # 30ms of 48kHz stereo = 1440 frames * 2 channels
    t = np.linspace(0, 0.03, 1440, endpoint=False)
    mono = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    stereo = np.column_stack([mono, mono]).ravel().tobytes()
    out = resample_to_16k_mono(stereo, src_rate=48000, src_channels=2)
    assert out.dtype == np.float32
    assert out.size == TARGET_FRAME_SAMPLES


def test_vad_detects_speech_and_emits_final_on_silence() -> None:
    vad = AdaptiveVAD(silence_ms=150, min_speech_ms=120, partial_interval_ms=300)
    silence = np.zeros(TARGET_FRAME_SAMPLES, dtype=np.float32)
    t = np.linspace(0, 0.03, TARGET_FRAME_SAMPLES, endpoint=False)
    speech = (0.15 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)

    # Background idle frames
    for _ in range(5):
        ev, _ = vad.process_frame(silence)
        assert ev is None

    # Active speech (~240ms)
    for _ in range(8):
        vad.process_frame(speech)

    # Trailing silence (~210ms) triggers final segment
    final_ev = None
    for _ in range(8):
        ev, _ = vad.process_frame(silence)
        if ev is not None and ev.is_final:
            final_ev = ev
            break

    assert final_ev is not None
    assert final_ev.is_final is True
    assert final_ev.duration_ms >= 200


def test_vad_flush_if_active_for_loopback_idle() -> None:
    vad = AdaptiveVAD(silence_ms=500, min_speech_ms=120)
    t = np.linspace(0, 0.03, TARGET_FRAME_SAMPLES, endpoint=False)
    speech = (0.15 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)

    for _ in range(6):
        vad.process_frame(speech)

    ev = vad.flush_if_active()
    assert ev is not None
    assert ev.is_final is True
    assert vad.in_speech is False
