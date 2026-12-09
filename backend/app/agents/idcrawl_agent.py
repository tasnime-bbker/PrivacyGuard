from __future__ import annotations

import hashlib
import json
import os
import re
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..services.agent_process import run_agent_process as _run
from .facebook_dork import facebook_keys, normalize_post_url

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_WORKSPACE_ROOT = _BACKEND_ROOT.parent
_SOCIAL_HOSTS = {
    "Facebook": ("facebook.com",),
    "LinkedIn": ("linkedin.com",),
    "Instagram": ("instagram.com",),
    "Twitter": ("twitter.com", "x.com"),
    "TikTok": ("tiktok.com",),
    "YouTube": ("youtube.com",),
    "Pinterest": ("pinterest.com",),
    "Poshmark": ("poshmark.com", "poshmark.ca"),
    "ResearchGate": ("researchgate.net",),
}
SOCIAL_PLATFORMS = frozenset(_SOCIAL_HOSTS)
_INLINE_AVATAR = re.compile(r"data:image/(?:png|jpeg|gif|webp|avif);base64,[a-z0-9+/]+={0,2}", re.I)


def _session_output(session_id: str) -> Path:
    run_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    return _WORKSPACE_ROOT / "fb_output" / "sessions" / run_key / "idcrawl"


def _social_platform(url: str) -> str | None:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or parsed.username:
        return None
    for platform, domains in _SOCIAL_HOSTS.items():
        if any(host == domain or host.endswith(f".{domain}") for domain in domains):
            return platform
    if re.search(r"(?:^|\.)pinterest\.(?:[a-z]{2}|(?:co|com)\.[a-z]{2})$", host):
        return "Pinterest"
    return None


def _profile_keys(url: str, platform: str) -> set[str]:
    if _social_platform(url) != platform:
        return set()
    parsed = urlparse(url)
    path = unquote(parsed.path).strip("/").casefold()
    if platform == "Facebook":
        return facebook_keys(url) or ({f"{path}?{parsed.query}"} if path else set())
    if platform == "LinkedIn" and not path.startswith("in/"):
        return set()
    return {path} if path else set()


def filter_idcrawl_data(data: dict, selected: list[dict]) -> dict:
    """Keep confirmed social profiles and additional IDCrawl findings."""
    confirmed = defaultdict(set)
    for candidate in selected:
        url = candidate["profile"]
        platform = candidate["platform"]
        confirmed[platform].update(_profile_keys(url, platform))

    def is_confirmed(url: str, platform: str) -> bool:
        return bool(confirmed[platform] & _profile_keys(url, platform))

    result = {key: data[key] for key in ("requestedName", "searchedName") if key in data}
    result.update(profiles=[], interactions=[], other_links=[], sections={})
    for row in data.get("profiles", []) + data.get("other_profiles", []):
        url = row.get("url") or ""
        platform = _social_platform(url)
        if platform and is_confirmed(url, platform):
            result["profiles"].append(row)

    grouped_links = data.get("profileLinks", {})
    if not grouped_links:
        grouped_links = {"Other": data.get("other_links", []) + data.get("interactions", [])}
    seen = set()
    for group, rows in grouped_links.items():
        for row in rows:
            url = row.get("url") or ""
            platform = _social_platform(url) or row.get("platform") or group
            if platform not in SOCIAL_PLATFORMS:
                result["other_links"].append({**row, "platform": platform})
            elif platform == "Facebook" and is_confirmed(url, platform):
                post = normalize_post_url(url)
                if post and post not in seen:
                    seen.add(post)
                    result["interactions"].append({**row, "url": post, "platform": platform})

    for label, section in data.get("sections", {}).items():
        platform = "Twitter" if label == "X" else label
        if platform not in SOCIAL_PLATFORMS:
            result["sections"][label] = section
            continue
        if not isinstance(section, dict):
            continue

        handles = {key.rsplit("/", 1)[-1].removeprefix("@") for key in confirmed[platform]}
        items = []
        for row in section.get("items", []):
            if not isinstance(row, dict):
                continue
            url = row.get("url")
            handle = (row.get("handle") or "").casefold().removeprefix("@")
            if (url and is_confirmed(url, platform)) or (not url and handle in handles):
                items.append(row)
        result["sections"][label] = {"captured": len(items), "items": items}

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
    if platform == "X":
        platform = "Twitter"
    if platform not in SOCIAL_PLATFORMS or not isinstance(url, str):
        return None
    if not _profile_keys(url, platform):
        return None

    confidence = {"strong": 95, "loose": 75, "other": 55}.get(profile.get("match"), 50)
    candidate_id = hashlib.sha256(f"{platform}:{url}".encode()).hexdigest()[:20]
    image_url = profile.get("imageUrl")
    try:
        image = urlparse(image_url) if isinstance(image_url, str) else None
        if not image or image.scheme != "https" or not image.hostname or image.username:
            image_url = None
    except ValueError:
        image_url = None
    avatar = profile.get("avatarDataUrl")
    if not isinstance(avatar, str) or len(avatar) > 250_000 or not _INLINE_AVATAR.fullmatch(avatar):
        avatar = None
    return {
        "id": candidate_id,
        "platform": platform,
        "profile": url,
        "image_url": image_url,
        **({"avatar_data_url": avatar} if avatar else {}),
        "display_name": profile.get("name") or url,
        "headline": profile.get("headline"),
        "confidence": confidence,
        "status": "needs_confirmation",
    }


