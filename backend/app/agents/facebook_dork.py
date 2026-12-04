
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, unquote, urlencode, urlparse

import httpx
from dotenv import dotenv_values

DEFAULT_PAGES = 10       # Google result pages (10 results each); 1 Serper credit per page
DEFAULT_MAX_POSTS = 40   # posts that the Facebook scraper will open
_CONTENT_PARTS = {"posts", "photos", "photo", "videos", "video", "permalink", "reel", "reels"}
_CONTENT_FIRST = {"photo", "photo.php", "permalink.php", "story.php", "watch", "reel", "reels", "share", "video.php"}
_KEEP_QUERY = {"id", "fbid", "story_fbid", "v", "set", "comment_id", "reply_comment_id"}


def facebook_keys(url: str) -> set[str]:
    """Return the account identifiers explicit in a Facebook profile or content URL."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return set()
    if parsed.scheme not in {"http", "https"} or (host != "facebook.com" and not host.endswith(".facebook.com")):
        return set()

    parts = [unquote(part).lower() for part in parsed.path.split("/") if part]
    if not parts:
        return set()
    first = parts[0]
    if first in {"profile.php", "permalink.php", "story.php"}:
        account_id = parse_qs(parsed.query).get("id", [""])[0]
        return {account_id} if account_id.isascii() and account_id.isdecimal() else set()
    if first == "people" and len(parts) >= 3:
        return {parts[2]} if parts[2].isascii() and parts[2].isdecimal() else set()
    if first == "p" and len(parts) >= 2:
        slug = parts[1]
        suffix = re.search(r"-([0-9]{6,})$", slug)
        return {slug, suffix[1]} if suffix else {slug}
    if first in _CONTENT_FIRST or first in _CONTENT_PARTS or not re.fullmatch(r"[a-z0-9.]+", first):
        return set()
    reserved = {"groups", "pages", "events", "stories", "hashtag", "people", "marketplace", "login",
                "plugins", "public", "media", "gaming", "help", "policies", "privacy", "search"}
    return set() if first in reserved else {first}


def dork_query(full_name: str) -> str:
    return f'"{full_name}" site:facebook.com'


def _setting(root: Path, name: str, default: int) -> int:
    value = os.environ.get(name) or dotenv_values(root / ".env").get(name)
    try:
        return max(1, int(str(value))) if value else default
    except ValueError:
        return default


def normalize_post_url(url: str) -> str | None:
    """Canonical www.facebook.com URL for a post/photo/video, or None when the link is anything else."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host != "facebook.com" and not host.endswith(".facebook.com"):
        return None
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if not parts:
        return None
    lowered = [part.lower() for part in parts]
    is_content = lowered[0] in _CONTENT_FIRST or any(part in _CONTENT_PARTS for part in lowered[1:])
    if not is_content:
        return None
    query = {key: values[0] for key, values in parse_qs(parsed.query).items() if key in _KEEP_QUERY and values}
    path = "/" + "/".join(parts)
    return f"https://www.facebook.com{path}" + (f"?{urlencode(query)}" if query else "")


async def find_candidate_posts(
    full_name: str,
    chosen_profile_url: str,
    root: Path,
    on_progress: Callable[[dict], None] | None = None,
) -> dict:
    query = dork_query(full_name)
    api_key = os.environ.get("SEARCH_API_KEY", "").strip() or (dotenv_values(root / ".env").get("SEARCH_API_KEY") or "").strip()
    base = {"query": query, "pages_searched": 0, "results_seen": 0, "urls": [], "checked": []}
    if not api_key:
        return {**base, "state": "missing_config", "message": "Set SEARCH_API_KEY to run the Facebook Google search."}

    pages = _setting(root, "FB_DORK_PAGES", DEFAULT_PAGES)
    max_posts = _setting(root, "FB_DORK_MAX_POSTS", DEFAULT_MAX_POSTS)
    own_keys = facebook_keys(chosen_profile_url)
    seen: set[str] = set()
    checked: list[dict] = []
    urls: list[str] = []
    state, message = "complete", f"Searched {query}"
    searched = results_seen = 0

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for page in range(1, pages + 1):
                if on_progress:
                    on_progress({"message": f"Google search for Facebook mentions: page {page} of up to {pages}", "percentage": min(9, round(9 * page / pages))})
                response = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": query, "gl": "tn", "hl": "en", "num": 10, "page": page},
                )
                response.raise_for_status()
                organic = response.json().get("organic", [])
                if not organic:
                    break
                searched = page
                new_on_page = 0
                for result in organic:
                    results_seen += 1
                    link = result.get("link") or ""
                    normalized = normalize_post_url(link)
                    if normalized is None:
                        if re.search(r"facebook\.com", link):
                            checked.append({"url": link, "status": "not a post, photo or video link"})
                        continue
                    if normalized in seen:
                        continue
                    seen.add(normalized)
                    new_on_page += 1
                    if own_keys & facebook_keys(normalized):
                        checked.append({"url": normalized, "status": "your own content (already collected from your profile)"})
                    elif len(urls) >= max_posts:
                        checked.append({"url": normalized, "status": f"not opened (limit of {max_posts} posts per run)"})
                    else:
                        urls.append(normalized)
                        checked.append({"url": normalized, "status": "queued"})
                if new_on_page == 0 and page > 1:
                    break  # Google started repeating itself
    except httpx.HTTPError as error:
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
        state = "partial" if urls else "failed"
        message = f"The Google search stopped early ({'HTTP ' + str(status) if status else 'network error'})."

    return {
        "query": query, "state": state, "message": message, "pages_searched": searched,
        "results_seen": results_seen, "urls": urls, "checked": checked,
    }
