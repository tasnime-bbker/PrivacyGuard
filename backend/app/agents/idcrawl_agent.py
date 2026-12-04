from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse

from .facebook_dork import facebook_keys, normalize_post_url

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_WORKSPACE_ROOT = _BACKEND_ROOT.parent
_CONFIRMED_PLATFORMS = {"Facebook", "LinkedIn"}


def _session_output(session_id: str) -> Path:
    run_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    return _WORKSPACE_ROOT / "fb_output" / "sessions" / run_key / "idcrawl"


def _social_platform(url: str) -> str | None:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    if host == "facebook.com" or host.endswith(".facebook.com"):
        return "Facebook"
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return "LinkedIn"
    return None


def _linkedin_key(url: str) -> str:
    parts = urlparse(url).path.strip("/").split("/")
    if len(parts) >= 2 and parts[0].lower() == "in":
        return unquote(parts[1]).lower()
    return ""


def filter_idcrawl_data(data: dict, selected: list[dict]) -> dict:
    """Keep confirmed Facebook and LinkedIn accounts and the other IDCrawl results."""
    facebook = set()
    linkedin = set()
    for candidate in selected:
        url = candidate["profile"]
        platform = _social_platform(url)
        if platform == "Facebook":
            facebook.update(facebook_keys(url))
        elif platform == "LinkedIn" and (key := _linkedin_key(url)):
            linkedin.add(key)

    def is_confirmed(url: str, platform: str) -> bool:
        if _social_platform(url) != platform:
            return False
        if platform == "Facebook":
            return bool(facebook & facebook_keys(url))
        if platform == "LinkedIn":
            return _linkedin_key(url) in linkedin
        return False

    result = {key: data[key] for key in ("requestedName", "searchedName") if key in data}
    result.update(profiles=[], interactions=[], other_profiles=[], other_links=[], sections={})
    for row in data.get("profiles", []) + data.get("other_profiles", []):
        url = row.get("url") or ""
        platform = _social_platform(url) or row.get("platform")
        if platform in _CONFIRMED_PLATFORMS:
            if is_confirmed(url, platform):
                result["profiles"].append(row)
        else:
            result["other_profiles"].append(row)

    grouped_links = data.get("profileLinks", {})
    if not grouped_links:
        grouped_links = {"Other": data.get("other_links", []) + data.get("interactions", [])}
    seen = set()
    for group, rows in grouped_links.items():
        for row in rows:
            url = row.get("url") or ""
            platform = _social_platform(url) or row.get("platform") or group
            if platform not in _CONFIRMED_PLATFORMS:
                result["other_links"].append({**row, "platform": platform})
            elif platform == "Facebook" and is_confirmed(url, platform):
                post = normalize_post_url(url)
                if post and post not in seen:
                    seen.add(post)
                    result["interactions"].append({**row, "url": post, "platform": platform})

    for platform, section in data.get("sections", {}).items():
        if platform in _CONFIRMED_PLATFORMS:
            items = []
            for row in section.get("items", []):
                url = row.get("url")
                handle = row.get("handle", "")
                if url and is_confirmed(url, platform):
                    items.append(row)
                elif not url and platform == "Facebook" and handle and handle.lower() in facebook:
                    items.append(row)
            result["sections"][platform] = {"captured": len(items), "items": items}
        else:
            result["sections"][platform] = section

    return result


def prune_session_files(session_id: str, data: dict) -> None:
    output_dir = _session_output(session_id)
    parsed = output_dir / "parse-idcrawl-results.json"
    if parsed.is_file():
        temporary = parsed.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(parsed)
        finally:
            temporary.unlink(missing_ok=True)
    for name in ("idcrawl-raw.json", "before-submit.png", "debug.png"):
        (output_dir / name).unlink(missing_ok=True)


def _candidate(profile: dict) -> dict | None:
    platform = profile.get("platform")
    url = profile.get("url")
    if platform not in {"Facebook", "LinkedIn"} or not isinstance(url, str):
        return None

    if _social_platform(url) != platform:
        return None

    confidence = {"strong": 95, "loose": 75, "other": 55}.get(profile.get("match"), 50)
    candidate_id = hashlib.sha256(f"{platform}:{url}".encode()).hexdigest()[:20]
    image_url = profile.get("imageUrl")
    if not isinstance(image_url, str) or urlparse(image_url).scheme != "https":
        image_url = None
    return {
        "id": candidate_id,
        "platform": platform,
        "profile": url,
        "image_url": image_url,
        "display_name": profile.get("name") or url,
        "headline": profile.get("headline"),
        "confidence": confidence,
        "status": "needs_confirmation",
    }


async def discover(full_name: str, session_id: str, on_progress: Callable[[dict], None] | None = None) -> dict:
    script = _BACKEND_ROOT / "scripts" / "idcrawl.js"
    if not script.is_file():
        return {
            "source": "idcrawl",
            "state": "failed",
            "candidates": [],
            "message": "error",
        }

    output_dir = _session_output(session_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_file = output_dir / "progress.json"
    progress_file.unlink(missing_ok=True)
    environment = os.environ.copy()
    environment["IDCRAWL_OUTPUT_DIR"] = str(output_dir)
    environment["IDCRAWL_PROGRESS_FILE"] = str(progress_file)

    try:
        run_task = asyncio.create_task(asyncio.to_thread(
            subprocess.run,
            ["node", str(script), full_name, "--headless"],
            cwd=_WORKSPACE_ROOT,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
            env=environment,
        ))
        last_progress = None
        while not run_task.done():
            try:
                progress = json.loads(progress_file.read_text(encoding="utf-8"))
                if progress != last_progress and on_progress:
                    on_progress(progress)
                last_progress = progress
            except (OSError, json.JSONDecodeError):
                pass
            await asyncio.sleep(0.5)
        completed = await run_task
        if completed.returncode != 0:
            try:
                failure = json.loads(progress_file.read_text(encoding="utf-8"))
                message = str(failure.get("message", "IDCrawl did not complete successfully."))
            except (OSError, json.JSONDecodeError):
                message = "IDCrawl did not complete successfully; no browser error detail was recorded."
            return {"source": "idcrawl", "state": "failed", "candidates": [], "message": message}

        parsed_file = output_dir / "parse-idcrawl-results.json"
        parsed = json.loads(parsed_file.read_text(encoding="utf-8"))
        candidates = [
            candidate
            for item in parsed.get("profiles", [])
            if isinstance(item, dict)
            if (candidate := _candidate(item)) is not None
        ]
        if on_progress:
            on_progress({"phase": "complete", "message": f"Found {len(candidates)} supported profile candidates", "percentage": 100})
        return {"source": "idcrawl", "state": "complete", "candidates": candidates, "raw_data": parsed}
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
        return {"source": "idcrawl", "state": "failed", "candidates": [], "message": "IDCrawl is unavailable or returned invalid output."}
