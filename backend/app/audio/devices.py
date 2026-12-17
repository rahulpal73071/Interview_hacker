"""Windows WASAPI loopback and microphone device discovery via PyAudioWPatch."""

from __future__ import annotations

import logging

import pyaudiowpatch as pyaudio

from app.models.schemas import AudioDeviceInfo

logger = logging.getLogger(__name__)


def list_audio_devices() -> list[AudioDeviceInfo]:
    """Enumerate Windows WASAPI loopback outputs and microphone inputs."""
    devices: list[AudioDeviceInfo] = []
    p = pyaudio.PyAudio()
    try:
        try:
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            wasapi_index = wasapi_info.get("index")
            default_out_idx = wasapi_info.get("defaultOutputDevice", -1)
            default_in_idx = wasapi_info.get("defaultInputDevice", -1)
        except Exception as exc:
            logger.warning("WASAPI host API unavailable: %s", exc)
            wasapi_index = None
            default_out_idx = -1
            default_in_idx = -1

        default_out_name = ""
        if default_out_idx is not None and default_out_idx >= 0:
            try:
                default_out_name = p.get_device_info_by_index(default_out_idx).get("name", "")
            except Exception:
                pass

        # 1. WASAPI loopback devices (system / meeting audio)
        if wasapi_index is not None:
            try:
                for dev in p.get_loopback_device_info_generator():
                    name = str(dev.get("name", "System Loopback"))
                    is_def = bool(default_out_name and default_out_name in name)
                    devices.append(
                        AudioDeviceInfo(
                            index=int(dev["index"]),
                            name=name,
                            kind="loopback",
                            channels=max(1, int(dev.get("maxInputChannels", 2))),
                            sample_rate=int(dev.get("defaultSampleRate", 48000)),
                            is_default=is_def,
                        )
                    )
            except Exception as exc:
                logger.warning("Failed enumerating WASAPI loopback devices: %s", exc)

        # 2. Microphones (prefer WASAPI host API when available to avoid duplicates)
        seen_names: set[str] = set()
        for idx in range(p.get_device_count()):
            try:
                dev = p.get_device_info_by_index(idx)
            except Exception:
                continue
            if dev.get("isLoopbackDevice", False):
                continue
            if int(dev.get("maxInputChannels", 0)) <= 0:
                continue
            if wasapi_index is not None and dev.get("hostApi") != wasapi_index:
                continue
            name = str(dev.get("name", f"Microphone {idx}"))
            if name in seen_names:
                continue
            seen_names.add(name)
            devices.append(
                AudioDeviceInfo(
                    index=idx,
                    name=name,
                    kind="microphone",
                    channels=max(1, int(dev.get("maxInputChannels", 1))),
                    sample_rate=int(dev.get("defaultSampleRate", 48000)),
                    is_default=(idx == default_in_idx),
                )
            )
    finally:
        p.terminate()

    return devices
