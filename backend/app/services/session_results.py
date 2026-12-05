from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

from openpyxl import load_workbook

from .preview_cleaner import clean_previews

_ROOT = Path(__file__).resolve().parents[3]
_FACEBOOK_TABLES = ("posts", "albums", "photos")
_COUNT_FIELDS = {"reactions", "comments", "shares", "photo_count"}


def results_path(session_id: str) -> Path:
    session_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    return _ROOT / "fb_output" / "sessions" / session_key / "results.json"


def results_summary(session: dict) -> dict:
    results = session["results"]
    runs = session.get("agent_runs", [])
    if session.get("search_completed"):
        status = "complete"
    elif session.get("stopped"):
        status = "stopped"
    elif session.get("search_error"):
        status = "failed"
    else:
        status = "running" if session.get("search_started") else "not_started"
    return {
        "results": results,
        "sources": (["Serper"] if results else []) + [run["source"] for run in runs],
        "agent_runs": runs,
        "search_status": status,
        "search_error": session.get("search_error"),
        "search_queries": session.get("search_queries", []),
    }


def read_facebook_workbook(path: Path, tables: tuple[str, ...] = _FACEBOOK_TABLES) -> dict:
    """Read data from Facebook workbooks created before JSON output was added."""
    try:
        workbook = load_workbook(path, read_only=True)
    except BadZipFile as error:
        raise ValueError(f"Invalid Facebook workbook: {path}") from error
    try:
        result = {}
        for table in tables:
            rows = workbook[table].values if table in workbook else iter(())
            fields = next(rows, ())
            result[table] = [
                {field: "" if value is None and field not in _COUNT_FIELDS else value
                 for field, value in zip(fields, row)}
                for row in rows if any(value is not None for value in row)
            ]
        return result
    finally:
        workbook.close()


def _facebook_results(run: dict, session_dir: Path, name: str) -> dict:
    exported = {**run}
    for table in _FACEBOOK_TABLES:
        exported.setdefault(table, [])
    path = run.get("profile_file") or run.get("output_file")
    if path:
        source = (_ROOT / path).resolve()
        if (session_dir / "facebook-data").resolve() in source.parents:
            missing = []
            for table in _FACEBOOK_TABLES:
                json_path = source.with_name(f"{table}.json")
                if json_path.is_file():
                    exported[table] = json.loads(json_path.read_text(encoding="utf-8"))
                else:
                    missing.append(table)
            workbook = source if source.suffix == ".xlsx" else source.with_name(f"{source.parent.name}.xlsx")
            if missing and workbook.is_file():
                exported.update(read_facebook_workbook(workbook, tuple(missing)))

    dork = run.get("dork")
    if isinstance(dork, dict) and "previews" in dork:
        rows = clean_previews(dork["previews"], name)
        exported["mentions"] = [row for row in rows if row["type"] != "no_preview"]
        exported["links_to_review"] = [row for row in rows if row["type"] == "no_preview"]
    return exported


def save_session_results(session_id: str, session: dict) -> bytes:
    path = results_path(session_id)
    payload = results_summary(session)
    payload["selected_candidates"] = session.get("selected_candidates", [])
    payload["idcrawl_data"] = session.get("idcrawl_data", {}) if "selected_candidates" in session else {}
    if "email_checks" in session:
        payload["email_checks"] = session["email_checks"]
    payload["agent_runs"] = [
        _facebook_results(run, path.parent, session["identity"]["name"]) if run["source"] == "facebook" else run
        for run in payload["agent_runs"]
    ]
    content = (json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(content)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return content


def checkpoint_results(session_id: str, session: dict) -> None:
    try:
        save_session_results(session_id, session)
    except (OSError, ValueError, TypeError):
        logging.getLogger(__name__).exception("Could not save session results to %s", results_path(session_id))
