from __future__ import annotations

import base64
import hashlib
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from contextvars import ContextVar
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field

ACCESS = "pg_access"
REFRESH = "pg_refresh"
EMAIL_VERIFIER = "pg_email_verifier"
EMAIL_CALLBACK = "/api/auth/email/callback"
GOOGLE_VERIFIER = "pg_google_verifier"
GOOGLE_CALLBACK = "/api/auth/google/callback"
router = APIRouter(prefix="/api/auth")
logger = logging.getLogger(__name__)

_SIGNUP_ERROR_MESSAGES = {
    "error sending confirmation email": "Supabase could not complete email confirmation. Check the project's Auth Logs.",
    "database error saving new user": "Supabase could not save the new account. Check the project's Auth Logs.",
    "email address not authorized": "Supabase blocked the confirmation email. Use a project team email or configure custom SMTP.",
}


@dataclass(frozen=True)
class Account:
    id: str
    email: str
    verified: bool
    role: str
    age_verified: bool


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


def _signup_error_message(response: httpx.Response) -> str:
    try:
        error = response.json()
        message = error.get("msg") or error.get("message")
    except (ValueError, AttributeError):
        message = None
    if isinstance(message, str):
        known_message = _SIGNUP_ERROR_MESSAGES.get(message.strip().casefold().rstrip("."))
        if known_message:
            return known_message
    return f"Supabase could not create the account (HTTP {response.status_code}). Check the project's Auth Logs."


class SupabaseAuth:
    def __init__(self):
        self.url = os.getenv("SUPABASE_URL", "").rstrip("/")
        self.key = os.getenv("SUPABASE_ANON_KEY", "")

    async def call(self, method, route, *, token=None, body=None, admin=False, params=None):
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
                response = await client.request(method, f"{self.url}/auth/v1{route}", headers=headers, json=body, params=params)
        except httpx.RequestError as error:
            if route == "/signup":
                logger.warning("Supabase signup connection failed (%s).", type(error).__name__)
            raise HTTPException(503, "Authentication service is unavailable.") from None
        if response.status_code == 429:
            raise HTTPException(429, "Too many authentication attempts. Try again later.")
        if response.status_code >= 500:
            if route == "/signup":
                message = _signup_error_message(response)
                logger.warning("Supabase signup returned HTTP %d. %s", response.status_code, message)
                raise HTTPException(503, message)
            raise HTTPException(503, "Authentication service is unavailable.")
        if not response.is_success:
            raise HTTPException(401, "Authentication could not be completed.")
        return response.json() if response.content else {}

    async def account(self, token):
        user = await self.call("GET", "/user", token=token)
        try:
            metadata = user.get("app_metadata", {})
            return Account(
                id=str(UUID(user["id"])),
                email=user.get("email", ""),
                verified=bool(user.get("email_confirmed_at")),
                role=metadata.get("role", "user"),
                age_verified=metadata.get("age_verified") is True,
            )
        except (ValueError, KeyError, TypeError, AttributeError):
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


def _validate_origin(origin: str, setting: str) -> str:
    error = f"Set {setting} to the address of PrivacyGuard."
    https_only = setting == "APP_HTTPS_ORIGIN"
    if https_only:
        error = "Set APP_HTTPS_ORIGIN to a local HTTPS origin such as https://localhost:3000."
    try:
        parsed = urlsplit(origin)
        port = parsed.port
    except ValueError:
        raise HTTPException(503, error) from None
    local = os.getenv("APP_ENV", "local") == "local"
    loopback = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    valid_scheme = parsed.scheme == "https" or (parsed.scheme == "http" and local and loopback and not https_only)
    if (not parsed.hostname or parsed.username is not None or parsed.path or parsed.query or parsed.fragment
            or port == 0 or (https_only and not loopback) or not valid_scheme):
        raise HTTPException(503, error)
    return origin


def app_origins() -> tuple[str, ...]:
    primary = _validate_origin(os.getenv("APP_ORIGIN", "http://127.0.0.1:3000").rstrip("/"), "APP_ORIGIN")
    local_https = os.getenv("APP_HTTPS_ORIGIN", "").strip().rstrip("/")
    if local_https and os.getenv("APP_ENV", "local") == "local":
        return primary, _validate_origin(local_https, "APP_HTTPS_ORIGIN")
    return (primary,)


def _auth_origin(request: Request | None = None) -> str:
    origins = app_origins()
    if request is not None and len(origins) > 1:
        origin = request.headers.get("origin")
        if not origin:
            host = request.headers.get("x-forwarded-host", request.url.netloc)
            scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
            origin = f"{scheme}://{host}"
        if origin in origins:
            return origin
    return origins[0]


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    return verifier, challenge


