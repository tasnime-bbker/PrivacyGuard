from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import time
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any, Callable, Coroutine, Literal
from urllib.parse import urlparse
from uuid import UUID, uuid4
from zipfile import ZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, EmailStr, Field, field_validator
from dotenv import load_dotenv

from .agents.google_dork_agent import ExposureSearchError, build_queries, search_self
from .agents.idcrawl_agent import discover as discover_idcrawl, filter_idcrawl_data, prune_session_files
from .agents.platform_agents import (
    SCRAPER_PLATFORMS, filter_linkedin_post_records, linkedin_interaction_row, linkedin_post_comment_rows,
    run_platforms, stop_linkedin_runs,
)
from .api_analyse.routes import router as analyse_router
from .services.preview_cleaner import clean_previews
from .services.auth import SupabaseAuth, app_origins, auth_enabled, bearer, limits, local_client, principal, router as auth_router, validate_local_flags
from .services.account_inventory import account_inventory, name_variants
from .services import facebook_ownership, guardian
from .services.email_checks import EmailChecks
from .services.raw_capture import RawCaptureV2, raw_captures
from .services.results_page import results_page
from .services.scan_archive import LOCAL_USER, ArchiveError, canonical_json, configured_archive, digest
from .services.scan_jobs import LEASE, ScanJobs, state_directory
from .services.session_results import checkpoint_results, results_path, results_summary, save_session_results
from .services.session_store import session_store
from .c_modules.core.config import settings as c_settings
from .c_modules.core.database import init_db as init_c_db
from .c_modules.core.supabase_client import is_supabase_configured
from .c_modules.routers import (
    auth as c_auth,
    compliance as c_compliance,
    form_analyzer as c_forms,
    fraud as c_fraud,
    letters as c_letters,
    reports as c_reports,
    simulation as c_simulation,
    tutor as c_tutor,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class IdentityRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = None
    use_test_email: bool = False

    @field_validator("name")
    @classmethod
    def collapse_spaces(cls, value: str) -> str:
        return " ".join(value.split())


class DiscoveryRequest(BaseModel):
    session_id: str
    authorized_scope: bool
    retry: bool = False


class ConfirmationRequest(BaseModel):
    session_id: str
    candidate_ids: list[str] = Field(min_length=1)
    authorized_scope_confirmed: bool
    skip_facebook_verification_for_testing: bool = False


class FacebookVerificationStart(BaseModel):
    session_id: str = Field(max_length=64)
    candidate_id: str = Field(max_length=64)


class FacebookVerificationFinish(BaseModel):
    state: str = Field(min_length=1, max_length=512)
    code: str | None = Field(default=None, max_length=4096)


class PlatformSearchRequest(BaseModel):
    session_id: str
    allowed_platform_ids: list[str]


class DorkSearchRequest(BaseModel):
    identifiers: list[str]
    query_set: list[str]


class ExposureSearchRequest(BaseModel):
    session_id: str
    consent: bool


class ConsentRequest(BaseModel):
    discovery: bool | None = None
    public_search: bool | None = None
    social_scrape: bool | None = None
    email_checks: bool | None = None
    cloud_archive: bool | None = None


class JobRequest(BaseModel):
    session_id: UUID
    interval_days: int = Field(default=0, ge=0, le=365)


class NameRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class InspectRequest(BaseModel):
    kind: Literal["text", "eml", "msg", "image"]
    content: str = Field(max_length=7_000_000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_c_db()
    validate_local_flags()
    app.state.auth = SupabaseAuth()
    app.state.archive = configured_archive()
    app.state.email_checks = EmailChecks(live=os.getenv("EMAIL_CHECK_MODE", "mock") == "live")
    app.state.collection_lock = asyncio.Lock()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if app.state.archive.remote and not auth_enabled():
        raise ValueError("Supabase archives require authentication.")

    async def cleanup_archives():
        while True:
            try:
                await app.state.archive.cleanup()
            except ArchiveError:
                logging.getLogger(__name__).warning("Scheduled archive cleanup failed.")
            await asyncio.sleep(24 * 60 * 60)

    cleanup = asyncio.create_task(cleanup_archives())
    app.state.jobs = None
    worker = None
    if os.getenv("JOBS_ENABLED", "false") == "true":
        if not auth_enabled() or not app.state.archive.remote:
            cleanup.cancel()
            raise ValueError("Durable scans require authenticated Supabase configuration.")
        app.state.jobs = ScanJobs(state_directory() / "scans.sqlite3")
        worker = asyncio.create_task(run_jobs(app))
    try:
        yield
    finally:
        for task in (worker, cleanup):
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        del app.state.archive
        session_store._sessions.clear()


app = FastAPI(title="privacyGuard API", version="1.0.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(c_auth.router)
app.include_router(c_letters.router)
app.include_router(c_reports.router)
app.include_router(c_forms.router)
app.include_router(c_tutor.router)
app.include_router(c_simulation.router)
app.include_router(c_fraud.router)
app.include_router(c_compliance.router)
app.include_router(analyse_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=c_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
async def c_health():
    return {
        "status": "ok",
        "service": "privacyguard-c0-c8",
        "supabase_configured": is_supabase_configured(),
        "database_backend": "postgresql" if "postgresql" in c_settings.resolved_database_url else "sqlite_dev",
    }


@app.middleware("http")
async def enforce_access(request: Request, call_next):
    path = request.url.path
    try:
        if not auth_enabled():
            if not local_client(request) or request.url.hostname not in {"127.0.0.1", "::1", "localhost", "test", "testserver"}:
                raise HTTPException(403, "Local mode is accessible from localhost only.")
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin and request.method not in {"GET", "HEAD", "OPTIONS"} and origin not in app_origins():
            raise HTTPException(403, "Request origin is not allowed.")
        if not path.startswith("/api/") or path == "/api/health" or path.startswith("/api/auth/") or path.startswith("/api/v1/") or request.method == "OPTIONS":
            return await call_next(request)
        if not (token := bearer(request)):
            raise HTTPException(401, "Sign in to continue.")
        account = await request.app.state.auth.account(token)
        if not account.verified:
            raise HTTPException(403, "Complete email verification.")
        context = principal.set(account)
        try:
            return await call_next(request)
        finally:
            principal.reset(context)
    except HTTPException as error:
        return await http_error_handler(request, error)


@app.exception_handler(HTTPException)
async def http_error_handler(_, exc: HTTPException):
    code = {400: "INVALID_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 409: "CHECK_STOPPED", 429: "RATE_LIMITED", 503: "UNAVAILABLE"}.get(exc.status_code, "REQUEST_FAILED")
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": str(exc.detail)}})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST", "message": "Check the submitted fields."}})


@app.get("/api/health")
async def health(request: Request):
    archive = getattr(app.state, "archive", None)
    return {"status": "ok", "local_testing": local_testing_allowed(request),
            "services": {"fastapi": "ok", "session_store": "memory", "serper": "mock" if os.getenv("PUBLIC_SEARCH_MODE") == "mock" or not os.getenv("SEARCH_API_KEY") else "configured", "archive": "supabase" if archive and archive.remote else "mock"}}


def local_testing_allowed(request: Request) -> bool:
    hosts = {"127.0.0.1", "localhost", "::1"}
    if request.client and request.client.host == "testclient":
        hosts |= {"test", "testserver"}
    try:
        origin_host = urlparse(os.getenv("APP_ORIGIN", "http://127.0.0.1:3000")).hostname
    except ValueError:
        return False
    return (os.getenv("APP_ENV", "local") == "local" and local_client(request)
            and request.url.hostname in hosts and origin_host in hosts)


async def archive_session(session_id: str, session: dict[str, Any]) -> None:
    archive = getattr(app.state, "archive", None)
    owner = session.get("owner_id")
    if archive is None or (archive.remote and (not owner or not session.get("consents", {}).get("cloud_archive"))) or session.get("deleting"):
        return
    platforms = session.get("tasks", {}).get("platforms")
    if platforms and not platforms.done() and not session.get("platform_collection_done") and not session.get("stopped"):
        return
    try:
        content = save_session_results(session_id, session)
        await archive.mirror(session_id, owner or LOCAL_USER, session["created_at"], results_path(session_id).parent, json.loads(content))
    except (ArchiveError, OSError, ValueError, TypeError) as error:
        session["archive_state"] = "failed"
        logging.getLogger(__name__).warning("Session archive failed (%s).", type(error).__name__)
    else:
        session["archive_state"] = "complete"


def update_progress(
    session: dict[str, Any],
    phase: str,
    message: str,
    percentage: int,
    agent_name: str | None = None,
    agent_state: str | None = None,
) -> None:
    if session.get("stopped"):
        return
    progress = session.setdefault("progress", {"agents": []})
    progress.update({"phase": phase, "message": message})
    if agent_name:
        agents = progress.setdefault("agents", [])
        agent = next((item for item in agents if item["name"] == agent_name), None)
        if agent is None:
            agent = {"name": agent_name}
            agents.append(agent)
        agent.update({
            "state": agent_state or "running",
            "message": message,
            "percentage": max(0, min(100, percentage)),
        })
        progress["percentage"] = round(sum(item.get("percentage", 0) for item in agents) / len(agents))
    else:
        agents = progress.get("agents", [])
        progress["percentage"] = (
            round(sum(item.get("percentage", 0) for item in agents) / len(agents))
            if agents else max(0, min(100, percentage))
        )


@app.get("/api/progress/{session_id}")
async def get_progress(session_id: str):
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    progress = session.get("progress", {"phase": "idle", "message": "Ready", "percentage": 0, "agents": []})
    return {**progress, "active": any(not task.done() for task in session.get("tasks", {}).values())}


def owned_session(session_id: str) -> dict[str, Any] | None:
    session = session_store.get(session_id)
    account = principal.get()
    if session is not None and (account.id if account else None) == session.get("owner_id"):
        return session
    return None


def active_session(session_id: str) -> dict[str, Any]:
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    if session.get("stopped"):
        raise HTTPException(409, "This self-check was stopped.")
    return session


@app.put("/api/session/{session_id}/consent")
async def update_consent(session_id: str, payload: ConsentRequest):
    session = active_session(session_id)
    grants = session.setdefault("consents", {})
    choices = payload.model_dump(exclude_none=True)
    grants.update(choices)
    for action, granted in choices.items():
        if guardian.enabled():
            guardian.audit(action, "granted" if granted else "revoked")
    operations = {"discovery": "discovery", "public_search": "exposure", "social_scrape": "platforms"}
    canceled = [session.get("tasks", {}).get(operations[action]) for action, granted in choices.items()
                if not granted and action in operations]
    for task in canceled:
        if task and not task.done():
            task.cancel()
    if not grants.get("email_checks", True):
        session.pop("email_checks", None)
    return {"consent": grants}


@app.post("/api/session/{session_id}/email-checks")
async def check_verified_email(session_id: str, request: Request):
    session = active_session(session_id)
    account = principal.get()
    if not account or not account.verified or not session.get("consents", {}).get("email_checks"):
        raise HTTPException(403, "Verify your email and allow email checks first.")
    guardian.check("email_checks", session)
    checks = await request.app.state.email_checks.check(account.email)
    session["email_checks"] = checks
    checkpoint_results(session_id, session)
    await archive_session(session_id, session)
    return {"email_checks": checks}


@app.get("/api/breach-catalogue")
async def breach_catalogue(request: Request, name: str | None = None):
    if name is not None and len(name) > 120:
        raise HTTPException(400, "Invalid breach name.")
    return await request.app.state.email_checks.catalogue(name)


def start_task(session: dict[str, Any], name: str, operation: Callable[[], Coroutine]) -> asyncio.Task:
    tasks = session.setdefault("tasks", {})
    task = tasks.get(name)
    if task is None or task.done():
        task = tasks[name] = asyncio.create_task(operation())
    return task


async def wait_for_task(session: dict[str, Any], task: asyncio.Task):
    try:
        result = await asyncio.shield(task)
    except asyncio.CancelledError:
        if session.get("stopped"):
            raise HTTPException(409, "This self-check was stopped.") from None
        if task.cancelled():
            raise HTTPException(409, "This operation was canceled.") from None
        raise
    if session.get("stopped"):
        raise HTTPException(409, "This self-check was stopped.")
    return result


async def stop_work(session_id: str, session: dict[str, Any]) -> dict[str, str]:
    session["stopped"] = True
    progress = session.setdefault("progress", {"agents": [], "percentage": 0})
    progress.update(phase="stopping", message="Stopping your self-check.")
    tasks = [task for task in session.get("tasks", {}).values() if not task.done()]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    confirmed = await stop_linkedin_runs(session)
    for agent in progress["agents"]:
        if agent["state"] not in {"complete", "partial", "failed", "missing_config", "rejected", "unsupported"}:
            agent.update(state="stopped", message="Stopped")
    status = "stopped" if confirmed else "stop_incomplete"
    message = "Self-check stopped." if confirmed else "Some checks may still be stopping. Try stopping again."
    progress.update(phase=status, message=message)
    if not session.get("deleting"):
        checkpoint_results(session_id, session)
        await archive_session(session_id, session)
    return {"status": status}


@app.post("/api/session/{session_id}/stop")
async def stop_session(session_id: str):
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    task = session.get("stop_task")
    if task is None or (task.done() and session.get("progress", {}).get("phase") != "stopped"):
        session["stopped"] = True
        task = session["stop_task"] = asyncio.create_task(stop_work(session_id, session))
    return await asyncio.shield(task)


@app.post("/api/identity/verify")
async def verify_identity(payload: IdentityRequest, request: Request):
    account = principal.get()
    if payload.use_test_email and not local_testing_allowed(request):
        raise HTTPException(403, "The email testing option is available on localhost only.")
    if account and payload.phone:
        raise HTTPException(403, "Remove the phone number to continue.")
    email_verified = account is not None and payload.email.casefold() == account.email.casefold()
    if account and not email_verified and not payload.use_test_email:
        raise HTTPException(403, "Use the verified email from your PrivacyGuard account.")
    session_id = str(uuid4())
    session = session_store.create(session_id, payload.model_dump(exclude={"use_test_email"}))
    session["use_test_email"] = bool(payload.use_test_email)
    if account:
        session.update(owner_id=account.id, owner_email=account.email, verified=True)
    update_progress(session, "ready", "Identity details recorded for this local session", 0)
    return {"verification_status": "email_verified" if email_verified else "self_attestation_required", "session_id": session_id}


@app.post("/api/name-variants")
async def suggest_name_variants(payload: NameRequest):
    return {"variants": name_variants(payload.name)}


@app.post("/api/safe-inspect")
async def safe_inspect(payload: InspectRequest):
    try:
        data = payload.content.encode() if payload.kind == "text" else base64.b64decode(payload.content, validate=True)
    except ValueError as error:
        raise HTTPException(400, "Invalid file data.") from error
    if not data or len(data) > 5_000_000:
        raise HTTPException(400, "Enter text or upload a file up to 5 MB.")
    args = {"kind": payload.kind, "content": base64.b64encode(data).decode(), "ocr": os.getenv("INSPECT_TESSERACT", "")}
    worker = Path(__file__).resolve().parents[2] / "services" / "safe_inspect" / "safe_inspect.py"
    environment = {key: value for key, value in os.environ.items() if key.lower() in {"path", "systemroot", "windir", "temp", "tmp"}}
    process = await asyncio.create_subprocess_exec(sys.executable, "-I", str(worker), env=environment,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        output, _ = await asyncio.wait_for(process.communicate(json.dumps(args).encode()), 15)
    except (TimeoutError, asyncio.CancelledError) as error:
        if process.returncode is None:
            process.kill()
        await process.wait()
        if isinstance(error, TimeoutError):
            raise HTTPException(408, "Message inspection timed out.") from error
        raise
    if process.returncode:
        raise HTTPException(400, "This message or image could not be decoded.")
    return json.loads(output)


@app.post("/api/discovery/idcrawl")
async def discover(payload: DiscoveryRequest, request: Request):
    if not payload.authorized_scope:
        raise HTTPException(403, "Confirm that you are checking your own accounts.")
    session = active_session(payload.session_id)
    session.setdefault("consents", {}).setdefault("discovery", True)
    guardian.check("discovery", session)
    state = session.get("discovery_state")
    retry_partial = payload.retry and state == "partial" and not session.get("selected_candidates")
    if "candidates" not in session or state == "failed" or retry_partial:
        await wait_for_task(session, start_task(session, "discovery", lambda: collect_candidates(session, payload.session_id)))
    if session["discovery_state"] == "failed":
        raise HTTPException(503, session["discovery_message"])
    candidates = session["candidates"]
    platforms = {candidate["platform"] for candidate in candidates}
    return {
        "candidates": [
            {**candidate, "facebook_verified": True}
            if candidate["platform"] == "Facebook" and facebook_ownership.is_verified(session, candidate) else candidate
            for candidate in candidates
        ],
        "locked_platform_ids": sorted(platforms),
        "scraper_platform_ids": sorted(platforms & SCRAPER_PLATFORMS),
        "facebook_verification_required": auth_enabled() and not (
            bool(session.get("use_test_email")) and local_testing_allowed(request)
        ),
        "local_testing": local_testing_allowed(request),
        "state": session["discovery_state"],
    }


async def collect_candidates(session: dict[str, Any], session_id: str) -> None:
    update_progress(session, "discovery", "Starting IDCrawl candidate discovery", 1, "IDCrawl", "running")

    def discovery_progress(update: dict) -> None:
        update_progress(
            session,
            "discovery",
            str(update.get("message", "IDCrawl is running")),
            int(update.get("percentage", 10)),
            "IDCrawl",
            str(update.get("phase", "running")),
        )

    discovery = await discover_idcrawl(session["identity"]["name"], session_id, discovery_progress)
    if discovery["state"] != "failed" or session.get("discovery_state") != "partial":
        session["candidates"] = discovery["candidates"]
        session["idcrawl_data"] = discovery.get("raw_data", {})
        session["discovery_state"] = discovery["state"]
        session["discovery_message"] = discovery.get("message", "")
    if session["discovery_state"] == "failed":
        update_progress(session, "failed", session["discovery_message"], 100, "IDCrawl", "failed")
    elif session["discovery_state"] == "partial":
        update_progress(session, "discovery_partial", "Some platforms took too long to respond.", 100, "IDCrawl", "partial")
    else:
        update_progress(session, "discovery_complete", f"IDCrawl found {len(discovery['candidates'])} social profiles", 100, "IDCrawl", "complete")


def facebook_candidate(session: dict, candidate_id: str) -> dict:
    candidate = next((row for row in session.get("candidates", [])
                      if row["id"] == candidate_id and row["platform"] == "Facebook"), None)
    if candidate is None:
        raise HTTPException(404, "This Facebook candidate is no longer available.")
    return candidate


@app.post("/api/candidates/facebook/start")
async def start_facebook_verification(payload: FacebookVerificationStart, request: Request, response: Response):
    if not (account := principal.get()):
        raise HTTPException(401, "Sign in to verify a Facebook candidate.")
    session = active_session(payload.session_id)
    candidate = facebook_candidate(session, payload.candidate_id)
    limits.check(("facebook_ownership", account.id), 12, 900)
    attempt, url = facebook_ownership.begin(payload.session_id, candidate, request)
    session.setdefault("facebook_attempts", {})[payload.candidate_id] = attempt
    response.headers["Cache-Control"] = "no-store"
    return {"authorization_url": url}


@app.post("/api/candidates/facebook/complete")
async def finish_facebook_verification(payload: FacebookVerificationFinish):
    if not (account := principal.get()):
        raise HTTPException(401, "Sign in to verify a Facebook candidate.")
    session_id, candidate_id = facebook_ownership.state_subject(payload.state)
    session = active_session(session_id)
    candidate = facebook_candidate(session, candidate_id)
    attempts = session.get("facebook_attempts", {})
    attempt = attempts.get(candidate_id)
    if (attempt is None or attempt.status != "pending" or attempt.expires_at <= time.monotonic()
            or not secrets.compare_digest(attempt.state.encode(), payload.state.encode())):
        raise HTTPException(400, "Facebook verification expired or was already used. Start a new verification.")
    attempt.status = "checking"
    try:
        if not payload.code:
            raise HTTPException(400, "Facebook sign-in was canceled or denied.")
        facebook_id = await facebook_ownership.verify_account(attempt, payload.code, candidate)
        if (active_session(session_id) is not session or attempts.get(candidate_id) is not attempt
                or facebook_candidate(session, candidate_id)["profile"] != candidate["profile"]):
            raise HTTPException(409, "The Facebook verification changed. Start a new verification.")
        facebook_ownership.claim(attempt.settings.app_id, facebook_id, account.id, attempt.profile)
        session.setdefault("facebook_verifications", {})[candidate_id] = {
            "app_id": attempt.settings.app_id, "facebook_app_scoped_id": facebook_id, "profile": candidate["profile"],
        }
    except HTTPException as error:
        attempt.status = "failed"
        attempt.message = str(error.detail)
        raise
    except asyncio.CancelledError:
        attempt.status = "failed"
        attempt.message = "Facebook verification was interrupted. Start a new verification."
        raise
    attempt.status = "verified"
    return {"verified": True}


@app.get("/api/session/{session_id}/facebook-verification/{candidate_id}")
async def facebook_verification_status(session_id: str, candidate_id: str, response: Response):
    session = active_session(session_id)
    candidate = facebook_candidate(session, candidate_id)
    response.headers["Cache-Control"] = "no-store"
    if facebook_ownership.is_verified(session, candidate):
        return {"status": "verified"}
    attempt = session.get("facebook_attempts", {}).get(candidate_id)
    if attempt is None:
        return {"status": "idle"}
    if attempt.status == "pending" and attempt.expires_at <= time.monotonic():
        return {"status": "failed", "message": "Facebook verification expired. Start a new verification."}
    return {"status": attempt.status, "message": attempt.message}


@app.post("/api/candidates/confirm")
async def confirm_candidates(payload: ConfirmationRequest, request: Request):
    if not payload.authorized_scope_confirmed:
        raise HTTPException(403, "Confirm that each selected account is yours.")
    session = active_session(payload.session_id)
    discovery = session.get("tasks", {}).get("discovery")
    if discovery is not None and not discovery.done():
        raise HTTPException(400, "Wait for profile discovery to finish before confirming accounts.")

    candidates = session.get("candidates", [])
    by_id = {candidate["id"]: candidate for candidate in candidates}
    if any(candidate_id not in by_id for candidate_id in payload.candidate_ids):
        raise HTTPException(400, "A selected account is not available any more. Only confirmed accounts are kept; run a new self-check to choose again.")

    selected = [by_id[candidate_id] for candidate_id in dict.fromkeys(payload.candidate_ids)]
    skip_facebook = payload.skip_facebook_verification_for_testing or (
        bool(session.get("use_test_email")) and local_testing_allowed(request)
    )
    if skip_facebook and not local_testing_allowed(request):
        raise HTTPException(403, "Skipping Facebook verification is available on localhost only.")
    if auth_enabled():
        facebook_ownership.require_verified(session, selected, testing=skip_facebook)
    session.setdefault("consents", {}).setdefault("social_scrape", True)
    filtered = filter_idcrawl_data(session.get("idcrawl_data", {}), selected)
    prune_session_files(payload.session_id, filtered)
    session["selected_candidates"] = selected
    session["skip_facebook_verification_for_testing"] = skip_facebook
    session["selected_platforms"] = sorted({candidate["platform"] for candidate in selected} & SCRAPER_PLATFORMS)
    session["candidates"] = selected
    session["idcrawl_data"] = filtered
    checkpoint_results(payload.session_id, session)
    update_progress(session, "accounts_confirmed", f"{len(selected)} profile(s) confirmed by self-attestation", 0)
    return {
        "confirmed_urls": [candidate["profile"] for candidate in selected],
        "confirmed_handles": [candidate["display_name"] for candidate in selected],
        "allowed_platform_ids": session["selected_platforms"],
        "ownership_status": "self_attested",
    }


@app.post("/api/search/platforms")
async def search_platforms(payload: PlatformSearchRequest, request: Request):
    session = active_session(payload.session_id)
    guardian.check("social_scrape", session)
    selected = session.get("selected_candidates", [])
    selected_platforms = set(session.get("selected_platforms", [])) & SCRAPER_PLATFORMS
    requested_platforms = set(payload.allowed_platform_ids)
    if not selected or not requested_platforms or not requested_platforms.issubset(selected_platforms):
        raise HTTPException(403, "Select and confirm your own accounts before running platform agents.")

    runnable = [candidate for candidate in selected if candidate["platform"] in requested_platforms]
    if auth_enabled():
        testing = (
            session.get("skip_facebook_verification_for_testing") or session.get("use_test_email")
        ) and local_testing_allowed(request)
        facebook_ownership.require_verified(session, runnable, testing=testing)
    task = start_task(session, "platforms", lambda: collect_platforms(session, runnable, sorted(requested_platforms), payload.session_id))
    return {"runs": await wait_for_task(session, task)}


async def collect_platforms(session: dict[str, Any], runnable: list[dict], platforms: list[str], session_id: str) -> list[dict]:
    update_progress(session, "platform_agents", "Starting selected platform agents", 0)

    def agent_progress(update: dict) -> None:
        update_progress(
            session,
            "platform_agents",
            str(update.get("message", "Platform agent running")),
            int(update.get("percentage", 0)),
            str(update.get("agent", "Platform agent")),
            str(update.get("state", "running")),
        )

    lock = getattr(app.state, "collection_lock", None)
    if lock is None:
        runs = await run_platforms(runnable, platforms, session_id, agent_progress)
    else:
        async with lock:
            runs = await run_platforms(runnable, platforms, session_id, agent_progress)
    session["agent_runs"] = runs
    session["platform_collection_done"] = True
    checkpoint_results(session_id, session)
    update_progress(session, "platform_agents_complete", "Selected platform agents finished", 75)
    await archive_session(session_id, session)
    return runs


def scan_jobs(request):
    account = principal.get()
    jobs = getattr(request.app.state, "jobs", None)
    if not account:
        raise HTTPException(403, "Sign in to manage scans.")
    if jobs is None:
        raise HTTPException(503, "Durable scan jobs are disabled.")
    return account, jobs


@app.post("/api/jobs", status_code=202)
async def enqueue_scan(request: Request, payload: JobRequest):
    account, jobs = scan_jobs(request)
    session = active_session(str(payload.session_id))
    guardian.check("social_scrape", session)
    selected = [row for row in session.get("selected_candidates", []) if row["platform"] in SCRAPER_PLATFORMS]
    if not selected or not session.get("consents", {}).get("social_scrape"):
        raise HTTPException(400, "Confirm and authorize your social profiles first.")
    if session["identity"]["email"].casefold() != account.email.casefold():
        raise HTTPException(403, "Use your verified account email to schedule a scan.")
    facebook_ownership.require_verified(session, selected)
    job_id = str(uuid4())
    template = {"identity": session["identity"], "owner_email": session.get("owner_email", session["identity"]["email"]),
                "selected_candidates": selected,
                "facebook_verifications": session.get("facebook_verifications", {}),
                "idcrawl_data": session.get("idcrawl_data", {}), "consents": session["consents"]}
    ciphertext = request.app.state.archive.encrypt(account.id, template, f"job:{job_id}")
    jobs.enqueue(job_id, account.id, ciphertext, payload.interval_days * 86400)
    return {"id": job_id, "state": "queued"}


@app.get("/api/jobs")
async def list_scans(request: Request):
    account, jobs = scan_jobs(request)
    return jobs.list(account.id)


@app.delete("/api/jobs/{job_id}")
async def cancel_scan(job_id: UUID, request: Request):
    account, jobs = scan_jobs(request)
    if not jobs.cancel(str(job_id), account.id):
        raise HTTPException(404, "Job not found.")
    return {"canceled": True}


async def run_jobs(application: FastAPI):
    jobs = application.state.jobs
    archive = application.state.archive
    while True:
        entry = jobs.claim()
        if entry is None:
            await asyncio.sleep(5)
            continue
        owner = entry["owner"]
        scan_id = entry["scan_id"]
        task = None
        try:
            template = archive.decrypt(owner, entry["payload"], f"job:{entry['id']}")
            user = await application.state.auth.call("GET", f"/admin/users/{owner}", admin=True)
            owner_email = template.get("owner_email", template["identity"]["email"])
            if (not user.get("email_confirmed_at") or user.get("email", "").casefold() != owner_email.casefold()
                    or template["identity"]["email"].casefold() != owner_email.casefold()):
                jobs.finish(entry, retry=False)
                continue
            selected = template["selected_candidates"]
            try:
                facebook_ownership.require_verified(template, selected)
            except HTTPException:
                jobs.finish(entry, retry=False)
                continue
            session = session_store.create(scan_id, template["identity"])
            session.update(template, owner_id=owner, verified=True)
            task = asyncio.create_task(collect_platforms(session, selected, sorted({row["platform"] for row in selected}), scan_id))
            session["tasks"] = {"platforms": task}
            while not task.done():
                await asyncio.wait({task}, timeout=LEASE / 4)
                if not jobs.renew(entry):
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    await stop_linkedin_runs(session)
                    break
            if task.cancelled():
                continue
            runs = task.result()
            if not any(run.get("state") in {"complete", "partial"} for run in runs):
                jobs.finish(entry)
                continue
            snapshot = json.loads(save_session_results(scan_id, session))
            data = [{key: row[key] for key in ("source", "profile", "records", "posts", "mentions", "actors") if key in row}
                    for row in snapshot["agent_runs"]]
            for row in data:
                if "actors" in row:
                    row["actors"] = [{"key": actor["key"], "records": actor["records"]} for actor in row["actors"]]
            jobs.finish(entry, digest(canonical_json(data)))
        except asyncio.CancelledError:
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            raise
        except (ArchiveError, HTTPException, KeyError, TypeError, ValueError, OSError) as error:
            logging.getLogger(__name__).warning("Scheduled scan attempt failed (%s).", type(error).__name__)
            jobs.finish(entry)


@app.post("/api/search/dorks")
async def search_dorks(payload: DorkSearchRequest):
    raise HTTPException(410, "Arbitrary identifier searches are disabled; use the self-check endpoint.")


@app.post("/api/search/exposure")
async def search_exposure(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")

    session = active_session(payload.session_id)
    session.setdefault("consents", {}).setdefault("public_search", True)
    guardian.check("public_search", session)
    if not session.get("search_completed"):
        await wait_for_task(session, start_exposure_task(payload.session_id, session))

    if session.get("search_error"):
        raise HTTPException(503, session["search_error"])
    findings = session["results"]
    return {"findings": findings, "exact_match_count": sum(item["exact_match"] is True for item in findings)}


async def _run_exposure_search(session: dict[str, Any]) -> None:
    if session.get("search_completed"):
        return
    update_progress(session, "public_search", "Searching public results for the submitted name and email", 5, "Serper", "running")

    def search_progress(update: dict) -> None:
        if "query_index" in update and "query_type" in update:
            queries = session.setdefault("search_queries", [])
            diagnostic = {
                "type": update["query_type"],
                "index": update["query_index"],
                "total": update.get("query_total", 0),
                "state": update.get("state", "running"),
                "message": update.get("message", ""),
            }
            if "result_count" in update:
                diagnostic["result_count"] = update["result_count"]
            existing = next((item for item in queries if item["index"] == diagnostic["index"] and item["type"] == diagnostic["type"]), None)
            if existing is None:
                queries.append(diagnostic)
            else:
                existing.update(diagnostic)
        update_progress(
            session,
            "public_search",
            str(update.get("message", "Searching public results")),
            int(update.get("percentage", 5)),
            "Serper",
            str(update.get("phase", "running")),
        )

    def synthetic_search():
        queries = build_queries(session["identity"])
        for index, (_, kind, _) in enumerate(queries, 1):
            search_progress({"message": "Mock search; no external request was made.", "query_type": kind,
                             "query_index": index, "query_total": len(queries), "state": "complete", "result_count": 0})
        return []

    mode = os.getenv("PUBLIC_SEARCH_MODE", "auto")
    try:
        findings = synthetic_search() if mode == "mock" else await search_self(session["identity"], search_progress)
    except ExposureSearchError as error:
        if mode == "auto" and not os.getenv("SEARCH_API_KEY") and str(error) == "The public-search provider is not configured.":
            findings = synthetic_search()
        else:
            session["search_error"] = str(error)
            update_progress(session, "public_search_failed", str(error), 100, "Serper", "failed")
            raise
    session["results"] = findings
    session["search_completed"] = True
    session.pop("search_error", None)
    update_progress(session, "public_search_complete", f"Public search complete ({len(findings)} result(s))", 100, "Serper", "complete")


def start_exposure_task(session_id: str, session: dict[str, Any]) -> asyncio.Task:
    async def run_and_retain_error() -> None:
        try:
            await _run_exposure_search(session)
        except ExposureSearchError:
            pass
        finally:
            if not session.get("deleting"):
                checkpoint_results(session_id, session)
                if not session.get("stopped"):
                    await archive_session(session_id, session)

    session["search_started"] = True
    return start_task(session, "exposure", run_and_retain_error)


@app.post("/api/search/exposure/start")
async def start_exposure_search(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")
    session = active_session(payload.session_id)
    session.setdefault("consents", {}).setdefault("public_search", True)
    guardian.check("public_search", session)
    task = session.get("tasks", {}).get("exposure")
    if session.get("search_completed") or (task is not None and not task.done()):
        return {"status": "already_running" if not session.get("search_completed") else "complete"}
    start_exposure_task(payload.session_id, session)
    return {"status": "started"}


@app.get("/api/results/{session_id}")
async def get_results(session_id: str, view: Literal["full", "page"] = "full"):
    session = owned_session(session_id)
    summary = results_summary(session) if session else json.loads((await archived_snapshot(session_id))[1])
    return results_page(summary) if view == "page" else summary


async def archived_snapshot(session_id):
    account = principal.get()
    archive = getattr(app.state, "archive", None)
    if account and archive:
        try:
            scan_id = str(UUID(session_id))
            if saved := await archive.snapshot(scan_id, account.id, results_path(scan_id).parent.name):
                return saved
        except ValueError:
            pass
        except ArchiveError as error:
            raise HTTPException(503, "The archive could not be read.") from error
    raise HTTPException(404, "Session not found.")


@app.get("/api/results/{session_id}/json")
async def download_results_json(session_id: str):
    session = owned_session(session_id)
    try:
        content = save_session_results(session_id, session) if session else (await archived_snapshot(session_id))[1]
    except (OSError, ValueError, TypeError) as error:
        raise HTTPException(503, "Session results could not be saved as JSON.") from error
    return Response(content, media_type="application/json", headers={
        "Content-Disposition": 'attachment; filename="privacyguard-results.json"',
    })


@app.get("/api/results/{session_id}/raw-captures", response_model=list[RawCaptureV2])
async def get_raw_captures(session_id: str):
    session = owned_session(session_id)
    if session is None:
        row, content = await archived_snapshot(session_id)
        return raw_captures(session_id, row["user_id"], row["created_at"], json.loads(content))
    snapshot = json.loads(save_session_results(session_id, session))
    return raw_captures(session_id, session.get("owner_id", LOCAL_USER), session["created_at"], snapshot)


@app.get("/api/results/{session_id}/inventory")
async def get_inventory(session_id: str):
    session = owned_session(session_id)
    if session:
        snapshot = {"agent_runs": session.get("agent_runs", []), "selected_candidates": session.get("selected_candidates", [])}
    else:
        snapshot = json.loads((await archived_snapshot(session_id))[1])
    return {"accounts": account_inventory(snapshot)}


@app.get("/api/results/{session_id}/archive")
async def get_archive_status(session_id: str, request: Request):
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    archive = request.app.state.archive
    row = await archive.store.get(session_id, session.get("owner_id", LOCAL_USER))
    return {"mode": "supabase" if archive.remote else "mock", "state": session.get("archive_state", "pending"),
            "error": row["archive_error"] if row else None,
            "excluded_files": row["excluded_files"] if row else [], "verified_files": len(row["file_manifest"]) if row and row["archive_state"] == "complete" else 0}


@app.get("/api/me/scans")
async def my_scans(request: Request):
    if not (account := principal.get()):
        raise HTTPException(403, "Sign in to view account scans.")
    try:
        rows = await request.app.state.archive.store.for_owner(account.id)
    except ArchiveError as error:
        raise HTTPException(503, "The archive could not be read.") from error
    return {"scans": [{"id": row["id"], "created_at": row["created_at"], "expires_at": row["expires_at"],
                       "archive_state": row["archive_state"]} for row in rows]}


@app.get("/api/admin/summary")
async def admin_summary():
    account = principal.get()
    if not account or account.role != "admin":
        raise HTTPException(403, "Administrator access is required.")
    return {"active_scans": len(session_store._sessions),
            "archive_failures": sum(session.get("archive_state") == "failed" for session in session_store._sessions.values())}


@app.delete("/api/me/data")
async def delete_account_data(request: Request):
    if not (account := principal.get()):
        raise HTTPException(403, "Sign in to remove account data.")
    archive = request.app.state.archive
    try:
        if jobs := request.app.state.jobs:
            jobs.purge(account.id)
        for session_id, session in list(session_store._sessions.items()):
            if session.get("owner_id") == account.id:
                await delete_session(session_id)
        for row in await archive.store.for_owner(account.id):
            await archive.delete(row["id"], account.id)
        facebook_ownership.purge(account.id)
        await request.app.state.auth.call("DELETE", f"/admin/users/{account.id}", admin=True)
    except ArchiveError as error:
        raise HTTPException(503, "Account data could not be deleted. Try again.") from error
    response = JSONResponse({"deleted": True})
    from .services.auth import ACCESS, REFRESH

    response.delete_cookie(ACCESS)
    response.delete_cookie(REFRESH)
    return response


@app.get("/api/me/export")
async def export_account_data(request: Request):
    if not (account := principal.get()):
        raise HTTPException(403, "Sign in to export account data.")
    store = request.app.state.archive.store
    output = TemporaryFile()
    try:
        with ZipFile(output, "w") as archive:
            archive.writestr("account.json", json.dumps({"id": account.id, "email": account.email, "age_verified": account.age_verified}))
            for row in await store.for_owner(account.id):
                if row["archive_state"] != "complete" or datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
                    continue
                folder = results_path(row["id"]).parent.name
                for key, sha256 in row["file_manifest"].items():
                    parts = key.split("/")
                    if parts[0] != folder or any(part in {"", ".", ".."} or "\\" in part or ":" in part for part in parts):
                        raise ArchiveError("Invalid archived object name.")
                    content = await store.download(key)
                    if digest(content) != sha256:
                        raise ArchiveError("An archived file failed SHA-256 verification.")
                    archive.writestr(key, content)
    except (ArchiveError, OSError, ValueError) as error:
        output.close()
        raise HTTPException(503, "The account export could not be prepared.") from error
    output.seek(0)

    def chunks():
        with output:
            while block := output.read(1024 * 1024):
                yield block

    return StreamingResponse(chunks(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="privacyguard-account.zip"',
    })


_ILLEGAL_XLSX_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_XLSX_CELL_LIMIT = 32000  # Excel hard limit is 32767 characters per cell


def excel_cell(value: Any) -> Any:
    """Make any scraped value safe to write to an .xlsx cell without losing it silently."""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str):
        value = _ILLEGAL_XLSX_CHARS.sub("", value)
        if len(value) > _XLSX_CELL_LIMIT:
            value = value[:_XLSX_CELL_LIMIT] + " [cut: cell too long for Excel]"
        if value.startswith("="):
            value = "'" + value
    return value


def append_records(
    sheet, records: list[dict[str, Any]], *,
    link_columns: tuple[str, ...] = (), column_labels: dict[str, str] | None = None,
) -> None:
    columns = list(dict.fromkeys(key for record in records for key in record))
    if not columns:
        sheet.append(["No records"])
        return
    labels = column_labels or {}
    sheet.append([labels.get(column, column) for column in columns])
    for record in records:
        values = []
        for column in columns:
            values.append(excel_cell(record.get(column)))
        sheet.append(values)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    if link_columns:
        for index, column in enumerate(columns, 1):
            if column not in link_columns:
                continue
            for (link,) in sheet.iter_rows(min_row=2, min_col=index, max_col=index):
                try:
                    parsed = urlparse(link.value) if isinstance(link.value, str) else None
                    if parsed and parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username:
                        link.hyperlink = link.value
                        link.style = "Hyperlink"
                except ValueError:
                    continue


_INTERACTION_COLUMNS = [
    "source_url", "post_author", "post_author_url", "post_text", "post_images_local", "comment_text", "comment_time",
    "comment_url", "comment_images_local", "post_images", "comment_images", "comment_raw",
]


def interaction_rows(rows: list[dict]) -> list[dict]:
    """Readable Excel rows: fixed column order, image lists one link/path per line."""
    out = []
    for row in rows:
        out.append({
            column: "\n".join(map(str, row.get(column))) if isinstance(row.get(column), list) else row.get(column, "")
            for column in _INTERACTION_COLUMNS
        })
    return out


def create_unique_sheet(workbook: Workbook, name: str):
    base = name[:31]
    candidate = base
    index = 2
    while candidate in workbook.sheetnames:
        suffix = f" {index}"
        candidate = f"{base[:31 - len(suffix)]}{suffix}"
        index += 1
    return workbook.create_sheet(candidate)


def append_idcrawl_results(sheet, data: dict, chosen: list[dict]) -> None:
    retained = filter_idcrawl_data(data, chosen)
    profiles = {profile["url"]: profile for profile in retained["profiles"]}
    rows = []
    for candidate in chosen:
        url = candidate["profile"]
        profile = profiles.get(url, {})
        rows.append({
            "result_type": "Confirmed profile",
            "platform": candidate["platform"],
            "name": candidate.get("display_name") or profile.get("name"),
            "url": url,
            "profile_picture_url": candidate.get("image_url") or profile.get("imageUrl"),
            "confidence": candidate.get("confidence"),
            "headline": candidate.get("headline") or profile.get("headline"),
            "followers": profile.get("followers"),
            "bio": profile.get("bio"),
        })

    for key, label in (("interactions", "Interaction"), ("other_links", "Web link")):
        rows.extend({"result_type": label, **record} for record in retained[key])
    for section, value in retained["sections"].items():
        if section == "Alumni" or not isinstance(value, dict):
            continue
        rows.extend(
            {"result_type": section, **(item if isinstance(item, dict) else {"result": item})}
            for item in value.get("items", [])
            if isinstance(item, (dict, str, int, float))
        )

    append_records(sheet, rows, link_columns=("url", "profile_picture_url"))


@app.get("/api/results/{session_id}/workbook")
async def download_workbook(session_id: str):
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")

    workbook = Workbook()
    idcrawl_sheet = workbook.active
    idcrawl_sheet.title = "Confirmed Profiles"
    chosen = session.get("selected_candidates", [])
    append_idcrawl_results(idcrawl_sheet, session.get("idcrawl_data", {}), chosen)
    append_records(workbook.create_sheet("Public Search"), session.get("results", []))

    root = Path(__file__).resolve().parents[2]
    for run in session.get("agent_runs", []):
        if run.get("source") == "instagram":
            profile = run.get("profile_data", {})
            profile_rows = [{"Field": key.replace("_", " ").capitalize(), "Value": value} for key, value in profile.items()]
            if run.get("message"):
                profile_rows.append({"Field": "Status", "Value": run["message"]})
            append_records(create_unique_sheet(workbook, "Instagram Profile"), profile_rows, link_columns=("Value",))
            append_records(create_unique_sheet(workbook, "Instagram Posts"), run.get("records", []), link_columns=("url",),
                           column_labels={"url": "Post link", "date": "Date (UTC)", "image_urls": "Image links",
                                          "caption": "Caption", "accessibility_text": "Image description"})
            append_records(create_unique_sheet(workbook, "Instagram Images"), run.get("images", []),
                           link_columns=("post_url", "image_url"),
                           column_labels={"post_url": "Source", "image_url": "Image link", "file": "Downloaded file"})
        elif run.get("source") == "apify":
            sheet = create_unique_sheet(workbook, "LinkedIn Profile")
            records = run.get("records", [])
            append_records(sheet, [record for record in records if isinstance(record, dict)])
            for actor in run.get("actors", []):
                actor_records = [record for record in actor.get("records", []) if isinstance(record, dict)]
                actor_sheet = create_unique_sheet(workbook, str(actor.get("label", "LinkedIn Activity")))
                if actor.get("key") == "interactions" or actor.get("label") == "LinkedIn Interactions":
                    append_records(actor_sheet, [linkedin_interaction_row(record) for record in actor_records],
                                   link_columns=("post_owner_linkedin_url", "post_linkedin_url"),
                                   column_labels={"post_owner_name": "Post owner name", "post_caption": "Post caption"})
                elif actor.get("key") == "posts" or actor.get("label") == "LinkedIn Posts":
                    actor_records = filter_linkedin_post_records(actor_records)
                    append_records(actor_sheet, [record for record in actor_records if record.get("type") != "comment"])
                    comment_sheet = create_unique_sheet(workbook, "LinkedIn Post Comments")
                    append_records(
                        comment_sheet, linkedin_post_comment_rows(actor_records), link_columns=("post_url", "comment_url"),
                        column_labels={"commenter_name": "Commenter name", "comment_text": "Comment",
                                       "comment_date": "Date", "post_url": "Post", "comment_url": "Comment link"},
                    )
                else:
                    append_records(actor_sheet, actor_records)
        elif run.get("source") == "facebook":
            copied = False
            output_file = run.get("output_file")
            if isinstance(output_file, str):
                source_path = (root / output_file).resolve()
                if root in source_path.parents and source_path.is_file():
                    source_workbook = load_workbook(source_path, read_only=True, data_only=True)
                    for source_sheet in source_workbook.worksheets:
                        target = create_unique_sheet(workbook, f"FB {source_sheet.title}")
                        for row in source_sheet.iter_rows(values_only=True):
                            target.append([excel_cell(cell) for cell in row])
                        target.freeze_panes = "A2"
                    source_workbook.close()
                    copied = True
            if not copied:
                sheet = create_unique_sheet(workbook, "Facebook Profile")
                profile = run.get("profile_data", {})
                append_records(sheet, [{"field": key, "value": value} for key, value in profile.items()] if isinstance(profile, dict) else [])
            dork = run.get("dork")
            if isinstance(dork, dict) and "previews" in dork:
                cleaned = clean_previews(dork["previews"], session["identity"]["name"])
                usable = [row for row in cleaned if row["type"] != "no_preview"]
                no_preview = [row for row in cleaned if row["type"] == "no_preview"]
                labels = {"group_or_page_name": "Group or page name", "raw_snippet": "Result text"}
                append_records(create_unique_sheet(workbook, "Facebook Mentions"), usable, column_labels=labels, link_columns=("url",))
                append_records(create_unique_sheet(workbook, "Facebook Links to Review"), no_preview, column_labels=labels, link_columns=("url",))
            elif isinstance(dork, dict):
                found = run.get("interactions", [])
                append_records(create_unique_sheet(workbook, "FB Interactions"), interaction_rows(found))
                append_records(create_unique_sheet(workbook, "Facebook Links Checked"), [
                    {"url": item.get("url"), "status": item.get("status")} for item in dork.get("checked", [])
                ])

    for sheet in workbook.worksheets:
        if sheet.max_column:
            for column in sheet.columns:
                letter = column[0].column_letter
                max_length = min(60, max((len(str(cell.value or "")) for cell in column[:100]), default=12))
                sheet.column_dimensions[letter].width = max(12, max_length + 2)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="privacyguard-results.xlsx"'},
    )


@app.get("/api/results/{session_id}/instagram-images")
def download_instagram_images(session_id: str):
    session = owned_session(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    root = Path(__file__).resolve().parents[2]
    session_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    session_root = (root / "fb_output" / "sessions" / session_key / "instagram").resolve()
    bundle = TemporaryFile()
    try:
        with ZipFile(bundle, "w") as archive:
            for index, run in enumerate(session.get("agent_runs", []), 1):
                if run.get("source") != "instagram" or not run.get("image_count"):
                    continue
                output = (root / run["output_file"]).resolve().parent
                images = (output / "images").resolve()
                if session_root not in output.parents or images.parent != output:
                    continue
                for row in run["images"]:
                    if not row.get("file"):
                        continue
                    image = (output / row["file"]).resolve()
                    if image.parent == images and image.is_file():
                        archive.write(image, arcname=f"instagram-{index}/images/{image.name}")
            count = len(archive.namelist())
        if not count:
            raise HTTPException(404, "No Instagram images are available to download.")
        bundle.seek(0)
    except BaseException:
        bundle.close()
        raise

    def chunks():
        with bundle:
            while data := bundle.read(64 * 1024):
                yield data

    return StreamingResponse(chunks(), media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="instagram-images.zip"'})


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str):
    session = owned_session(session_id)
    archive = getattr(app.state, "archive", None)
    account = principal.get()
    if session is None and not (archive and account and await archive.store.get(session_id, account.id)):
        raise HTTPException(404, "Session not found.")
    if session and (session.get("tasks") or session.get("linkedin_run_files")):
        session["deleting"] = True
        status = await stop_session(session_id)
        if status["status"] != "stopped":
            raise HTTPException(503, "The scan is still stopping. Try deletion again.")
    if archive:
        try:
            await archive.delete(session_id, account.id if account else LOCAL_USER)
        except ArchiveError as error:
            raise HTTPException(503, "The archive could not be deleted. Try again.") from error
    session_store.clear(session_id)
    return {"cleared": True}
