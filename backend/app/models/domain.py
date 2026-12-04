"""SQLAlchemy ORM domain models for Sauti Tanzania AI."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="regular_user", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    subject_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(128), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), default="TZ-PDPA-2022-v1")
    ip_address: Mapped[str] = mapped_column(String(64), default="unknown")
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class AudioDatasetItem(Base):
    __tablename__ = "audio_dataset_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    audio_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    speaker_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    speaker_group: Mapped[str] = mapped_column(String(64), default="general_adult")
    region: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="sw-TZ")
    dialect_variety: Mapped[str] = mapped_column(String(64), default="Standard Tanzanian Kiswahili")
    speaking_style: Mapped[str] = mapped_column(String(64), default="conversation")
    recording_environment: Mapped[str] = mapped_column(String(64), default="quiet_indoor")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    transcript: Mapped[str] = mapped_column(Text, default="")
    corrected_transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    code_switching_tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    quality_flag: Mapped[str] = mapped_column(String(32), default="ok")
    reviewer_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    consent_status: Mapped[str] = mapped_column(String(32), default="granted", index=True)
    dataset_license: Mapped[str] = mapped_column(String(64), default="CC-BY-4.0-TZ")
    recording_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    dataset_version: Mapped[str] = mapped_column(String(32), default="v1.0.0", index=True)
    split_group: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    storage_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    asr_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    uncertainty_flags: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ASRModelVersion(Base):
    __tablename__ = "asr_model_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    base_architecture: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)
    wer: Mapped[float] = mapped_column(Float, default=1.0)
    cer: Mapped[float] = mapped_column(Float, default=1.0)
    metrics_by_region: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict)
    metrics_by_env: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict)
    metrics_code_switch: Mapped[float] = mapped_column(Float, default=1.0)
    metrics_by_speaker_group: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict)
    approved_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TrainingExperiment(Base):
    __tablename__ = "training_experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(32), nullable=False)
    base_model: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    epochs: Mapped[int] = mapped_column(Integer, default=3)
    learning_rate: Mapped[float] = mapped_column(Float, default=1e-5)
    wer: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cer: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    checkpoint_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ConversationSession(Base):
    __tablename__ = "conversation_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(255), default="Mazungumzo ya Kiswahili")
    language_preference: Mapped[str] = mapped_column(String(32), default="sw-TZ")
    channel: Mapped[str] = mapped_column(String(32), default="web")
    context_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_recording: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    turns: Mapped[List["ConversationTurn"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class ConversationTurn(Base):
    __tablename__ = "conversation_turns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversation_sessions.id"), index=True
    )
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    language_detected: Mapped[str] = mapped_column(String(32), default="sw-TZ")
    asr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    was_interrupted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    session: Mapped["ConversationSession"] = relationship(back_populates="turns")


class InterviewConfig(Base):
    __tablename__ = "interview_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    interview_type: Mapped[str] = mapped_column(String(64), default="general")
    language: Mapped[str] = mapped_column(String(32), default="sw-TZ")
    objectives: Mapped[str] = mapped_column(Text, default="")
    questions_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=20)
    follow_up_rules_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    required_info_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    completion_criteria: Mapped[str] = mapped_column(Text, default="All required questions answered")
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    config_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("interview_configs.id"), index=True
    )
    participant_id: Mapped[str] = mapped_column(String(128), default="anonymous_participant")
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="awaiting_consent")
    current_question_index: Mapped[int] = mapped_column(Integer, default=0)
    answers_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    unanswered_questions_json: Mapped[List[str]] = mapped_column(JSON, default=list)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    human_review_status: Mapped[str] = mapped_column(String(32), default="pending_human_review")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class TTSEvaluation(Base):
    __tablename__ = "tts_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    voice_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evaluator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dialect_authenticity_score: Mapped[int] = mapped_column(Integer, nullable=False)
    clarity_score: Mapped[int] = mapped_column(Integer, nullable=False)
    prosody_score: Mapped[int] = mapped_column(Integer, nullable=False)
    code_switch_score: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
