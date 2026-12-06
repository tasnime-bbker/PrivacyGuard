from __future__ import annotations

import asyncio
import hashlib
import json
import re
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any, Callable, Coroutine
from urllib.parse import urlparse
from uuid import uuid4
from zipfile import ZipFile

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, EmailStr, Field, field_validator
from dotenv import load_dotenv

from .agents.google_dork_agent import ExposureSearchError, search_self
from .agents.idcrawl_agent import discover as discover_idcrawl, filter_idcrawl_data, prune_session_files
from .agents.platform_agents import (
    SCRAPER_PLATFORMS, filter_linkedin_post_records, linkedin_interaction_row, linkedin_post_comment_rows,
    run_platforms, stop_linkedin_runs,
)
from .services.preview_cleaner import clean_previews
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


class PlatformSearchRequest(BaseModel):
    session_id: str
    allowed_platform_ids: list[str]


class DorkSearchRequest(BaseModel):
    identifiers: list[str]
    query_set: list[str]


class ExposureSearchRequest(BaseModel):
    session_id: str
    consent: bool


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_c_db()
    yield
    session_store._sessions.clear()


app = FastAPI(title="privacyGuard API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "chrome-extension://*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(c_auth.router)
app.include_router(c_letters.router)
app.include_router(c_reports.router)
app.include_router(c_forms.router)
app.include_router(c_tutor.router)
app.include_router(c_simulation.router)
app.include_router(c_fraud.router)
app.include_router(c_compliance.router)


@app.get("/api/v1/health")
async def c_health():
    return {
        "status": "ok",
        "service": "privacyguard-c0-c8",
        "supabase_configured": is_supabase_configured(),
        "database_backend": "postgresql" if "postgresql" in c_settings.resolved_database_url else "sqlite_dev",
    }


@app.exception_handler(HTTPException)
async def http_error_handler(_, exc: HTTPException):
    from fastapi.responses import JSONResponse

    code = {400: "INVALID_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 409: "CHECK_STOPPED", 429: "RATE_LIMITED", 503: "UNAVAILABLE"}.get(exc.status_code, "REQUEST_FAILED")
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": str(exc.detail)}})


@app.get("/api/health")
async def health():
    import os

    return {"status": "ok", "services": {"fastapi": "ok", "session_store": "memory", "serper": "configured" if os.environ.get("SEARCH_API_KEY") else "missing_key"}}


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
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    progress = session.get("progress", {"phase": "idle", "message": "Ready", "percentage": 0, "agents": []})
    return {**progress, "active": any(not task.done() for task in session.get("tasks", {}).values())}


def active_session(session_id: str) -> dict[str, Any]:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    if session.get("stopped"):
        raise HTTPException(409, "This self-check was stopped.")
    return session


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
        raise
    if session.get("stopped"):
        raise HTTPException(409, "This self-check was stopped.")
    return result


async def stop_work(session: dict[str, Any]) -> dict[str, str]:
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
    return {"status": status}


@app.post("/api/session/{session_id}/stop")
async def stop_session(session_id: str):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    task = session.get("stop_task")
    if task is None or (task.done() and session.get("progress", {}).get("phase") != "stopped"):
        session["stopped"] = True
        task = session["stop_task"] = asyncio.create_task(stop_work(session))
    return await asyncio.shield(task)


@app.post("/api/identity/verify")
async def verify_identity(payload: IdentityRequest):
    session_id = str(uuid4())
    session = session_store.create(session_id, payload.model_dump())
    update_progress(session, "ready", "Identity details recorded for this local session", 0)
    return {"verification_status": "self_attestation_required", "session_id": session_id}


@app.post("/api/discovery/idcrawl")
async def discover(payload: DiscoveryRequest):
    if not payload.authorized_scope:
        raise HTTPException(403, "Confirm that you are checking your own accounts.")
    session = active_session(payload.session_id)
    state = session.get("discovery_state")
    retry_partial = payload.retry and state == "partial" and not session.get("selected_candidates")
    if "candidates" not in session or state == "failed" or retry_partial:
        await wait_for_task(session, start_task(session, "discovery", lambda: collect_candidates(session, payload.session_id)))
    if session["discovery_state"] == "failed":
        raise HTTPException(503, session["discovery_message"])
    candidates = session["candidates"]
    platforms = {candidate["platform"] for candidate in candidates}
    return {
        "candidates": candidates,
        "locked_platform_ids": sorted(platforms),
        "scraper_platform_ids": sorted(platforms & SCRAPER_PLATFORMS),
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


@app.post("/api/candidates/confirm")
async def confirm_candidates(payload: ConfirmationRequest):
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
    filtered = filter_idcrawl_data(session.get("idcrawl_data", {}), selected)
    prune_session_files(payload.session_id, filtered)
    session["selected_candidates"] = selected
    session["selected_platforms"] = sorted({candidate["platform"] for candidate in selected} & SCRAPER_PLATFORMS)
    session["candidates"] = selected
    session["idcrawl_data"] = filtered
    update_progress(session, "accounts_confirmed", f"{len(selected)} profile(s) confirmed by self-attestation", 0)
    return {
        "confirmed_urls": [candidate["profile"] for candidate in selected],
        "confirmed_handles": [candidate["display_name"] for candidate in selected],
        "allowed_platform_ids": session["selected_platforms"],
        "ownership_status": "self_attested",
    }


@app.post("/api/search/platforms")
async def search_platforms(payload: PlatformSearchRequest):
    session = active_session(payload.session_id)
    selected = session.get("selected_candidates", [])
    selected_platforms = set(session.get("selected_platforms", [])) & SCRAPER_PLATFORMS
    requested_platforms = set(payload.allowed_platform_ids)
    if not selected or not requested_platforms or not requested_platforms.issubset(selected_platforms):
        raise HTTPException(403, "Select and confirm your own accounts before running platform agents.")

    runnable = [candidate for candidate in selected if candidate["platform"] in requested_platforms]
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

    runs = await run_platforms(runnable, platforms, session_id, agent_progress)
    session["agent_runs"] = runs
    update_progress(session, "platform_agents_complete", "Selected platform agents finished", 75)
    return runs


@app.post("/api/search/dorks")
async def search_dorks(payload: DorkSearchRequest):
    raise HTTPException(410, "Arbitrary identifier searches are disabled; use the self-check endpoint.")


@app.post("/api/search/exposure")
async def search_exposure(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")

    session = active_session(payload.session_id)
    if not session.get("search_completed"):
        await wait_for_task(session, start_exposure_task(session))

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

    try:
        findings = await search_self(session["identity"], search_progress)
    except ExposureSearchError as error:
        session["search_error"] = str(error)
        update_progress(session, "public_search_failed", str(error), 100, "Serper", "failed")
        raise
    session["results"] = findings
    session["search_completed"] = True
    session.pop("search_error", None)
    update_progress(session, "public_search_complete", f"Public search complete ({len(findings)} result(s))", 100, "Serper", "complete")


def start_exposure_task(session: dict[str, Any]) -> asyncio.Task:
    async def run_and_retain_error() -> None:
        try:
            await _run_exposure_search(session)
        except ExposureSearchError:
            pass

    session["search_started"] = True
    return start_task(session, "exposure", run_and_retain_error)


@app.post("/api/search/exposure/start")
async def start_exposure_search(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")
    session = active_session(payload.session_id)
    task = session.get("tasks", {}).get("exposure")
    if session.get("search_completed") or (task is not None and not task.done()):
        return {"status": "already_running" if not session.get("search_completed") else "complete"}
    start_exposure_task(session)
    return {"status": "started"}


@app.get("/api/results/{session_id}")
async def get_results(session_id: str):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    sources = (["Serper"] if session["results"] else []) + [run["source"] for run in session.get("agent_runs", [])]
    search_status = "complete" if session.get("search_completed") else "stopped" if session.get("stopped") else "failed" if session.get("search_error") else "running" if session.get("search_started") else "not_started"
    return {
        "results": session["results"],
        "sources": sources,
        "agent_runs": session.get("agent_runs", []),
        "search_status": search_status,
        "search_error": session.get("search_error"),
        "search_queries": session.get("search_queries", []),
    }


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
        if not isinstance(value, dict):
            continue
        rows.extend(
            {"result_type": section, **(item if isinstance(item, dict) else {"result": item})}
            for item in value.get("items", [])
            if isinstance(item, (dict, str, int, float))
        )

    append_records(sheet, rows, link_columns=("url", "profile_picture_url"))


@app.get("/api/results/{session_id}/workbook")
async def download_workbook(session_id: str):
    session = session_store.get(session_id)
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
    session = session_store.get(session_id)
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
    session = session_store.get(session_id)
    if session and (session.get("tasks") or session.get("linkedin_run_files")):
        await stop_session(session_id)
    session_store.clear(session_id)
    return {"cleared": True}
