
from __future__ import annotations

import os
import re
from html import unescape
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, unquote, urlencode, urlparse

import httpx
from dotenv import dotenv_values

from ..services.preview_cleaner import facebook_group_or_page_name

MAX_PAGES = 10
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
    return f'"{full_name}" site facebook'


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
    if parsed.scheme not in {"http", "https"} or (host != "facebook.com" and not host.endswith(".facebook.com")):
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


def _group_url(url: str) -> str | None:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or (host != "facebook.com" and not host.endswith(".facebook.com")):
        return None
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if (len(parts) == 2 or (len(parts) == 3 and parts[2].lower() == "about")) and parts[0].lower() == "groups":
        if re.fullmatch(r"[\w.-]+", parts[1]) and parts[1].lower() not in {"discover", "feed", "joins", "create", "search", "suggested"}:
            return f"https://www.facebook.com/groups/{parts[1]}"
    return None


def _preview_text(value: str) -> str:
    return " ".join(unescape(re.sub(r"</?(?:b|em|strong)>", "", value, flags=re.I)).split())


async def find_candidate_posts(
    full_name: str,
    chosen_profile_url: str,
    root: Path,
    on_progress: Callable[[dict], None] | None = None,
) -> dict:
    query = dork_query(full_name)
    api_key = os.environ.get("SEARCH_API_KEY", "").strip() or (dotenv_values(root / ".env").get("SEARCH_API_KEY") or "").strip()
    previews: dict[str, dict] = {}
    result = {"query": query, "pages_searched": 0, "results_seen": 0, "previews": []}
    if not api_key:
        return {**result, "state": "missing_config", "message": "Set SEARCH_API_KEY to run the Facebook Google search."}

    pages = min(MAX_PAGES, _setting(root, "FB_DORK_PAGES", MAX_PAGES))
    own_keys = facebook_keys(chosen_profile_url)
    name = re.escape(" ".join(full_name.split()).casefold())
    match_name = re.compile(rf"(?<!\w){name}(?!\w)")
    handles = "|".join(re.escape(key) for key in sorted(own_keys) if not key.isdecimal())
    match_tag = re.compile(rf"(?<!\w)@(?:{handles})(?![\w.])") if handles else None
    seen_links: set[str] = set()
    repeated_pages = 0
    state = "complete"
    message = ""

    try:
        async with httpx.AsyncClient(timeout=12) as client:
            for page in range(1, pages + 1):
                if on_progress:
                    on_progress({"message": f"Searching Google for Facebook previews (page {page} of {pages})", "percentage": round(100 * (page - 1) / pages)})
                response = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": query, "gl": "tn", "hl": "en", "num": 10, "page": page},
                )
                response.raise_for_status()
                organic = response.json().get("organic", [])
                result["pages_searched"] += 1
                result["results_seen"] += len(organic)
                if not organic:
                    break
                links = {hit["link"] for hit in organic if hit.get("link")}
                repeated_pages = 0 if links - seen_links else repeated_pages + 1
                seen_links.update(links)
                for hit in organic:
                    link = hit.get("link") or ""
                    post = normalize_post_url(link)
                    url = post or _group_url(link)
                    if not url:
                        continue
                    title = _preview_text(hit.get("title") or "")
                    snippet = _preview_text(hit.get("snippet") or "")
                    name_in_preview = bool(match_name.search(title.casefold()) or match_name.search(snippet.casefold()))
                    tagged = bool(match_tag and match_tag.search(f"{title} {snippet}".casefold()))
                    comment_link = bool({"comment_id", "reply_comment_id"} & parse_qs(urlparse(url).query).keys())
                    if own_keys & facebook_keys(url) and snippet and not (name_in_preview or tagged or comment_link):
                        continue
                    page_name = facebook_group_or_page_name(url, title, snippet, hit.get("source") or hit.get("siteName"))
                    previous = previews.get(url, {})
                    quality = (name_in_preview or tagged, bool(snippet), bool(title))
                    previous_quality = (
                        previous.get("name_in_preview", False) or previous.get("tag_in_preview", False),
                        bool(previous.get("snippet")),
                        bool(previous.get("title")),
                    )
                    if not previous or quality > previous_quality:
                        previews[url] = {
                            "url": url,
                            "kind": "Post or media" if post else "Group",
                            "title": title,
                            "snippet": snippet,
                            "name_in_preview": name_in_preview,
                            "tag_in_preview": tagged,
                            "group_or_page_name": page_name or previous.get("group_or_page_name"),
                        }
                    elif page_name and not previous.get("group_or_page_name"):
                        previous["group_or_page_name"] = page_name
                # A single duplicate page can be followed by fresh results.
                if repeated_pages >= 2:
                    break
    except (TimeoutError, httpx.HTTPError, ValueError) as error:
        state = "partial" if previews else "failed"
        if isinstance(error, httpx.HTTPStatusError):
            reason = f"HTTP {error.response.status_code}"
        elif isinstance(error, (TimeoutError, httpx.TimeoutException)):
            reason = "timed out"
        else:
            reason = "invalid response" if isinstance(error, ValueError) else "network error"
        message = f"The Facebook Google search stopped early ({reason})."

    result["previews"] = list(previews.values())
    return {
        **result,
        "state": state,
        "message": message or f"Saved {len(previews)} Facebook previews from Google.",
    }
