"""Authentication & RBAC (Supabase Auth Cookie/JWT + Local API JWT + Profile Sync)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.config import settings
from app.c_modules.core.database import Profile, get_db

bearer_scheme = HTTPBearer(auto_error=False)
ACCESS_COOKIE = "pg_access"
V1_ACCESS_COOKIE = "pg_v1_access"


def create_access_token(user_id: str, email: str, role: str = "user", age_verified: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "age_verified": age_verified,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=60)).timestamp()),
        "iss": "privacyguard-api",
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_token(token: str) -> dict[str, Any]:
    # 1. Try local API JWT
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        pass

    # 2. Try Supabase JWT secret if configured
    if settings.supabase_jwt_secret and not settings.supabase_jwt_secret.startswith("your-"):
        try:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
            )
        except jwt.PyJWTError:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
    )


async def _resolve_supabase_account(request: Request, token: str) -> dict[str, Any] | None:
    """When platform Supabase Auth is enabled, validate Supabase access cookie/token directly."""
    from app.services.auth import SupabaseAuth, auth_enabled

    if not auth_enabled():
        return None
    auth_client = getattr(request.app.state, "auth", None) or SupabaseAuth()
    account = await auth_client.account(token)
    return {
        "sub": account.id,
        "email": account.email,
        "role": account.role,
        "age_verified": account.age_verified,
        "verified": account.verified,
    }


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Profile:
    raw_token = (
        creds.credentials
        if creds is not None and creds.credentials
        else (request.cookies.get(ACCESS_COOKIE) or request.cookies.get(V1_ACCESS_COOKIE))
    )
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )

    try:
        claims = decode_token(raw_token)
    except HTTPException:
        sb_claims = await _resolve_supabase_account(request, raw_token)
        if not sb_claims:
            raise
        claims = sb_claims

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing sub")

    res = await db.execute(select(Profile).where(Profile.id == str(user_id)))
    profile = res.scalar_one_or_none()

    # Fallback match by verified email if Supabase UUID differs from an existing local profile
    claim_email = (claims.get("email") or "").lower().strip()
    if profile is None and claim_email:
        res_by_email = await db.execute(select(Profile).where(Profile.email == claim_email))
        profile = res_by_email.scalar_one_or_none()

    # Auto-provision profile on first valid Supabase JWT login
    if profile is None and claim_email:
        from app.c_modules.core.crypto import generate_user_dek_wrapped

        profile = Profile(
            id=str(user_id),
            email=claim_email,
            display_name=claims.get("user_metadata", {}).get("display_name") or claim_email.split("@")[0],
            role=claims.get("role", "user") or "user",
            age_verified=bool(claims.get("age_verified", False)),
            encrypted_dek=generate_user_dek_wrapped(),
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

    if profile is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User profile not found")
    return profile


async def require_admin(user: Profile = Depends(get_current_user)) -> Profile:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required (NFR-02)",
        )
    return user
