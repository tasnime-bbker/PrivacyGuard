"""Authentication & RBAC (Supabase JWT + Local API JWT + TOTP MFA + Age Gate)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.config import settings
from app.c_modules.core.database import Profile, get_db

bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(user_id: str, email: str, role: str = "user", age_verified: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "age_verified": age_verified,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=30)).timestamp()),  # NFR-02 short session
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


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Profile:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )
    claims = decode_token(creds.credentials)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing sub")

    res = await db.execute(select(Profile).where(Profile.id == str(user_id)))
    profile = res.scalar_one_or_none()

    # Auto-provision profile on first valid Supabase JWT login
    if profile is None and claims.get("email"):
        from app.c_modules.core.crypto import generate_user_dek_wrapped

        profile = Profile(
            id=str(user_id),
            email=claims["email"],
            display_name=claims.get("user_metadata", {}).get("display_name", claims["email"].split("@")[0]),
            role="user",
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
