"""ASR Fine-Tuning Pipeline, Experiment Tracking, and Model Promotion Gate routes."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import write_audit_log
from app.core.database import get_db
from app.core.security import UserRole, get_client_ip, require_roles
from app.models.domain import (
    ASRModelVersion,
    AudioDatasetItem,
    TrainingExperiment,
    User,
)
from app.services.training.pipeline import run_whisper_finetune_pipeline

router = APIRouter(prefix="/api/training", tags=["Training & Models"])


class StartExperimentRequest(BaseModel):
    name: str
    dataset_version: str = "v1.0.0"
    base_model: str = "openai/whisper-small"
    epochs: int = 3
    learning_rate: float = 1e-5


@router.post("/experiments")
async def start_training_experiment(
    payload: StartExperimentRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.DATASET_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AudioDatasetItem).where(
            AudioDatasetItem.dataset_version == payload.dataset_version
        )
    )
    items = res.scalars().all()
    if not items:
        raise HTTPException(
            status_code=404,
            detail=f"No dataset items found for version '{payload.dataset_version}'",
        )

    item_dicts = [
        {
            "audio_id": i.audio_id,
            "speaker_id": i.speaker_id,
            "speaker_group": i.speaker_group,
            "region": i.region,
            "recording_environment": i.recording_environment,
            "duration_seconds": i.duration_seconds,
            "transcript": i.transcript,
            "corrected_transcript": i.corrected_transcript,
            "code_switching_tags": i.code_switching_tags,
            "quality_flag": i.quality_flag,
            "reviewer_status": i.reviewer_status,
            "consent_status": i.consent_status,
        }
        for i in items
    ]

    result = run_whisper_finetune_pipeline(
        dataset_items=item_dicts,
        base_model=payload.base_model,
        epochs=payload.epochs,
        learning_rate=payload.learning_rate,
    )

    exp = TrainingExperiment(
        name=payload.name,
        dataset_version=payload.dataset_version,
        base_model=payload.base_model,
        status=result["status"],
        epochs=payload.epochs,
        learning_rate=payload.learning_rate,
        wer=result["metrics"]["wer"],
        cer=result["metrics"]["cer"],
        metrics_json=result,
        checkpoint_path=result["checkpoint_path"],
        completed_at=datetime.now(timezone.utc),
    )
    db.add(exp)

    candidate_model = ASRModelVersion(
        name=payload.name,
        base_architecture=payload.base_model,
        version=f"{payload.dataset_version}-{exp.id[:6]}",
        status="evaluated",  # Never auto-promoted to production
        wer=result["metrics"]["wer"],
        cer=result["metrics"]["cer"],
        metrics_by_region=result["metrics"]["accuracy_by_region"],
        metrics_by_env=result["metrics"]["accuracy_by_environment"],
        metrics_code_switch=result["metrics"]["accuracy_code_switched"],
        metrics_by_speaker_group=result["metrics"]["accuracy_by_speaker_group"],
    )
    db.add(candidate_model)
    await write_audit_log(
        db,
        current_user.id,
        "training.experiment_completed",
        "training_experiment",
        exp.id,
        {"wer": exp.wer, "cer": exp.cer},
        get_client_ip(request),
    )
    await db.commit()
    return {
        "experiment_id": exp.id,
        "model_version_id": candidate_model.id,
        "model_status": candidate_model.status,
        "result": result,
    }


@router.get("/experiments")
async def list_experiments(
    current_user: User = Depends(require_roles(UserRole.DATASET_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(TrainingExperiment).order_by(TrainingExperiment.started_at.desc())
    )
    exps = res.scalars().all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "dataset_version": e.dataset_version,
            "base_model": e.base_model,
            "status": e.status,
            "wer": e.wer,
            "cer": e.cer,
            "checkpoint_path": e.checkpoint_path,
            "started_at": e.started_at.isoformat(),
        }
        for e in exps
    ]


@router.get("/models")
async def list_model_versions(
    current_user: User = Depends(require_roles(UserRole.DATASET_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ASRModelVersion).order_by(ASRModelVersion.created_at.desc())
    )
    models = res.scalars().all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "base_architecture": m.base_architecture,
            "version": m.version,
            "status": m.status,
            "wer": m.wer,
            "cer": m.cer,
            "metrics_by_region": m.metrics_by_region,
            "metrics_by_env": m.metrics_by_env,
            "metrics_code_switch": m.metrics_code_switch,
            "metrics_by_speaker_group": m.metrics_by_speaker_group,
            "approved_by": m.approved_by,
        }
        for m in models
    ]


@router.post("/models/{model_id}/promote")
async def promote_model_to_production(
    model_id: str,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Manual evaluation & approval gate before promoting any model to production."""
    res = await db.execute(select(ASRModelVersion).where(ASRModelVersion.id == model_id))
    model = res.scalar_one_or_none()
    if not model:
        raise HTTPException(status_code=404, detail="Model version not found")
    if model.status not in {"evaluated", "approved"}:
        raise HTTPException(
            status_code=400,
            detail="Model must be evaluated before production promotion",
        )

    # Demote previous production model
    prev_res = await db.execute(
        select(ASRModelVersion).where(ASRModelVersion.status == "production")
    )
    for prev in prev_res.scalars().all():
        prev.status = "archived"

    model.status = "production"
    model.approved_by = current_user.id
    model.approved_at = datetime.now(timezone.utc)
    await write_audit_log(
        db,
        current_user.id,
        "model.promoted_to_production",
        "asr_model_version",
        model.id,
        {"version": model.version, "wer": model.wer},
        get_client_ip(request),
    )
    await db.commit()
    return {"status": "production", "model_id": model.id, "version": model.version}
