"""Authentication, Age Gate, and Profile/Purge routes (Contract I-01 consumer)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import create_access_token, get_current_user
from app.c_modules.core.config import settings
from app.c_modules.core.crypto import generate_user_dek_wrapped, hash_password, verify_password
from app.c_modules.core.database import (
    FormAnalysisRecord,
    FraudVerdictRecord,
    IncidentReport,
    LegalRequest,
    Profile,
    SimulationRecord,
    SimulationSettings,
    TutorProgress,
    get_db,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = ""
    birth_year: int | None = Field(default=None, ge=1900, le=2026)
    locale: str = Field(default="fr", pattern="^(fr|en|ar)$")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/signup")
async def signup(body: SignupRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Profile).where(Profile.email == body.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    current_year = datetime.now(timezone.utc).year
    age_ok = bool(body.birth_year and (current_year - body.birth_year) >= 18)

    profile = Profile(
        id=str(uuid.uuid4()),
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.email.split("@")[0],
        role="user",
        locale=body.locale,
        birth_year=body.birth_year,
        age_verified=age_ok,
        encrypted_dek=generate_user_dek_wrapped(),
    )
    db.add(profile)
    await db.flush()
    await log_audit(db, actor_id=profile.id, action="auth.signup", resource_type="profile", resource_id=profile.id)
    await db.commit()

    token = create_access_token(profile.id, profile.email, profile.role, profile.age_verified)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": profile.id,
            "email": profile.email,
            "display_name": profile.display_name,
            "role": profile.role,
            "locale": profile.locale,
            "age_verified": profile.age_verified,
        },
    }


@router.post("/login")
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Profile).where(Profile.email == body.email.lower()))
    profile = res.scalar_one_or_none()
    if not profile or not verify_password(body.password, profile.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    await log_audit(db, actor_id=profile.id, action="auth.login", resource_type="session")
    await db.commit()

    token = create_access_token(profile.id, profile.email, profile.role, profile.age_verified)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": profile.id,
            "email": profile.email,
            "display_name": profile.display_name,
            "role": profile.role,
            "locale": profile.locale,
            "age_verified": profile.age_verified,
        },
    }


@router.post("/demo-login")
async def demo_login(db: AsyncSession = Depends(get_db)):
    if not settings.allow_dev_auth:
        raise HTTPException(status_code=403, detail="Dev auth disabled")

    demo_email = "amine.benali@example.tn"
    res = await db.execute(select(Profile).where(Profile.email == demo_email))
    profile = res.scalar_one_or_none()
    if not profile:
        profile = Profile(
            id=str(uuid.uuid4()),
            email=demo_email,
            password_hash=hash_password("PrivacyGuardDemo2026!"),
            display_name="Amine Ben Ali (Synthétique)",
            role="supervisor",
            locale="fr",
            birth_year=2001,
            age_verified=True,
            encrypted_dek=generate_user_dek_wrapped(),
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

    token = create_access_token(profile.id, profile.email, profile.role, profile.age_verified)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": profile.id,
            "email": profile.email,
            "display_name": profile.display_name,
            "role": profile.role,
            "locale": profile.locale,
            "age_verified": profile.age_verified,
        },
    }


@router.get("/me")
async def me(user: Profile = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "locale": user.locale,
        "age_verified": user.age_verified,
        "charter": json.loads(user.charter_json or "{}"),
        "aliases": json.loads(user.aliases_json or "[]"),
    }


@router.delete("/me/purge")
async def delete_all_my_data(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    for model in (
        LegalRequest,
        IncidentReport,
        FormAnalysisRecord,
        TutorProgress,
        SimulationRecord,
        SimulationSettings,
        FraudVerdictRecord,
    ):
        await db.execute(delete(model).where(model.user_id == user.id))
    await log_audit(db, actor_id=user.id, action="privacy.full_data_purge", resource_type="profile", resource_id=user.id)
    await db.commit()
    return {"purged": True}
