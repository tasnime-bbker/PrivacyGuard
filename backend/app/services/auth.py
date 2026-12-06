from __future__ import annotations

import base64
import json
import os
import time
from collections import defaultdict, deque
from contextvars import ContextVar
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

ACCESS = "pg_access"
REFRESH = "pg_refresh"
router = APIRouter(prefix="/api/auth")


@dataclass(frozen=True)
class Account:
    id: str
    email: str
    verified: bool
    role: str
    age_verified: bool
    assurance: str
    totp_required: bool


principal: ContextVar[Account | None] = ContextVar("principal", default=None)


def auth_enabled():
    return os.getenv("AUTH_ENABLED", "false").casefold() == "true"


def validate_local_flags():
    if os.getenv("APP_ENV", "local") != "local" and (
        not auth_enabled() or os.getenv("GUARDIAN_ENABLED", "false").casefold() != "true"
    ):
        raise ValueError("Auth and Guardian must be enabled outside local development.")


def local_client(request):
    host = request.client.host if request.client else ""
    if host == "testclient":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


class RateLimiter:
    def __init__(self):
        self.events = defaultdict(deque)
        self.sweep_at = 0.0

    def check(self, key: tuple, maximum: int, seconds: int):
        now = time.monotonic()
        if now >= self.sweep_at:
            self.events = defaultdict(deque, {name: entries for name, entries in self.events.items() if entries and entries[-1] > now - 3600})
            self.sweep_at = now + 300
        queue = self.events[key]
        while queue and queue[0] <= now - seconds:
            queue.popleft()
        if len(queue) >= maximum:
            raise HTTPException(429, "Too many requests. Try again later.")
        queue.append(now)


limits = RateLimiter()


class SupabaseAuth:
    def __init__(self):
        self.url = os.getenv("SUPABASE_URL", "").rstrip("/")
        self.key = os.getenv("SUPABASE_ANON_KEY", "")

    async def call(self, method, route, *, token=None, body=None, admin=False):
        parsed = urlsplit(self.url)
        key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "") if admin else self.key
        if not key or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise HTTPException(503, "Supabase Auth is not configured.")
        headers = {"apikey": key}
        if admin:
            token = key
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                response = await client.request(method, f"{self.url}/auth/v1{route}", headers=headers, json=body)
        except httpx.RequestError:
            raise HTTPException(503, "Authentication service is unavailable.") from None
        if response.status_code == 429:
            raise HTTPException(429, "Too many authentication attempts. Try again later.")
        if response.status_code >= 500:
            raise HTTPException(503, "Authentication service is unavailable.")
        if not response.is_success:
            raise HTTPException(401, "Authentication could not be completed.")
        return response.json() if response.content else {}

    async def account(self, token):
        user = await self.call("GET", "/user", token=token)
        try:
            claims = token.split(".")[1]
            assurance = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4))).get("aal", "aal1")
            return Account(str(UUID(user["id"])), user.get("email", ""), bool(user.get("email_confirmed_at")),
                           user.get("app_metadata", {}).get("role", "user"),
                           user.get("app_metadata", {}).get("age_verified") is True, assurance,
                           any(factor.get("status") == "verified" for factor in user.get("factors", [])))
        except (ValueError, IndexError, KeyError, TypeError):
            raise HTTPException(401, "Invalid authentication session.") from None


def bearer(request):
    header = request.headers.get("authorization", "")
    return header[7:] if header.lower().startswith("bearer ") else request.cookies.get(ACCESS)


def provider(request):
    if not auth_enabled():
        raise HTTPException(404, "Authentication is disabled in local development.")
    limits.check(("auth", request.client.host if request.client else "unknown"), 35, 900)
    return request.app.state.auth


def set_session(response, session):
    if "access_token" not in session or "refresh_token" not in session:
        raise HTTPException(401, "Authentication did not return a session.")
    options = {"httponly": True, "secure": os.getenv("APP_ENV", "local") != "local", "samesite": "strict", "path": "/"}
    response.set_cookie(ACCESS, session["access_token"], max_age=int(session.get("expires_in", 3600)), **options)
    response.set_cookie(REFRESH, session["refresh_token"], max_age=7 * 24 * 3600, **options)


