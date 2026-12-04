"""Conversational Intelligence & Tanzanian Swahili TTS endpoints."""

import base64
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.domain import ConversationSession, ConversationTurn, TTSEvaluation, User
from app.services.conversation.engine import generate_conversational_reply
from app.services.tts.tts_engine import (
    TANZANIAN_VOICES,
    stream_tts_chunks,
    synthesize_wav_bytes,
)

router = APIRouter(prefix="/api/conversation", tags=["Conversation & TTS"])


class CreateSessionRequest(BaseModel):
    title: str = "Mazungumzo ya Kiswahili"
    language_preference: str = "sw-TZ"  # sw-TZ | en | sw-en
    channel: str = "web"  # web | livestream_tiktok | livestream_meta | interview | telephone
    is_recording: bool = False


class SendMessageRequest(BaseModel):
    text: str
    voice_id: str = "tz-dar-amina-v1"
    include_tts_audio: bool = False


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "tz-dar-amina-v1"
    speed: float = 1.0
    pause_ms: int = 250
    clone_consent_verified: bool = False


class TTSEvalRequest(BaseModel):
    voice_id: str
    dialect_authenticity_score: int
    clarity_score: int
    prosody_score: int
    code_switch_score: int
    notes: str = ""


@router.post("/sessions")
async def create_conversation_session(
    payload: CreateSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = ConversationSession(
        user_id=current_user.id,
        title=payload.title,
        language_preference=payload.language_preference,
        channel=payload.channel,
        is_recording=payload.is_recording,
        context_json={},
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {
        "id": session.id,
        "title": session.title,
        "language_preference": session.language_preference,
        "channel": session.channel,
        "is_recording": session.is_recording,
    }


@router.post("/sessions/{session_id}/message")
async def send_conversation_message(
    session_id: str,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ConversationSession).where(ConversationSession.id == session_id)
    )
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Conversation session not found")

    turns_res = await db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.session_id == session_id)
        .order_by(ConversationTurn.created_at.asc())
    )
    history = [
        {"role": "user" if t.speaker == "user" else "assistant", "content": t.text}
        for t in turns_res.scalars().all()
    ]

    user_turn = ConversationTurn(
        session_id=session_id,
        speaker="user",
        text=payload.text,
        language_detected=session.language_preference,
    )
    db.add(user_turn)

    ai_out = await generate_conversational_reply(
        user_text=payload.text,
        language_preference=session.language_preference,
        session_context=session.context_json,
        history=history,
    )
    session.context_json = ai_out["updated_context"]

    assistant_turn = ConversationTurn(
        session_id=session_id,
        speaker="assistant",
        text=ai_out["reply"],
        language_detected=ai_out["language"],
    )
    db.add(assistant_turn)
    await db.commit()

    audio_b64: Optional[str] = None
    if payload.include_tts_audio:
        wav = synthesize_wav_bytes(ai_out["reply"], voice_id=payload.voice_id)
        audio_b64 = base64.b64encode(wav).decode("ascii")

    return {
        "session_id": session_id,
        "reply": ai_out["reply"],
        "language": ai_out["language"],
        "needs_clarification": ai_out["needs_clarification"],
        "context": session.context_json,
        "audio_base64": audio_b64,
    }


@router.get("/sessions/{session_id}/history")
async def get_conversation_history(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.session_id == session_id)
        .order_by(ConversationTurn.created_at.asc())
    )
    turns = res.scalars().all()
    return [
        {
            "id": t.id,
            "speaker": t.speaker,
            "text": t.text,
            "language_detected": t.language_detected,
            "asr_confidence": t.asr_confidence,
            "was_interrupted": t.was_interrupted,
            "created_at": t.created_at.isoformat(),
        }
        for t in turns
    ]


@router.get("/tts/voices")
async def list_tts_voices():
    return {"voices": list(TANZANIAN_VOICES.values())}


@router.post("/tts/synthesize")
async def tts_synthesize(
    payload: TTSRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        wav = synthesize_wav_bytes(
            text=payload.text,
            voice_id=payload.voice_id,
            speed=payload.speed,
            pause_ms=payload.pause_ms,
            clone_consent_verified=payload.clone_consent_verified,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return Response(content=wav, media_type="audio/wav")


@router.post("/tts/stream")
async def tts_stream(
    payload: TTSRequest,
    current_user: User = Depends(get_current_user),
):
    return StreamingResponse(
        stream_tts_chunks(payload.text, voice_id=payload.voice_id, speed=payload.speed),
        media_type="audio/wav",
    )


@router.post("/tts/evaluate")
async def submit_tts_evaluation(
    payload: TTSEvalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ev = TTSEvaluation(
        voice_id=payload.voice_id,
        evaluator_id=current_user.id,
        dialect_authenticity_score=payload.dialect_authenticity_score,
        clarity_score=payload.clarity_score,
        prosody_score=payload.prosody_score,
        code_switch_score=payload.code_switch_score,
        notes=payload.notes,
    )
    db.add(ev)
    await db.commit()
    return {"status": "recorded", "evaluation_id": ev.id}
