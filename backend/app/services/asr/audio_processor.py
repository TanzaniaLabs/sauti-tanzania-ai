"""Audio normalization, format conversion, and VAD/silence separation."""

import io
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np


SUPPORTED_FORMATS = {"wav", "mp3", "ogg", "m4a", "webm", "flac", "pcm"}
TARGET_SAMPLE_RATE = 16000


@dataclass
class SpeechSegment:
    start_sec: float
    end_sec: float
    rms_energy: float
    is_speech: bool


@dataclass
class ProcessedAudio:
    samples: np.ndarray
    sample_rate: int
    duration_seconds: float
    speech_segments: List[SpeechSegment]
    noise_floor_rms: float
    snr_db: float
    speaking_speed_estimate: str


def _parse_wav_bytes(data: bytes) -> Tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth}")

    if channels > 1:
        arr = arr.reshape(-1, channels).mean(axis=1)
    return arr, framerate


def _resample_linear(samples: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    if src_rate == dst_rate or len(samples) == 0:
        return samples
    duration = len(samples) / float(src_rate)
    target_len = max(1, int(round(duration * dst_rate)))
    x_old = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def normalize_audio_bytes(data: bytes, file_ext: str = "wav") -> Tuple[np.ndarray, int]:
    """Convert supported audio formats into 16kHz mono float32 normalized samples."""
    ext = file_ext.lower().lstrip(".")
    if ext not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported audio format '{ext}'. Supported: {sorted(SUPPORTED_FORMATS)}")

    if ext == "pcm":
        arr = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        return arr, TARGET_SAMPLE_RATE

    if ext == "wav":
        arr, sr = _parse_wav_bytes(data)
        return _resample_linear(arr, sr, TARGET_SAMPLE_RATE), TARGET_SAMPLE_RATE

    # For MP3/OGG/M4A/WebM/FLAC: use ffmpeg if available, else raise clear error
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        with tempfile.NamedTemporaryFile(suffix=f".{ext}") as src, tempfile.NamedTemporaryFile(
            suffix=".wav"
        ) as dst:
            src.write(data)
            src.flush()
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    src.name,
                    "-ac",
                    "1",
                    "-ar",
                    str(TARGET_SAMPLE_RATE),
                    dst.name,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            wav_bytes = dst.read()
        return _parse_wav_bytes(wav_bytes)

    # Fallback: if caller passed raw WAV bytes with another extension
    try:
        arr, sr = _parse_wav_bytes(data)
        return _resample_linear(arr, sr, TARGET_SAMPLE_RATE), TARGET_SAMPLE_RATE
    except Exception as exc:
        raise RuntimeError(
            f"ffmpeg is required to decode '.{ext}' audio when not in WAV/PCM format"
        ) from exc


def detect_speech_segments(
    samples: np.ndarray,
    sample_rate: int = TARGET_SAMPLE_RATE,
    frame_ms: int = 30,
    silence_threshold: float = 0.015,
) -> ProcessedAudio:
    """Separate speech from silence and estimate SNR and speaking speed."""
    if len(samples) == 0:
        return ProcessedAudio(
            samples=samples,
            sample_rate=sample_rate,
            duration_seconds=0.0,
            speech_segments=[],
            noise_floor_rms=0.0,
            snr_db=0.0,
            speaking_speed_estimate="unknown",
        )

    # Peak normalize gently without amplifying pure silence
    peak = float(np.max(np.abs(samples)))
    if peak > 1e-4:
        samples = (samples / peak).astype(np.float32) * 0.9

    frame_len = max(1, int(sample_rate * frame_ms / 1000))
    n_frames = math.ceil(len(samples) / frame_len)
    frame_rms: List[float] = []
    for i in range(n_frames):
        chunk = samples[i * frame_len : (i + 1) * frame_len]
        rms = float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0.0
        frame_rms.append(rms)

    sorted_rms = sorted(frame_rms)
    noise_floor = float(np.mean(sorted_rms[: max(1, len(sorted_rms) // 5)]))
    adaptive_thresh = max(silence_threshold, noise_floor * 2.2)

    segments: List[SpeechSegment] = []
    in_speech = False
    seg_start = 0
    seg_energies: List[float] = []

    for idx, rms in enumerate(frame_rms):
        is_sp = rms >= adaptive_thresh
        if is_sp and not in_speech:
            in_speech = True
            seg_start = idx
            seg_energies = [rms]
        elif is_sp and in_speech:
            seg_energies.append(rms)
        elif not is_sp and in_speech:
            in_speech = False
            segments.append(
                SpeechSegment(
                    start_sec=round(seg_start * frame_ms / 1000.0, 3),
                    end_sec=round(idx * frame_ms / 1000.0, 3),
                    rms_energy=round(float(np.mean(seg_energies)), 4),
                    is_speech=True,
                )
            )
    if in_speech:
        segments.append(
            SpeechSegment(
                start_sec=round(seg_start * frame_ms / 1000.0, 3),
                end_sec=round(len(samples) / float(sample_rate), 3),
                rms_energy=round(float(np.mean(seg_energies)), 4),
                is_speech=True,
            )
        )

    speech_rms = (
        float(np.mean([s.rms_energy for s in segments])) if segments else noise_floor
    )
    snr_db = 20.0 * math.log10(max(speech_rms, 1e-6) / max(noise_floor, 1e-6))

    # Heuristic speaking speed estimate from energy modulation rate
    transitions = sum(
        1
        for i in range(1, len(frame_rms))
        if (frame_rms[i] >= adaptive_thresh) != (frame_rms[i - 1] >= adaptive_thresh)
    )
    duration = len(samples) / float(sample_rate)
    mod_rate = transitions / max(duration, 0.1)
    if mod_rate > 6.5:
        speed = "fast"
    elif mod_rate < 2.2:
        speed = "slow"
    else:
        speed = "normal"

    return ProcessedAudio(
        samples=samples,
        sample_rate=sample_rate,
        duration_seconds=round(duration, 3),
        speech_segments=segments,
        noise_floor_rms=round(noise_floor, 5),
        snr_db=round(snr_db, 2),
        speaking_speed_estimate=speed,
    )
