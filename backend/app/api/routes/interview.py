"""AI Interview Engine & Multi-Format Reporting routes."""

import base64
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.domain import InterviewConfig, InterviewSession, User
from app.services.conversation.engine import infer_emotion_and_cues
from app.services.interview.engine import DEFAULT_TZ_OPENING, process_interview_turn
from app.services.reporting.exporter import (
    build_report_payload,
    export_report_csv,
    export_report_excel,
    export_report_json,
    export_report_pdf,
)
from app.services.tts.tts_engine import synthesize_wav_bytes

router = APIRouter(prefix="/api/interviews", tags=["AI Interviews & Reports"])


class CreateInterviewConfigRequest(BaseModel):
    title: str
    interview_type: str = "employment"
    language: str = "sw-TZ"
    objectives: str = ""
    questions: List[Dict[str, Any]]
    duration_minutes: int = 20
    follow_up_rules: Dict[str, Any] = {"min_words": 6}
    required_info: List[str] = []
    completion_criteria: str = "All required questions answered"


class StartInterviewRequest(BaseModel):
    config_id: str
    participant_id: str = "participant-001"


class InterviewTurnRequest(BaseModel):
    participant_text: str
    voice_id: str = "tz-dar-amina-v1"
    include_tts_audio: bool = False


@router.post("/configs")
async def create_interview_config(
    payload: CreateInterviewConfigRequest,
    current_user: User = Depends(require_roles(UserRole.INTERVIEW_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    cfg = InterviewConfig(
        title=payload.title,
        interview_type=payload.interview_type,
        language=payload.language,
        objectives=payload.objectives,
        questions_json=payload.questions,
        duration_minutes=payload.duration_minutes,
        follow_up_rules_json=payload.follow_up_rules,
        required_info_json=payload.required_info,
        completion_criteria=payload.completion_criteria,
        created_by=current_user.id,
    )
    db.add(cfg)
    await db.commit()
    await db.refresh(cfg)
    return {
        "id": cfg.id,
        "title": cfg.title,
        "interview_type": cfg.interview_type,
        "language": cfg.language,
        "questions_count": len(cfg.questions_json),
    }


@router.get("/configs")
async def list_interview_configs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(InterviewConfig).order_by(InterviewConfig.created_at.desc()))
    cfgs = res.scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "interview_type": c.interview_type,
            "language": c.language,
            "duration_minutes": c.duration_minutes,
            "questions": c.questions_json,
            "objectives": c.objectives,
        }
        for c in cfgs
    ]


@router.post("/sessions")
async def start_interview_session(
    payload: StartInterviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(InterviewConfig).where(InterviewConfig.id == payload.config_id)
    )
    cfg = res.scalar_one_or_none()
    if not cfg:
        raise HTTPException(status_code=404, detail="Interview configuration not found")

    session = InterviewSession(
        config_id=cfg.id,
        participant_id=payload.participant_id,
        consent_granted=False,
        status="awaiting_consent",
        current_question_index=0,
        answers_json=[],
        unanswered_questions_json=[],
        summary_json={},
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {
        "session_id": session.id,
        "status": session.status,
        "opening_message": DEFAULT_TZ_OPENING,
    }


@router.post("/sessions/{session_id}/turn")
async def submit_interview_turn(
    session_id: str,
    payload: InterviewTurnRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(InterviewSession).where(InterviewSession.id == session_id))
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")

    cfg_res = await db.execute(
        select(InterviewConfig).where(InterviewConfig.id == session.config_id)
    )
    cfg = cfg_res.scalar_one()

    result = process_interview_turn(
        session_state={
            "status": session.status,
            "consent_granted": session.consent_granted,
            "current_question_index": session.current_question_index,
            "answers_json": session.answers_json,
        },
        config={
            "title": cfg.title,
            "interview_type": cfg.interview_type,
            "questions_json": cfg.questions_json,
            "follow_up_rules_json": cfg.follow_up_rules_json,
        },
        participant_text=payload.participant_text,
    )

    session.status = result["status"]
    session.consent_granted = result["consent_granted"]
    session.current_question_index = result["current_question_index"]
    session.answers_json = result["answers_json"]
    session.unanswered_questions_json = result["unanswered_questions_json"]
    session.summary_json = result["summary_json"]
    if session.status == "completed":
        session.completed_at = datetime.now(timezone.utc)
        created_at = (
            session.created_at.replace(tzinfo=timezone.utc)
            if session.created_at.tzinfo is None
            else session.created_at
        )
        session.duration_seconds = round(
            (session.completed_at - created_at).total_seconds(), 2
        )

    await db.commit()
    facial = infer_emotion_and_cues(payload.participant_text, result["ai_message"], False)
    audio_b64 = None
    if payload.include_tts_audio:
        wav = synthesize_wav_bytes(result["ai_message"], voice_id=payload.voice_id)
        audio_b64 = base64.b64encode(wav).decode("ascii")

    return {
        "session_id": session.id,
        "ai_message": result["ai_message"],
        "status": session.status,
        "consent_granted": session.consent_granted,
        "current_question_index": session.current_question_index,
        "summary": session.summary_json,
        "emotion": facial["emotion"],
        "facial_cues": facial,
        "tts_audio_base64": audio_b64,
    }


@router.get("/sessions/{session_id}/report")
async def get_interview_report(
    session_id: str,
    format: str = "json",
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(InterviewSession).where(InterviewSession.id == session_id))
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")

    cfg_res = await db.execute(
        select(InterviewConfig).where(InterviewConfig.id == session.config_id)
    )
    cfg = cfg_res.scalar_one()

    report = build_report_payload(
        session_data={
            "id": session.id,
            "participant_id": session.participant_id,
            "status": session.status,
            "duration_seconds": session.duration_seconds,
            "answers_json": session.answers_json,
            "unanswered_questions_json": session.unanswered_questions_json,
            "summary_json": session.summary_json,
            "human_review_status": session.human_review_status,
        },
        config_data={
            "title": cfg.title,
            "interview_type": cfg.interview_type,
            "language": cfg.language,
        },
    )

    fmt = format.lower()
    if fmt == "json":
        return Response(content=export_report_json(report), media_type="application/json")
    if fmt == "csv":
        return Response(
            content=export_report_csv(report),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="report_{session_id}.csv"'},
        )
    if fmt in {"xlsx", "excel"}:
        return Response(
            content=export_report_excel(report),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="report_{session_id}.xlsx"'},
        )
    if fmt == "pdf":
        return Response(
            content=export_report_pdf(report),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="report_{session_id}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported export format. Use json, csv, excel, or pdf.")
