"""Administrator-only Tanzanian Swahili Speech Dataset Management routes."""

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import write_audit_log
from app.core.database import get_db
from app.core.security import UserRole, get_client_ip, require_roles
from app.models.domain import AudioDatasetItem, User
from app.services.asr.asr_engine import asr_registry
from app.services.asr.tanzanian_lexicon import TANZANIAN_REGIONS
from app.services.storage import audio_storage

router = APIRouter(prefix="/api/dataset", tags=["Dataset Management"])


class DatasetReviewUpdate(BaseModel):
    corrected_transcript: Optional[str] = None
    region: Optional[str] = None
    dialect_variety: Optional[str] = None
    speaking_style: Optional[str] = None
    code_switching_tags: Optional[List[str]] = None
    quality_flag: Optional[str] = None  # "ok" | "poor"
    reviewer_status: Optional[str] = None  # "pending" | "approved" | "rejected" | "needs_correction"


@router.get("/regions")
async def list_tanzanian_regions():
    return {"regions": TANZANIAN_REGIONS}


@router.post("/items")
async def upload_dataset_item(
    request: Request,
    file: UploadFile = File(...),
    speaker_id: str = Form(...),
    region: str = Form("Dar es Salaam"),
    dialect_variety: str = Form("Standard Tanzanian Kiswahili"),
    speaking_style: str = Form("conversation"),
    recording_environment: str = Form("quiet_indoor"),
    transcript: str = Form(""),
    consent_status: str = Form("granted"),
    dataset_license: str = Form("CC-BY-4.0-TZ"),
    dataset_version: str = Form("v1.0.0"),
    speaker_group: str = Form("general_adult"),
    code_switching_tags: str = Form(""),
    current_user: User = Depends(
        require_roles(UserRole.DATASET_MANAGER, UserRole.TRANSCRIPTION_REVIEWER)
    ),
    db: AsyncSession = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Audio file cannot be empty")
    ext = (file.filename or "rec.wav").split(".")[-1].lower()
    asr_out = asr_registry.transcribe_bytes(
        raw, file_ext=ext, engine="whisper", hint_text=transcript or None, region=region
    )

    audio_id = f"TZ-{uuid.uuid4().hex[:10].upper()}"
    storage_key = f"dataset/{dataset_version}/{audio_id}.{ext}"
    audio_storage.save_encrypted(storage_key, raw)

    cs_tags = [t.strip() for t in code_switching_tags.split(",") if t.strip()]
    if not cs_tags and asr_out.classifications.get("english_code_switch"):
        cs_tags = asr_out.classifications["english_code_switch"]

    item = AudioDatasetItem(
        audio_id=audio_id,
        speaker_id=speaker_id,
        speaker_group=speaker_group,
        region=region,
        language=asr_out.language,
        dialect_variety=dialect_variety,
        speaking_style=speaking_style,
        recording_environment=recording_environment,
        duration_seconds=asr_out.duration_seconds,
        transcript=transcript or asr_out.transcript,
        code_switching_tags=cs_tags,
        quality_flag="poor" if asr_out.snr_db < 5.0 else "ok",
        reviewer_status="pending",
        consent_status=consent_status,
        dataset_license=dataset_license,
        dataset_version=dataset_version,
        storage_key=storage_key,
        asr_confidence=asr_out.confidence,
        uncertainty_flags=asr_out.classifications.get("uncertain_transcription", []),
    )
    db.add(item)
    await write_audit_log(
        db,
        current_user.id,
        "dataset.item_uploaded",
        "audio_dataset_item",
        audio_id,
        {"region": region, "consent_status": consent_status},
        get_client_ip(request),
    )
    await db.commit()
    await db.refresh(item)
    return {
        "id": item.id,
        "audio_id": item.audio_id,
        "speaker_id": item.speaker_id,
        "region": item.region,
        "duration_seconds": item.duration_seconds,
        "transcript": item.transcript,
        "reviewer_status": item.reviewer_status,
        "consent_status": item.consent_status,
        "quality_flag": item.quality_flag,
    }


@router.get("/items")
async def list_dataset_items(
    region: Optional[str] = None,
    reviewer_status: Optional[str] = None,
    dataset_version: Optional[str] = None,
    current_user: User = Depends(
        require_roles(UserRole.DATASET_MANAGER, UserRole.TRANSCRIPTION_REVIEWER)
    ),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AudioDatasetItem).order_by(AudioDatasetItem.created_at.desc())
    if region:
        stmt = stmt.where(AudioDatasetItem.region == region)
    if reviewer_status:
        stmt = stmt.where(AudioDatasetItem.reviewer_status == reviewer_status)
    if dataset_version:
        stmt = stmt.where(AudioDatasetItem.dataset_version == dataset_version)

    res = await db.execute(stmt)
    items = res.scalars().all()
    return [
        {
            "id": i.id,
            "audio_id": i.audio_id,
            "speaker_id": i.speaker_id,
            "speaker_group": i.speaker_group,
            "region": i.region,
            "language": i.language,
            "dialect_variety": i.dialect_variety,
            "speaking_style": i.speaking_style,
            "recording_environment": i.recording_environment,
            "duration_seconds": i.duration_seconds,
            "transcript": i.transcript,
            "corrected_transcript": i.corrected_transcript,
            "code_switching_tags": i.code_switching_tags,
            "quality_flag": i.quality_flag,
            "reviewer_status": i.reviewer_status,
            "consent_status": i.consent_status,
            "dataset_license": i.dataset_license,
            "dataset_version": i.dataset_version,
            "asr_confidence": i.asr_confidence,
            "recording_date": i.recording_date.isoformat(),
        }
        for i in items
    ]


@router.patch("/items/{item_id}")
async def review_dataset_item(
    item_id: str,
    payload: DatasetReviewUpdate,
    request: Request,
    current_user: User = Depends(
        require_roles(UserRole.DATASET_MANAGER, UserRole.TRANSCRIPTION_REVIEWER)
    ),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(AudioDatasetItem).where(AudioDatasetItem.id == item_id))
    item = res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Dataset item not found")

    for field_name, val in payload.model_dump(exclude_none=True).items():
        setattr(item, field_name, val)

    await write_audit_log(
        db,
        current_user.id,
        "dataset.item_reviewed",
        "audio_dataset_item",
        item.audio_id,
        payload.model_dump(exclude_none=True),
        get_client_ip(request),
    )
    await db.commit()
    return {"status": "updated", "audio_id": item.audio_id, "reviewer_status": item.reviewer_status}


@router.get("/export")
async def export_approved_dataset(
    dataset_version: Optional[str] = None,
    current_user: User = Depends(require_roles(UserRole.DATASET_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Export only approved recordings with documented consent."""
    stmt = select(AudioDatasetItem).where(
        AudioDatasetItem.reviewer_status == "approved",
        AudioDatasetItem.consent_status == "granted",
        AudioDatasetItem.quality_flag != "poor",
    )
    if dataset_version:
        stmt = stmt.where(AudioDatasetItem.dataset_version == dataset_version)

    res = await db.execute(stmt)
    items = res.scalars().all()
    return {
        "dataset_version": dataset_version or "all_approved",
        "count": len(items),
        "records": [
            {
                "audio_id": i.audio_id,
                "speaker_id": i.speaker_id,
                "region": i.region,
                "dialect_variety": i.dialect_variety,
                "speaking_style": i.speaking_style,
                "recording_environment": i.recording_environment,
                "duration_seconds": i.duration_seconds,
                "transcript": i.corrected_transcript or i.transcript,
                "code_switching_tags": i.code_switching_tags,
                "dataset_license": i.dataset_license,
                "consent_status": i.consent_status,
            }
            for i in items
        ],
    }
