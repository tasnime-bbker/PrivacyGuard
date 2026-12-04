from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse
from dotenv import dotenv_values

from ..services.session_store import session_store
from .facebook_dork import find_candidate_posts

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _BACKEND_ROOT / "scripts"


def _session_output(root: Path, session_id: str, agent: str) -> Path:
    session_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    output = root / "fb_output" / "sessions" / session_key / agent
    output.mkdir(parents=True, exist_ok=True)
    return output


def _configured_value(root: Path, *names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    local_values = dotenv_values(root / ".env")
    return next((local_values[name] for name in names if local_values.get(name)), None)


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _valid_profile_url(value: str, platform: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    hostname = (parsed.hostname or "").lower().removeprefix("www.")
    expected = "linkedin.com" if platform == "LinkedIn" else "facebook.com"
    return parsed.scheme == "https" and (hostname == expected or hostname.endswith(f".{expected}"))


def _facebook_output_name(profile_url: str) -> str:
    parsed = urlparse(profile_url)
    if parsed.path.rstrip("/").endswith("profile.php"):
        account = f"id_{parse_qs(parsed.query).get('id', ['unknown'])[0]}"
    else:
        account = parsed.path.rstrip("/").split("/")[-1] or "account"
    # must mirror safe_name() in fb_scraper.py exactly, otherwise the output file is never found
    return re.sub(r"[^\w.\-]+", "_", account)[:60].strip("_") or "x"


async def _run(
    command: list[str],
    root: Path,
    environment: dict[str, str],
    timeout: int,
    progress_file: Path,
    on_progress: Callable[[dict], None] | None,
    agent_name: str,
) -> subprocess.CompletedProcess | None:
    try:
        log_file = progress_file.with_name(f"{progress_file.stem}.log").open("wb")  # keep agent output for debugging
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=str(root),
            env=environment,
            stdout=log_file,
            stderr=asyncio.subprocess.STDOUT,
        )
        log_file.close()
        deadline = asyncio.get_running_loop().time() + timeout
        last_progress = None
        while process.returncode is None:
            try:
                progress = json.loads(progress_file.read_text(encoding="utf-8"))
                if progress != last_progress and on_progress:
                    on_progress({**progress, "agent": agent_name, "state": progress.get("phase", "running")})
                last_progress = progress
            except (OSError, json.JSONDecodeError):
                pass
            if asyncio.get_running_loop().time() >= deadline:
                process.kill()
                await process.wait()
                return None
            await asyncio.sleep(0.5)
        return subprocess.CompletedProcess(command, await process.wait())
    except (OSError, subprocess.SubprocessError):
        return None


async def _run_linkedin(candidate: dict, session_id: str, root: Path, on_progress: Callable[[dict], None] | None = None) -> dict:
    profile_url = candidate["profile"]
    if not _valid_profile_url(profile_url, "LinkedIn"):
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "rejected", "message": "The selected URL is not a LinkedIn profile."}
    token = _configured_value(root, "APIFY_API_TOKEN", "APIFY_TOKEN")
    if not token:
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "missing_config", "message": "Set APIFY_API_TOKEN in the local environment."}

    script = _SCRIPTS_DIR / "apify-ui-run.js"
    output_file = _session_output(root, session_id, "apify") / "items.json"
    progress_file = output_file.with_name("progress.json")
    progress_file.unlink(missing_ok=True)
    environment = os.environ.copy()
    environment["APIFY_API_TOKEN"] = token
    environment["APIFY_PROFILE_URL"] = profile_url
    environment["APIFY_OUTPUT_FILE"] = str(output_file)
    environment["APIFY_PROGRESS_FILE"] = str(progress_file)
    environment.setdefault("APIFY_PROFILE_DIR", str(root / "apify-profile"))
    completed = await _run(["node", str(script)], root, environment, 2700, progress_file, on_progress, "Apify")
    if completed is None or completed.returncode != 0:
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "failed", "message": "The Apify run failed. Check that the selected profile URL appears in the Apify editor, plus the local session, token, and actor configuration."}

    # The runner starts up to three actors (profile, interactions, posts); one may fail while the others succeed.
    summary = _load_json(output_file.with_name("actors.json"), [])
    items = _load_json(output_file, None) if output_file.exists() else None
    extra_actors = []
    failed = []
    for entry in summary if isinstance(summary, list) else []:
        if not isinstance(entry, dict):
            continue
        if entry.get("status") != "ok":
            failed.append(f"{entry.get('label', entry.get('key'))}: {entry.get('error', 'failed')}")
            continue
        if entry.get("key") == "profile":
            continue
        file = output_file.with_name(Path(str(entry.get("file") or "")).name)  # file name only, never a path
        records = _load_json(file, [])
        if isinstance(records, list):
            extra_actors.append({
                "key": entry.get("key"),
                "label": entry.get("label", entry.get("key")),
                "record_count": len(records),
                "records": records,
                "output_file": str(file.relative_to(root)),
            })
    if items is None and not extra_actors:
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "failed", "message": "Apify returned no readable data. " + " | ".join(failed)}
    if not isinstance(items, list):
        items = []
    return {
        "source": "apify",
        "platform": "LinkedIn",
        "profile": profile_url,
        "state": "complete",
        "message": ("Some actors failed: " + " | ".join(failed)) if failed else "Profile, interactions and posts collected",
        "record_count": len(items) + sum(actor["record_count"] for actor in extra_actors),
        "records": items,
        "actors": extra_actors,
        "output_file": str(output_file.relative_to(root)),
    }


