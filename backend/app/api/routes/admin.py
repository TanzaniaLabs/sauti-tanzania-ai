"""Administrator Dashboard & Analytics routes (Phase 9)."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_manager
from app.core.database import get_db
from app.core.security import UserRole, require_roles
from app.models.domain import (
    ASRModelVersion,
    AudioDatasetItem,
    AuditLog,
    ConversationSession,
    ConversationTurn,
    InterviewSession,
    TrainingExperiment,
    User,
)

router = APIRouter(prefix="/api/admin", tags=["Admin Dashboard"])


@router.get("/dashboard")
async def get_admin_dashboard(
    current_user: User = Depends(
        require_roles(
            UserRole.SUPER_ADMIN,
            UserRole.DATASET_MANAGER,
            UserRole.TRANSCRIPTION_REVIEWER,
            UserRole.INTERVIEW_ADMIN,
        )
    ),
    db: AsyncSession = Depends(get_db),
):
    total_users = (await db.execute(select(func.count(User.id)))).scalar_one()
    total_conversations = (
        await db.execute(select(func.count(ConversationSession.id)))
    ).scalar_one()
    total_interviews = (
        await db.execute(select(func.count(InterviewSession.id)))
    ).scalar_one()
    total_audio = (
        await db.execute(select(func.count(AudioDatasetItem.id)))
    ).scalar_one()
    total_duration = (
        await db.execute(select(func.coalesce(func.sum(AudioDatasetItem.duration_seconds), 0.0)))
    ).scalar_one()

    approved_audio = (
        await db.execute(
            select(func.count(AudioDatasetItem.id)).where(
                AudioDatasetItem.reviewer_status == "approved"
            )
        )
    ).scalar_one()
    pending_audio = (
        await db.execute(
            select(func.count(AudioDatasetItem.id)).where(
                AudioDatasetItem.reviewer_status == "pending"
            )
        )
    ).scalar_one()

    models_res = await db.execute(
        select(ASRModelVersion).order_by(ASRModelVersion.created_at.desc()).limit(5)
    )
    models = models_res.scalars().all()
    best_wer = min((m.wer for m in models), default=None)

    exps_res = await db.execute(
        select(TrainingExperiment).order_by(TrainingExperiment.started_at.desc()).limit(3)
    )
    exps = exps_res.scalars().all()

    total_turns = (await db.execute(select(func.count(ConversationTurn.id)))).scalar_one()
    api_events = (await db.execute(select(func.count(AuditLog.id)))).scalar_one()
    cache_health = await cache_manager.health()

    return {
        "total_users": total_users,
        "total_conversations": total_conversations,
        "total_interview_sessions": total_interviews,
        "total_audio_recordings": total_audio,
        "dataset_size_seconds": round(float(total_duration), 2),
        "asr_accuracy": round(1.0 - best_wer, 4) if best_wer is not None else None,
        "model_versions": [
            {
                "id": m.id,
                "name": m.name,
                "version": m.version,
                "status": m.status,
                "wer": m.wer,
            }
            for m in models
        ],
        "training_status": [
            {"id": e.id, "name": e.name, "status": e.status, "wer": e.wer}
            for e in exps
        ],
        "dataset_approval_status": {
            "approved": approved_audio,
            "pending": pending_audio,
            "other": max(0, total_audio - approved_audio - pending_audio),
        },
        "system_health": {
            "database": "ok",
            "cache": cache_health,
            "status": "healthy",
        },
        "api_usage": {"audit_events_recorded": api_events},
        "conversation_analytics": {"total_turns": total_turns},
    }