async def discover(
    full_name: str, session_id: str, on_progress: Callable[[dict], None] | None = None,
) -> dict:
    script = _BACKEND_ROOT / "scripts" / "idcrawl.js"
    if not script.is_file():
        return {
            "source": "idcrawl",
            "state": "failed",
            "candidates": [],
            "message": "The IDCrawl profile discovery script is missing.",
        }

    output_dir = _session_output(session_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_file = output_dir / "progress.json"
    progress_file.unlink(missing_ok=True)
    environment = os.environ.copy()
    environment["IDCRAWL_OUTPUT_DIR"] = str(output_dir)
    environment["IDCRAWL_PROGRESS_FILE"] = str(progress_file)

    browser_flag = "--headless" if environment.get("SCRAPER_BROWSER_VISIBLE") == "0" else "--visible"
    try:
        completed = await _run(
            ["node", str(script), full_name, browser_flag], _WORKSPACE_ROOT, environment,
            None, progress_file, on_progress, "IDCrawl",
        )
        if completed is None:
            return {"source": "idcrawl", "state": "failed", "candidates": [], "message": "IDCrawl could not start."}
        if completed.returncode != 0:
            message = "IDCrawl did not complete successfully. See the local discovery log."
            try:
                failure = json.loads(progress_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                failure = None
            if isinstance(failure, dict):
                if failure.get("phase") in {"failed", "paused_for_review"} and failure.get("message"):
                    message = str(failure["message"])
                elif failure.get("phase") == "launching_browser":
                    message = "Chrome could not start for IDCrawl profile discovery."
            return {"source": "idcrawl", "state": "failed", "candidates": [], "message": message}

        parsed_file = output_dir / "parse-idcrawl-results.json"
        parsed = json.loads(parsed_file.read_text(encoding="utf-8"))
        candidates = [
            candidate
            for item in parsed.get("profiles", [])
            if isinstance(item, dict)
            if (candidate := _candidate(item)) is not None
        ]
        state = "partial" if parsed.get("pendingPlatforms") else "complete"
        if on_progress:
            on_progress({"phase": state, "message": f"Found {len(candidates)} social profile candidates", "percentage": 100})
        return {"source": "idcrawl", "state": state, "candidates": candidates, "raw_data": parsed}
    except (OSError, json.JSONDecodeError):
        return {"source": "idcrawl", "state": "failed", "candidates": [], "message": "IDCrawl is unavailable or returned invalid output."}
