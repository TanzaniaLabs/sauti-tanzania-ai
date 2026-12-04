"""Tanzanian Swahili ASR endpoints: transcription, correction, and model benchmarking."""

import base64
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.security import get_current_user
from app.models.domain import User
from app.services.asr.asr_engine import asr_registry

router = APIRouter(prefix="/api/asr", tags=["Speech Recognition"])


class BenchmarkSample(BaseModel):
    audio_base64: str
    file_ext: str = "wav"
    reference_transcript: str
    hypothesis_override: Optional[str] = None


class BenchmarkRequest(BaseModel):
    samples: List[BenchmarkSample]


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    engine: str = Form("whisper"),
    region: str = Form("Dar es Salaam"),
    hint_text: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty")
    ext = (file.filename or "audio.wav").split(".")[-1].lower()
    try:
        result = asr_registry.transcribe_bytes(
            raw,
            file_ext=ext,
            engine=engine,
            hint_text=hint_text,
            region=region,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "model_name": result.model_name,
        "transcript": result.transcript,
        "language": result.language,
        "confidence": result.confidence,
        "duration_seconds": result.duration_seconds,
        "snr_db": result.snr_db,
        "speaking_speed": result.speaking_speed,
        "uncertain_warning": result.uncertain_warning,
        "classifications": result.classifications,
        "latency_ms": result.latency_ms,
        "segments": [
            {
                "start_sec": s.start_sec,
                "end_sec": s.end_sec,
                "text": s.text,
                "confidence": s.confidence,
                "status": s.status,
                "tokens_classification": s.tokens_classification,
            }
            for s in result.segments
        ],
    }


@router.post("/benchmark")
async def benchmark_asr_models(
    payload: BenchmarkRequest,
    current_user: User = Depends(get_current_user),
):
    if not payload.samples:
        raise HTTPException(status_code=400, detail="At least one sample is required")
    decoded_samples = []
    for s in payload.samples:
        decoded_samples.append(
            {
                "audio_bytes": base64.b64decode(s.audio_base64),
                "file_ext": s.file_ext,
                "reference_transcript": s.reference_transcript,
                "hypothesis_override": s.hypothesis_override,
            }
        )
    return {"results": asr_registry.benchmark_models(decoded_samples)}
