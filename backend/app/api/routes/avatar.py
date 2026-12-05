"""API routes for local MuseTalk neural talking-head generation and status."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.services.avatar.musetalk_engine import GENERATED_VIDEOS_DIR, musetalk_engine

router = APIRouter(prefix="/api/avatar/musetalk", tags=["avatar-musetalk"])


class MuseTalkTextRequest(BaseModel):
    text: str
    character_style: str = "corporate"
    avatar_bg: str = "wine"
    voice: str = "sw-TZ-RehemaNeural"
    fps: int = 25


@router.get("/status")
async def get_musetalk_status():
    return musetalk_engine.get_status()


@router.post("/download-weights")
async def download_musetalk_weights(background_tasks: BackgroundTasks, sync: bool = False):
    if sync:
        try:
            return musetalk_engine.download_weights()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
    background_tasks.add_task(musetalk_engine.download_weights)
    return {"ok": True, "started": True, "status": musetalk_engine.get_status()}


@router.post("/generate")
async def generate_musetalk_from_text(req: MuseTalkTextRequest):
    status = musetalk_engine.get_status()
    if not status["ready"]:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "MuseTalk local weights are not downloaded yet. Using real-time canvas fallback.",
                "status": status,
            },
        )
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")

    key = hashlib.sha256(f"{req.voice}:{req.text.strip()}".encode()).hexdigest()[:16]
    wav_path = GENERATED_VIDEOS_DIR / f"tts_{key}.wav"
    if not wav_path.exists():
        await musetalk_engine.synthesize_speech_audio(req.text.strip(), wav_path, voice=req.voice)

    mp4_path = musetalk_engine.generate_talking_video(
        audio_path=wav_path,
        character_style=req.character_style,
        avatar_bg=req.avatar_bg,
        fps=req.fps,
    )
    return {
        "ok": True,
        "video_url": f"/api/avatar/musetalk/video/{mp4_path.name}",
        "filename": mp4_path.name,
        "device": status["device"],
        "model_version": status["model_version"],
    }


@router.post("/generate-audio")
async def generate_musetalk_from_audio(
    audio: UploadFile = File(...),
    character_style: str = Form("corporate"),
    avatar_bg: str = Form("wine"),
    fps: int = Form(25),
):
    status = musetalk_engine.get_status()
    if not status["ready"]:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "MuseTalk local weights are not downloaded yet.",
                "status": status,
            },
        )

    raw = await audio.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded audio is empty.")

    suffix = Path(audio.filename or "input.wav").suffix or ".wav"
    key = hashlib.sha256(raw).hexdigest()[:16]
    audio_path = GENERATED_VIDEOS_DIR / f"upload_{key}{suffix}"
    audio_path.write_bytes(raw)

    mp4_path = musetalk_engine.generate_talking_video(
        audio_path=audio_path,
        character_style=character_style,
        avatar_bg=avatar_bg,
        fps=fps,
    )
    return {
        "ok": True,
        "video_url": f"/api/avatar/musetalk/video/{mp4_path.name}",
        "filename": mp4_path.name,
        "device": status["device"],
        "model_version": status["model_version"],
    }


@router.get("/video/{filename}")
async def serve_generated_video(filename: str):
    safe_name = Path(filename).name
    target = GENERATED_VIDEOS_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Generated video not found")
    return FileResponse(str(target), media_type="video/mp4")
