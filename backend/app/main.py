from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, EmailStr, Field, field_validator
from dotenv import load_dotenv

from .agents.google_dork_agent import ExposureSearchError, search_self
from .agents.idcrawl_agent import discover as discover_idcrawl, filter_idcrawl_data, prune_session_files
from .agents.platform_agents import run_platforms
from .services.session_store import session_store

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
    yield
    session_store._sessions.clear()


app = FastAPI(title="privacyGuard API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_error_handler(_, exc: HTTPException):
    from fastapi.responses import JSONResponse

    code = {400: "INVALID_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 429: "RATE_LIMITED", 503: "UNAVAILABLE"}.get(exc.status_code, "REQUEST_FAILED")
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
    return session.get("progress", {"phase": "idle", "message": "Ready", "percentage": 0, "agents": []})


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
    session = session_store.get(payload.session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    if "candidates" not in session or session.get("discovery_state") == "failed":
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

        discovery = await discover_idcrawl(session["identity"]["name"], payload.session_id, discovery_progress)
        session["candidates"] = discovery["candidates"]
        session["idcrawl_data"] = discovery.get("raw_data", {})
        session["discovery_state"] = discovery["state"]
        session["discovery_message"] = discovery.get("message", "")
    if session["discovery_state"] == "failed":
        update_progress(session, "failed", session["discovery_message"], 100, "IDCrawl", "failed")
        raise HTTPException(503, session["discovery_message"])
    candidates = session["candidates"]
    update_progress(session, "discovery_complete", f"IDCrawl found {len(candidates)} supported profiles", 100, "IDCrawl", "complete")
    return {
        "candidates": candidates,
        "locked_platform_ids": sorted({candidate["platform"] for candidate in candidates}),
        "state": session["discovery_state"],
    }


@app.post("/api/candidates/confirm")
async def confirm_candidates(payload: ConfirmationRequest):
    if not payload.authorized_scope_confirmed:
        raise HTTPException(403, "Confirm that each selected account is yours.")
    session = session_store.get(payload.session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")

    candidates = session.get("candidates", [])
    by_id = {candidate["id"]: candidate for candidate in candidates}
    if any(candidate_id not in by_id for candidate_id in payload.candidate_ids):
        raise HTTPException(400, "A selected account is not available any more. Only confirmed accounts are kept; run a new self-check to choose again.")

    selected = [by_id[candidate_id] for candidate_id in dict.fromkeys(payload.candidate_ids)]
    filtered = filter_idcrawl_data(session.get("idcrawl_data", {}), selected)
    prune_session_files(payload.session_id, filtered)
    session["selected_candidates"] = selected
    session["selected_platforms"] = sorted({candidate["platform"] for candidate in selected})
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
    session = session_store.get(payload.session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    selected = session.get("selected_candidates", [])
    selected_platforms = set(session.get("selected_platforms", []))
    requested_platforms = set(payload.allowed_platform_ids)
    if not selected or not requested_platforms or not requested_platforms.issubset(selected_platforms):
        raise HTTPException(403, "Select and confirm your own accounts before running platform agents.")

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

    runs = await run_platforms(selected, sorted(requested_platforms), payload.session_id, agent_progress)
    session["agent_runs"] = runs
    update_progress(session, "platform_agents_complete", "Selected platform agents finished", 75)
    return {"runs": runs}


@app.post("/api/search/dorks")
async def search_dorks(payload: DorkSearchRequest):
    raise HTTPException(410, "Arbitrary identifier searches are disabled; use the self-check endpoint.")


@app.post("/api/search/exposure")
async def search_exposure(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")

    session = session_store.get(payload.session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    task = session.get("exposure_task")
    try:
        if task is not None and not task.done():
            await task
        elif not session.get("search_completed"):
            await _run_exposure_search(session)
    except ExposureSearchError as error:
        raise HTTPException(503, str(error)) from error

    if session.get("search_error"):
        raise HTTPException(503, session["search_error"])
    findings = session["results"]
    return {"findings": findings, "exact_match_count": sum(item["exact_match"] is True for item in findings)}


async def _run_exposure_search(session: dict[str, Any]) -> None:
    if session.get("search_completed"):
        return
    update_progress(session, "public_search", "Searching public results for the full name and submitted contact details", 5, "Serper", "running")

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


@app.post("/api/search/exposure/start")
async def start_exposure_search(payload: ExposureSearchRequest):
    if not payload.consent:
        raise HTTPException(403, "Confirm that these identifiers belong to you before searching.")
    session = session_store.get(payload.session_id)
    if session is None:
        raise HTTPException(404, "Self-check session not found.")
    task = session.get("exposure_task")
    if session.get("search_completed") or (task is not None and not task.done()):
        return {"status": "already_running" if not session.get("search_completed") else "complete"}

    async def run_and_retain_error() -> None:
        try:
            await _run_exposure_search(session)
        except ExposureSearchError:
            pass

    session["search_started"] = True
    session["exposure_task"] = asyncio.create_task(run_and_retain_error())
    return {"status": "started"}


@app.get("/api/results/{session_id}")
async def get_results(session_id: str):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")
    sources = (["Serper"] if session["results"] else []) + [run["source"] for run in session.get("agent_runs", [])]
    search_status = "complete" if session.get("search_completed") else "failed" if session.get("search_error") else "running" if session.get("search_started") else "not_started"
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
    return value


def append_records(sheet, records: list[dict[str, Any]]) -> None:
    columns = list(dict.fromkeys(key for record in records for key in record))
    if not columns:
        sheet.append(["No records"])
        return
    sheet.append(columns)
    for record in records:
        values = []
        for column in columns:
            values.append(excel_cell(record.get(column)))
        sheet.append(values)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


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


@app.get("/api/results/{session_id}/workbook")
async def download_workbook(session_id: str):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(404, "Transient session not found")

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Source", "Status", "Records", "Details"])

    # Only the accounts the user confirmed as their own; every other candidate is discarded.
    chosen = session.get("selected_candidates", [])
    candidate_sheet = workbook.create_sheet("IDCrawl Candidates")
    append_records(candidate_sheet, chosen)
    summary.append(["IDCrawl chosen profiles", session.get("discovery_state", "not run"), len(chosen), "Accounts confirmed as yours"])

    idcrawl_data = session.get("idcrawl_data", {})
    if "interactions" not in idcrawl_data:  # public-search-only path: nothing was confirmed yet
        idcrawl_data = filter_idcrawl_data(idcrawl_data, chosen)
    for sheet_name, key, description in (
        ("IDCrawl Interactions", "interactions", "Posts, photos and videos tied to your chosen accounts"),
        ("IDCrawl Other Profiles", "other_profiles", "Other platforms found for the name"),
        ("IDCrawl Other Links", "other_links", "Other web pages found for the name"),
    ):
        records = idcrawl_data.get(key, [])
        append_records(create_unique_sheet(workbook, sheet_name), records)
        summary.append([sheet_name, "complete", len(records), description])

    idcrawl_sections = idcrawl_data.get("sections", {})
    for section_name, section_data in idcrawl_sections.items():
        if not isinstance(section_data, dict):
            continue
        items = section_data.get("items", [])
        records = [item if isinstance(item, dict) else {"result": item} for item in items if isinstance(item, (dict, str, int, float))]
        sheet = create_unique_sheet(workbook, f"IDCrawl {section_name}")
        append_records(sheet, records)
        summary.append([f"IDCrawl {section_name}", "complete", len(records), "Additional search results"])

    findings = session.get("results", [])
    search_sheet = workbook.create_sheet("Serper Search")
    append_records(search_sheet, findings)
    search_status = "complete" if session.get("search_completed") else "failed" if session.get("search_error") else "running" if session.get("search_started") else "not run"
    summary.append(["Serper", search_status, len(findings), session.get("search_error", "Public search findings")])
    query_sheet = workbook.create_sheet("Serper Queries")
    append_records(query_sheet, session.get("search_queries", []))

    root = Path(__file__).resolve().parents[2]
    for run in session.get("agent_runs", []):
        platform = run.get("platform", "Agent")
        if run.get("source") == "apify":
            sheet = create_unique_sheet(workbook, "LinkedIn Apify")
            records = run.get("records", [])
            append_records(sheet, [record for record in records if isinstance(record, dict)])
            summary.append(["LinkedIn Apify", run.get("state", "unknown"), len(records), run.get("message", "Profile actor records")])
            for actor in run.get("actors", []):
                actor_records = [record for record in actor.get("records", []) if isinstance(record, dict)]
                append_records(create_unique_sheet(workbook, str(actor.get("label", "LinkedIn actor"))), actor_records)
                summary.append([actor.get("label", "LinkedIn actor"), "complete", len(actor_records), "Apify actor records"])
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
            summary.append([platform, run.get("state", "unknown"), "see Facebook sheets", run.get("message", "Profile, posts, albums, and photos")])
            dork = run.get("dork")
            if isinstance(dork, dict):
                found = run.get("interactions", [])
                append_records(create_unique_sheet(workbook, "FB Interactions"), interaction_rows(found))
                summary.append(["FB Interactions", dork.get("state", "unknown"), len(found), f"Comments written by your account on other posts; {dork.get('query', '')}"])
                append_records(create_unique_sheet(workbook, "FB Dork Checked"), [
                    {"url": item.get("url"), "status": item.get("status")} for item in dork.get("checked", [])
                ])
                summary.append(["FB Dork Checked", dork.get("state", "unknown"), len(dork.get("checked", [])),
                                f"{dork.get('pages_searched', 0)} Google page(s), {dork.get('results_seen', 0)} results, {dork.get('opened', 0)} post(s) opened"])
        else:
            summary.append([platform, run.get("state", "unknown"), run.get("record_count", 0), run.get("message", "")])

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


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str):
    session_store.clear(session_id)
    return {"cleared": True}
