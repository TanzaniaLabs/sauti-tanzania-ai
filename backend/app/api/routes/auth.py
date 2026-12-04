"""Authentication, RBAC, PDPA consent, retention, deletion, and audit logs."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    UserRole,
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models.domain import AuditLog, ConsentRecord, ConversationSession, User

router = APIRouter(prefix="/api/auth", tags=["Auth & PDPA"])


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    role: UserRole = UserRole.REGULAR_USER
    consent_given: bool = True


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ConsentRequest(BaseModel):
    subject_id: str
    purpose: str
    granted: bool = True


async def write_audit_log(
    db: AsyncSession,
    actor_id: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[dict] = None,
    ip_address: str = "unknown",
) -> None:
    log = AuditLog(
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(log)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(User).where(User.email == payload.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role.value,
        consent_given=payload.consent_given,
    )
    db.add(user)
    await db.flush()

    if payload.consent_given:
        db.add(
            ConsentRecord(
                subject_id=user.id,
                purpose="platform_voice_processing",
                granted=True,
                ip_address=get_client_ip(request),
            )
        )
    await write_audit_log(
        db, user.id, "user.register", "user", user.id, {"role": user.role}, get_client_ip(request)
    )
    await db.commit()
    token = create_access_token(user.id, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(User).where(User.email == payload.email))
    user = res.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    await write_audit_log(
        db, user.id, "user.login", "user", user.id, {}, get_client_ip(request)
    )
    await db.commit()
    token = create_access_token(user.id, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@router.get("/me")
async def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "consent_given": current_user.consent_given,
        "retention_days": current_user.retention_days,
    }


@router.post("/consent")
async def record_consent(
    payload: ConsentRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rec = ConsentRecord(
        subject_id=payload.subject_id,
        purpose=payload.purpose,
        granted=payload.granted,
        ip_address=get_client_ip(request),
        revoked_at=None if payload.granted else datetime.now(timezone.utc),
    )
    db.add(rec)
    await write_audit_log(
        db,
        current_user.id,
        "pdpa.consent_recorded",
        "consent",
        payload.subject_id,
        {"purpose": payload.purpose, "granted": payload.granted},
        get_client_ip(request),
    )
    await db.commit()
    return {"status": "recorded", "subject_id": payload.subject_id, "granted": payload.granted}


@router.delete("/my-data")
async def delete_my_personal_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """PDPA right-to-erasure workflow for the authenticated user."""
    await db.execute(
        delete(ConversationSession).where(ConversationSession.user_id == current_user.id)
    )
    current_user.is_active = False
    current_user.consent_given = False
    await write_audit_log(
        db,
        current_user.id,
        "pdpa.data_erased",
        "user",
        current_user.id,
        {"reason": "user_deletion_request"},
        get_client_ip(request),
    )
    await db.commit()
    return {"status": "deleted", "user_id": current_user.id}


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = 50,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 200))
    )
    logs = res.scalars().all()
    return [
        {
            "id": l.id,
            "actor_id": l.actor_id,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