async def _run_facebook(candidate: dict, session_id: str, root: Path, on_progress: Callable[[dict], None] | None = None, full_name: str | None = None) -> dict:
    profile_url = candidate["profile"]
    if not _valid_profile_url(profile_url, "Facebook"):
        return {"source": "facebook", "platform": "Facebook", "state": "rejected", "message": "The selected URL is not a Facebook profile."}
    if not (root / "fb_cookies.json").exists():
        return {"source": "facebook", "platform": "Facebook", "state": "missing_config", "message": "Log in with python backend/scripts/fb_scraper.py --login before running this agent."}

    script = _SCRIPTS_DIR / "fb_scraper.py"
    python = os.environ.get("FB_SCRAPER_PYTHON") or sys.executable
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    progress_file = _session_output(root, session_id, "facebook") / "progress.json"
    output_dir = _session_output(root, session_id, "facebook-data")
    progress_file.unlink(missing_ok=True)
    environment["FB_SCRAPER_PROGRESS_FILE"] = str(progress_file)
    environment["FB_SCRAPER_OUTPUT_DIR"] = str(output_dir)

    # Google search  "full name" site:facebook.com  (many pages) -> posts that may contain a comment by the confirmed account
    dork: dict | None = None
    command = [python, str(script), "--account", profile_url]
    if full_name:
        dork = await find_candidate_posts(full_name, profile_url, root, on_progress)
        if dork["urls"]:
            urls_file = output_dir / "dork_urls.json"
            urls_file.write_text(json.dumps(dork["urls"]), encoding="utf-8")
            command += ["--interactions-file", str(urls_file), "--by", profile_url]
    completed = await _run(command, root, environment, 3600, progress_file, on_progress, "Facebook scraper")
    account = _facebook_output_name(profile_url)
    # fb_scraper.py writes to <output_dir>/<account>/<account>.xlsx and <output_dir>/<account>/profile.json
    account_dir = output_dir / account
    workbook = account_dir / f"{account}.xlsx"
    profile_file = account_dir / "profile.json"
    if completed is None or completed.returncode != 0 or not workbook.exists():
        return {"source": "facebook", "platform": "Facebook", "state": "failed", "message": "The Facebook scraper did not produce a profile workbook. Check the login session and local Python dependencies."}

    profile = {}
    if profile_file.exists():
        try:
            profile = json.loads(profile_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            profile = {}
    interactions: list[dict] = []
    if dork is not None:
        rows = _load_json(account_dir / "interactions.json", [])
        rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
        # keep ONLY what the confirmed account wrote; everything else is reported as a status, never as content
        interactions = [row for row in rows if row.get("status") == "comment_by_chosen"]
        outcome = {row.get("source_url"): row.get("status") for row in rows}
        labels = {
            "comment_by_chosen": "comment by your account found",
            "post_by_chosen": "post written by your account",
            "no_comment_by_chosen_found": "opened: no comment by your account",
            "stopped_facebook_block": "stopped: Facebook asked for a check",
        }
        for item in dork["checked"]:
            if item["status"] == "queued":
                item["status"] = labels.get(outcome.get(item["url"]), "not opened (run stopped early)" if item["url"] not in outcome else "could not be read")
        dork["opened"] = len(outcome)
        dork["comments_found"] = len(interactions)
    return {
        "source": "facebook",
        "platform": "Facebook",
        "profile": profile_url,
        "state": "complete",
        "message": dork["message"] if dork and dork["state"] != "complete" else "Profile, posts, albums, photos and comments",
        "profile_data": profile,
        "output_file": str(workbook.relative_to(root)),
        "interactions": interactions,
        "dork": dork,
    }


async def run_platforms(
    selected_candidates: list[dict],
    allowed_platform_ids: list[str],
    session_id: str,
    on_progress: Callable[[dict], None] | None = None,
) -> list[dict]:
    root = _BACKEND_ROOT.parent
    allowed = set(allowed_platform_ids)
    runs = []
    candidates = [candidate for candidate in selected_candidates if candidate.get("platform") in allowed]
    for index, candidate in enumerate(candidates):
        platform = candidate.get("platform")
        agent_name = "Apify" if platform == "LinkedIn" else "Facebook scraper"

        def report(update: dict) -> None:
            if on_progress:
                local_percentage = int(update.get("percentage", 0))
                overall = round(((index + local_percentage / 100) / max(1, len(candidates))) * 75)
                on_progress({**update, "agent": agent_name, "percentage": overall})

        report({"state": "running", "message": f"Starting {agent_name} for confirmed {platform} profile", "percentage": 0})
        if platform == "LinkedIn":
            result = await _run_linkedin(candidate, session_id, root, report)
        elif platform == "Facebook":
            session = session_store.get(session_id) or {}
            full_name = (session.get("identity") or {}).get("name")
            result = await _run_facebook(candidate, session_id, root, report, full_name)
        else:
            result = {"source": "platform", "platform": platform, "state": "unsupported", "message": "No local agent is configured for this platform."}
        runs.append(result)
        report({"state": result["state"], "message": result.get("message", f"{agent_name} finished"), "percentage": 100})
    return runs