def _account_redirect(origin: str, query: str = "") -> RedirectResponse:
    return RedirectResponse(
        f"{origin}/account{query}", status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


async def _google_enabled(auth: SupabaseAuth) -> bool:
    settings = await auth.call("GET", "/settings")
    return (settings.get("external") or {}).get("google") is True


class EmailInput(BaseModel):
    email: EmailStr


class Credentials(EmailInput):
    password: str = Field(min_length=8, max_length=128)


class Code(EmailInput):
    code: str = Field(pattern=r"^\d{6,10}$")


class Recovery(Code):
    password: str = Field(min_length=8, max_length=128)


@router.get("/status")
async def status(request: Request, response: Response):
    if not auth_enabled():
        return {"enabled": False}
    if not (token := bearer(request)):
        return {"enabled": True, "signed_in": False}
    try:
        account = await request.app.state.auth.account(token)
    except HTTPException as error:
        if error.status_code != 401 or request.headers.get("authorization"):
            raise
        response.delete_cookie(ACCESS)
        return {"enabled": True, "signed_in": False}
    return {"enabled": True, "signed_in": True, "verified": account.verified, "email": account.email,
            "role": account.role, "age_verified": account.age_verified}


@router.get("/providers")
async def providers(request: Request):
    return {"google": auth_enabled() and await _google_enabled(provider(request))}


@router.post("/google/start")
async def start_google(request: Request, response: Response):
    auth = provider(request)
    origin = _auth_origin(request)
    if not await _google_enabled(auth):
        raise HTTPException(503, "Enable the Google provider in Supabase to sign in with Google.")

    verifier, challenge = _pkce_pair()
    query = urlencode({
        "provider": "google",
        "redirect_to": f"{origin}{GOOGLE_CALLBACK}",
        "code_challenge": challenge,
        "code_challenge_method": "s256",
    })
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        GOOGLE_VERIFIER, verifier, max_age=600, httponly=True, secure=origin.startswith("https://"),
        samesite="lax", path=GOOGLE_CALLBACK,
    )
    return {"url": f"{auth.url}/auth/v1/authorize?{query}"}


@router.get("/google/callback")
async def finish_google(request: Request, code: str | None = None):
    auth = provider(request)
    origin = _auth_origin(request)
    failed = _account_redirect(origin, "?google=failed")
    verifier = request.cookies.get(GOOGLE_VERIFIER)
    if not code or not verifier:
        return failed

    try:
        session = await auth.call("POST", "/token?grant_type=pkce", body={"auth_code": code, "code_verifier": verifier})
        response = _account_redirect(origin)
        set_session(response, session)
    except HTTPException:
        return failed
    response.delete_cookie(GOOGLE_VERIFIER, path=GOOGLE_CALLBACK, secure=origin.startswith("https://"), httponly=True)
    return response


@router.post("/signup")
async def signup(request: Request, response: Response, payload: Credentials):
    auth = provider(request)
    origin = _auth_origin(request)
    verifier, challenge = _pkce_pair()
    result = await auth.call(
        "POST", "/signup",
        body={**payload.model_dump(), "code_challenge": challenge, "code_challenge_method": "s256"},
        params={"redirect_to": f"{origin}{EMAIL_CALLBACK}"},
    )
    response.headers["Cache-Control"] = "no-store"
    if "access_token" in result:
        set_session(response, result)
        response.delete_cookie(EMAIL_VERIFIER, path=EMAIL_CALLBACK, secure=origin.startswith("https://"), httponly=True)
        return {"verification_required": False}

    response.set_cookie(
        EMAIL_VERIFIER, verifier, max_age=3600, httponly=True, secure=origin.startswith("https://"),
        samesite="lax", path=EMAIL_CALLBACK,
    )
    return {"verification_required": True}


@router.get("/email/callback")
async def finish_email_confirmation(request: Request, code: str | None = None):
    auth = provider(request)
    origin = _auth_origin(request)
    if not code:
        return _account_redirect(origin, "?confirmation=failed")
    verifier = request.cookies.get(EMAIL_VERIFIER)
    if not verifier:
        return _account_redirect(origin, "?confirmation=signin")

    response = _account_redirect(origin)
    try:
        session = await auth.call("POST", "/token?grant_type=pkce", body={"auth_code": code, "code_verifier": verifier})
        set_session(response, session)
    except HTTPException:
        # Supabase confirms the address before redirecting here. An expired or mismatched
        # browser verifier can prevent session creation, so the user can sign in.
        return _account_redirect(origin, "?confirmation=signin")
    response.delete_cookie(EMAIL_VERIFIER, path=EMAIL_CALLBACK, secure=origin.startswith("https://"), httponly=True)
    return response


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
