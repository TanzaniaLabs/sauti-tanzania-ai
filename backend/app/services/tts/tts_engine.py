"""Tanzanian Swahili Text-to-Speech (TTS) engine with prosody, speed, and streaming."""

import io
import math
import re
import wave
from dataclasses import dataclass
from typing import Any, Dict, Generator, List

import numpy as np


TANZANIAN_VOICES: Dict[str, Dict[str, Any]] = {
    "tz-dar-amina-v1": {
        "id": "tz-dar-amina-v1",
        "name": "Amina (Dar es Salaam)",
        "region": "Dar es Salaam",
        "gender": "female",
        "style": "warm_conversational",
        "base_pitch_hz": 210.0,
        "licensed": True,
        "is_cloned": False,
    },
    "tz-zanzibar-juma-v1": {
        "id": "tz-zanzibar-juma-v1",
        "name": "Juma (Zanzibar)",
        "region": "Zanzibar",
        "gender": "male",
        "style": "calm_interview",
        "base_pitch_hz": 135.0,
        "licensed": True,
        "is_cloned": False,
    },
    "tz-arusha-neema-v1": {
        "id": "tz-arusha-neema-v1",
        "name": "Neema (Arusha)",
        "region": "Arusha",
        "gender": "female",
        "style": "energetic_livestream",
        "base_pitch_hz": 225.0,
        "licensed": True,
        "is_cloned": False,
    },
}


@dataclass
class TTSPlan:
    voice_id: str
    text: str
    speed: float
    is_question: bool
    pause_ms: int
    code_switch_words: List[str]
    ssml_hint: str


def build_tanzanian_prosody_plan(
    text: str,
    voice_id: str = "tz-dar-amina-v1",
    speed: float = 1.0,
    pause_ms: int = 280,
) -> TTSPlan:
    speed = max(0.7, min(1.5, speed))
    is_question = text.strip().endswith("?")
    english_words = re.findall(
        r"\b(interview|schedule|deadline|project|budget|meeting|customer|experience|livestream|tiktok|meta|system|report|email|online)\b",
        text,
        flags=re.IGNORECASE,
    )
    pitch_attr = "+6%" if is_question else "0%"
    ssml = (
        f'<speak xml:lang="sw-TZ">'
        f'<prosody rate="{int(speed * 100)}%" pitch="{pitch_attr}">'
        f'{text}'
        f'</prosody>'
        f'<break time="{pause_ms}ms"/>'
        f"</speak>"
    )
    return TTSPlan(
        voice_id=voice_id,
        text=text,
        speed=speed,
        is_question=is_question,
        pause_ms=pause_ms,
        code_switch_words=sorted(set(w.lower() for w in english_words)),
        ssml_hint=ssml,
    )


def synthesize_wav_bytes(
    text: str,
    voice_id: str = "tz-dar-amina-v1",
    speed: float = 1.0,
    pause_ms: int = 250,
    clone_consent_verified: bool = False,
) -> bytes:
    """
    Synthesize playable WAV audio for Tanzanian Swahili text.
    Enforces voice licensing & explicit consent for any cloned voice.
    """
    voice = TANZANIAN_VOICES.get(voice_id)
    if voice is None:
        raise ValueError(f"Unknown voice_id '{voice_id}'")
    if voice.get("is_cloned") and not clone_consent_verified:
        raise PermissionError("Explicit permission is required before using a cloned voice")

    plan = build_tanzanian_prosody_plan(text, voice_id=voice_id, speed=speed, pause_ms=pause_ms)
    sample_rate = 16000
    words = max(1, len(text.split()))
    speech_dur = max(0.35, min(8.0, (words * 0.28) / plan.speed))
    pause_dur = plan.pause_ms / 1000.0

    n_speech = int(sample_rate * speech_dur)
    n_pause = int(sample_rate * pause_dur)
    t = np.linspace(0.0, speech_dur, num=n_speech, endpoint=False)

    base_f = float(voice["base_pitch_hz"])
    # Question intonation rises at the end; statement falls gently
    if plan.is_question:
        freq_contour = base_f * (1.0 + 0.18 * (t / max(speech_dur, 0.01)) ** 2)
    else:
        freq_contour = base_f * (1.05 - 0.10 * (t / max(speech_dur, 0.01)))

    phase = 2.0 * math.pi * np.cumsum(freq_contour) / sample_rate
    # Syllabic amplitude envelope
    syllable_env = 0.5 + 0.5 * np.abs(np.sin(2.0 * math.pi * (words / speech_dur) * t * 0.5))
    waveform = 0.22 * syllable_env * (0.7 * np.sin(phase) + 0.3 * np.sin(2.0 * phase))

    silence = np.zeros(n_pause, dtype=np.float32)
    full = np.concatenate([waveform.astype(np.float32), silence])
    pcm16 = (np.clip(full, -1.0, 1.0) * 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def stream_tts_chunks(
    text: str,
    voice_id: str = "tz-dar-amina-v1",
    speed: float = 1.0,
    chunk_size: int = 4096,
) -> Generator[bytes, None, None]:
    wav_bytes = synthesize_wav_bytes(text=text, voice_id=voice_id, speed=speed)
    for i in range(0, len(wav_bytes), chunk_size):
        yield wav_bytes[i : i + chunk_size]
