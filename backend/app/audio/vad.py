"""Lightweight adaptive Voice Activity Detection with pre-roll and partial triggers."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class VADSegmentEvent:
    audio_16k: np.ndarray
    is_final: bool
    duration_ms: int


class AdaptiveVAD:
    """Energy + zero-crossing-rate VAD tuned for low-CPU 16kHz mono streaming."""

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_ms: int = 30,
        silence_ms: int = 550,
        min_speech_ms: int = 350,
        partial_interval_ms: int = 900,
        max_utterance_ms: int = 15000,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.silence_frames = max(4, silence_ms // frame_ms)
        self.min_speech_frames = max(3, min_speech_ms // frame_ms)
        self.partial_frames = max(10, partial_interval_ms // frame_ms)
        self.max_frames = max(50, max_utterance_ms // frame_ms)

        self.noise_floor: float = 0.004
        self.pre_roll: deque[np.ndarray] = deque(maxlen=6)  # ~180ms pre-speech buffer
        self.active_frames: list[np.ndarray] = []
        self.in_speech: bool = False
        self.silence_counter: int = 0
        self.frames_since_partial: int = 0

    def reset(self) -> None:
        self.pre_roll.clear()
        self.active_frames.clear()
        self.in_speech = False
        self.silence_counter = 0
        self.frames_since_partial = 0

    def flush_if_active(self) -> VADSegmentEvent | None:
        """Finalize active speech when WASAPI loopback stops delivering frames."""
        if not self.in_speech:
            return None
        speech_len = len(self.active_frames) - self.silence_counter
        if speech_len >= self.min_speech_frames:
            audio = np.concatenate(self.active_frames).astype(np.float32)
            dur_ms = int(len(audio) / self.sample_rate * 1000)
            self.reset()
            return VADSegmentEvent(audio_16k=audio, is_final=True, duration_ms=dur_ms)
        self.reset()
        return None

    def process_frame(self, frame_16k: np.ndarray) -> tuple[VADSegmentEvent | None, float]:
        """Process one 16kHz float32 frame; returns (event_if_ready, rms_level)."""
        if frame_16k.size == 0:
            return None, 0.0

        rms = float(np.sqrt(np.mean(np.square(frame_16k)) + 1e-12))
        zcr = float(np.mean(np.abs(np.diff(np.signbit(frame_16k)))))

        # Dynamic threshold above slowly-adapting noise floor
        threshold = max(0.008, self.noise_floor * 2.8)
        is_speech = rms > threshold and zcr < 0.45

        if not self.in_speech:
            if not is_speech:
                # Slowly adapt noise floor when idle
                self.noise_floor = 0.96 * self.noise_floor + 0.04 * min(rms, 0.03)
                self.pre_roll.append(frame_16k)
                return None, rms

            # Speech started: prepend pre-roll so initial syllable is preserved
            self.in_speech = True
            self.active_frames = list(self.pre_roll) + [frame_16k]
            self.pre_roll.clear()
            self.silence_counter = 0
            self.frames_since_partial = 1
            return None, rms

        # Currently inside active speech
        self.active_frames.append(frame_16k)
        self.frames_since_partial += 1

        if is_speech:
            self.silence_counter = 0
        else:
            self.silence_counter += 1

        total_frames = len(self.active_frames)
        # Emit final utterance on sufficient trailing silence or max utterance cap
        if self.silence_counter >= self.silence_frames or total_frames >= self.max_frames:
            speech_len = total_frames - self.silence_counter
            if speech_len >= self.min_speech_frames:
                audio = np.concatenate(self.active_frames).astype(np.float32)
                dur_ms = int(len(audio) / self.sample_rate * 1000)
                self.reset()
                return VADSegmentEvent(audio_16k=audio, is_final=True, duration_ms=dur_ms), rms
            self.reset()
            return None, rms

        # Emit periodic partial snapshot while user/interviewer is still speaking
        if self.frames_since_partial >= self.partial_frames and total_frames >= self.min_speech_frames:
            self.frames_since_partial = 0
            audio = np.concatenate(self.active_frames).astype(np.float32)
            dur_ms = int(len(audio) / self.sample_rate * 1000)
            return VADSegmentEvent(audio_16k=audio, is_final=False, duration_ms=dur_ms), rms

        return None, rms
