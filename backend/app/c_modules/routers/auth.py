"""Authentication, Profile CRUD, Age Gate, and Purge routes."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import V1_ACCESS_COOKIE, create_access_token, get_current_user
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


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    locale: str | None = Field(default=None, pattern="^(fr|en|ar)$")
    birth_year: int | None = Field(default=None, ge=1900, le=2026)
    phone: str | None = Field(default=None, max_length=40)
    city: str | None = Field(default=None, max_length=80)
    employer: str | None = Field(default=None, max_length=120)
    school: str | None = Field(default=None, max_length=120)
    secondary_emails: list[str] | None = None
    social_handles: list[str] | None = None
    aliases: list[str] | None = None


def _set_v1_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        V1_ACCESS_COOKIE,
        token,
        httponly=True,
        secure=os.getenv("APP_ENV", "local") != "local",
        samesite="lax",
        max_age=3600,
        path="/",
    )


def _serialize_profile(user: Profile) -> dict[str, Any]:
    charter = json.loads(user.charter_json or "{}")
    aliases = json.loads(user.aliases_json or "[]")
    personal = charter.get("personal_profile", {}) if isinstance(charter, dict) else {}
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "locale": user.locale,
        "birth_year": user.birth_year,
        "age_verified": user.age_verified,
        "charter": charter,
        "aliases": aliases if isinstance(aliases, list) else [],
        "phone": personal.get("phone", ""),
        "city": personal.get("city", ""),
        "employer": personal.get("employer", ""),
        "school": personal.get("school", ""),
        "secondary_emails": personal.get("secondary_emails", []),
        "social_handles": personal.get("social_handles", []),
    }


@router.post("/signup")
async def signup(body: SignupRequest, response: Response, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Profile).where(Profile.email == body.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    current_year = datetime.now(timezone.utc).year
    age_ok = bool(body.birth_year and (current_year - body.birth_year) >= 18)

    profile = Profile(
        id=str(uuid.uuid4()),
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        display_name=body.display_name.strip() or body.email.split("@")[0],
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
    _set_v1_cookie(response, token)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_profile(profile),
    }


@router.post("/login")
async def login(body: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Profile).where(Profile.email == body.email.lower()))
    profile = res.scalar_one_or_none()
    if not profile or not verify_password(body.password, profile.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    await log_audit(db, actor_id=profile.id, action="auth.login", resource_type="session")
    await db.commit()

    token = create_access_token(profile.id, profile.email, profile.role, profile.age_verified)
    _set_v1_cookie(response, token)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_profile(profile),
    }


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(V1_ACCESS_COOKIE, path="/")
    return {"signed_in": False}


@router.get("/me")
async def me(user: Profile = Depends(get_current_user)):
    return _serialize_profile(user)


@router.put("/me")
async def update_me(
    body: ProfileUpdateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.email.split("@")[0]
    if body.locale is not None:
        user.locale = body.locale
    if body.birth_year is not None:
        user.birth_year = body.birth_year
        user.age_verified = (datetime.now(timezone.utc).year - body.birth_year) >= 18
    if body.aliases is not None:
        cleaned_aliases = [a.strip() for a in body.aliases if a and a.strip()][:20]
        user.aliases_json = json.dumps(cleaned_aliases, ensure_ascii=False)

    charter = json.loads(user.charter_json or "{}")
    if not isinstance(charter, dict):
        charter = {}
    personal = charter.get("personal_profile", {})
    if not isinstance(personal, dict):
        personal = {}

    if body.phone is not None:
        personal["phone"] = body.phone.strip()
    if body.city is not None:
        personal["city"] = body.city.strip()
    if body.employer is not None:
        personal["employer"] = body.employer.strip()
    if body.school is not None:
        personal["school"] = body.school.strip()
    if body.secondary_emails is not None:
        personal["secondary_emails"] = [e.strip() for e in body.secondary_emails if e and e.strip()][:10]
    if body.social_handles is not None:
        personal["social_handles"] = [h.strip() for h in body.social_handles if h and h.strip()][:15]

    charter["personal_profile"] = personal
    user.charter_json = json.dumps(charter, ensure_ascii=False)

    await log_audit(db, actor_id=user.id, action="profile.updated", resource_type="profile", resource_id=user.id)
    await db.commit()
    await db.refresh(user)
    return _serialize_profile(user)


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


@router.delete("/me")
async def delete_account(
    response: Response,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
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
    await log_audit(db, actor_id=user.id, action="account.deleted", resource_type="profile", resource_id=user.id)
    await db.delete(user)
    await db.commit()
    response.delete_cookie(V1_ACCESS_COOKIE, path="/")
    return {"deleted": True}