class EmailInput(BaseModel):
    email: EmailStr


class Credentials(EmailInput):
    password: str = Field(min_length=8, max_length=128)


class Code(EmailInput):
    code: str = Field(pattern=r"^\d{6,10}$")


class Recovery(Code):
    password: str = Field(min_length=8, max_length=128)


class FactorCode(BaseModel):
    factor_id: UUID
    code: str = Field(pattern=r"^\d{6}$")


@router.get("/status")
async def status(request: Request):
    if not auth_enabled():
        return {"enabled": False}
    if not (token := bearer(request)):
        return {"enabled": True, "signed_in": False}
    account = await request.app.state.auth.account(token)
    return {"enabled": True, "signed_in": True, "verified": account.verified, "email": account.email,
            "requires_totp": account.totp_required and account.assurance != "aal2", "role": account.role,
            "age_verified": account.age_verified}


@router.post("/signup")
async def signup(request: Request, payload: Credentials):
    await provider(request).call("POST", "/signup", body=payload.model_dump())
    return {"verification_required": True}


@router.post("/verify-email")
async def verify_email(request: Request, response: Response, payload: Code):
    session = await provider(request).call("POST", "/verify", body={"email": payload.email, "token": payload.code, "type": "signup"})
    set_session(response, session)
    return {"verified": True}


@router.post("/login")
async def login(request: Request, response: Response, payload: Credentials):
    session = await provider(request).call("POST", "/token?grant_type=password", body=payload.model_dump())
    set_session(response, session)
    return {"signed_in": True}


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    session = await provider(request).call("POST", "/token?grant_type=refresh_token", body={"refresh_token": request.cookies.get(REFRESH)})
    set_session(response, session)
    return {"signed_in": True}


@router.post("/logout")
async def logout(request: Request, response: Response):
    auth = provider(request)
    if token := bearer(request):
        try:
            await auth.call("POST", "/logout", token=token)
        except HTTPException as error:
            if error.status_code != 401:
                raise
    response.delete_cookie(ACCESS)
    response.delete_cookie(REFRESH)
    return {"signed_in": False}


@router.post("/recover")
async def recover(request: Request, payload: EmailInput):
    await provider(request).call("POST", "/recover", body=payload.model_dump())
    return {"sent": True}


@router.post("/reset-password")
async def reset_password(request: Request, payload: Recovery):
    auth = provider(request)
    session = await auth.call("POST", "/verify", body={"type": "recovery", "email": payload.email, "token": payload.code})
    token = session["access_token"]
    await auth.call("PUT", "/user", token=token, body={"password": payload.password})
    await auth.call("POST", "/logout", token=token)
    return {"password_reset": True}


@router.get("/totp")
async def factors(request: Request):
    auth = provider(request)
    token = bearer(request)
    if not token:
        raise HTTPException(401, "Sign in first.")
    user = await auth.call("GET", "/user", token=token)
    return {"factors": [{"id": item["id"], "status": item["status"]}
                        for item in user.get("factors", []) if item.get("factor_type") == "totp"]}


@router.post("/totp")
async def enroll(request: Request):
    auth = provider(request)
    token = bearer(request)
    if not token:
        raise HTTPException(401, "Sign in first.")
    account = await auth.account(token)
    if not account.verified or (account.totp_required and account.assurance != "aal2"):
        raise HTTPException(403, "Verify your current sign-in first.")
    factor = await auth.call("POST", "/factors", token=token, body={"factor_type": "totp", "friendly_name": "PrivacyGuard"})
    return {"id": factor["id"], "uri": factor["totp"]["uri"]}


@router.post("/totp/verify")
async def verify_totp(request: Request, response: Response, payload: FactorCode):
    auth = provider(request)
    token = bearer(request)
    if not token:
        raise HTTPException(401, "Sign in first.")
    path = f"/factors/{payload.factor_id}"
    challenge = await auth.call("POST", f"{path}/challenge", token=token, body={})
    session = await auth.call("POST", f"{path}/verify", token=token, body={"challenge_id": challenge["id"], "code": payload.code})
    set_session(response, session)
    return {"verified": True}
