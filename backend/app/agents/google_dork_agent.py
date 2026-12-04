from __future__ import annotations

import os
import re
import urllib.parse
from pathlib import Path
from typing import Callable

import httpx
from dotenv import dotenv_values


class ExposureSearchError(Exception):
    pass


def digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def phone_variants(phone: str) -> list[str]:
    number = digits(phone)
    national = number[3:] if number.startswith("216") else number
    variants = [phone.strip(), f"+216{national}", national]
    if len(national) == 8:
        variants.append(f"{national[:2]} {national[2:5]} {national[5:]}")
    return list(dict.fromkeys(value for value in variants if value))[:3]


def build_queries(identity: dict[str, str | None]) -> list[tuple[str, str, str]]:
    queries: list[tuple[str, str, str]] = []
    name = identity.get("name") or ""
    email = (identity.get("email") or "").strip()
    phone = (identity.get("phone") or "").strip()
    if name:
        queries.append((f'"{name}"', "name", name))
    if email:
        queries.append((f'"{email}"', "email", email))
    if phone:
        queries.extend((f'"{variant}"', "phone", phone) for variant in phone_variants(phone))
    return queries


def exact_match(kind: str, value: str, title: str, snippet: str) -> bool:
    text = f"{title} {snippet}"
    if kind == "phone":
        number = digits(value)
        return bool(number) and number[-8:] in digits(text)
    return value.casefold() in text.casefold()


def category_of(domain: str) -> str:
    groups = {
        "people-search / data broker": ("spokeo", "whitepages", "truepeoplesearch", "pipl", "radaris", "beenverified", "mylife", "intelius", "nuwber", "truecaller"),
        "paste / leak site": ("pastebin", "paste.ee", "ghostbin", "doxbin", "leak"),
        "social network": ("facebook.", "instagram.", "linkedin.", "twitter.", "x.com", "tiktok.", "youtube.", "reddit.", "t.me"),
        "classifieds / marketplace": ("tayara.tn", "olx.", "ebay.", "avito", "marketplace"),
        "code / public repo": ("github.", "gitlab.", "bitbucket.", "stackoverflow.", "gist."),
    }
    return next((category for category, markers in groups.items() if any(marker in domain for marker in markers)), "other website")


async def search_self(
    identity: dict[str, str | None],
    on_progress: Callable[[dict], None] | None = None,
) -> list[dict[str, str | bool]]:
    api_key = os.environ.get("SEARCH_API_KEY", "").strip()
    if not api_key:
        local_values = dotenv_values(Path(__file__).resolve().parents[3] / ".env")
        api_key = (local_values.get("SEARCH_API_KEY") or "").strip()
    if not api_key:
        raise ExposureSearchError("The public-search provider is not configured.")

    findings: list[dict[str, str | bool]] = []
    seen: set[tuple[str, str]] = set()
    queries = build_queries(identity)
    current_query = None
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for index, (query, kind, searched) in enumerate(queries):
                current_query = {"query_type": kind, "query_index": index + 1, "query_total": len(queries)}
                if on_progress:
                    on_progress({
                        "phase": "searching",
                        "message": f"Searching public results for the submitted {kind} ({index + 1} of {len(queries)})",
                        "percentage": 5 + int(90 * index / max(1, len(queries))),
                        **current_query,
                        "state": "running",
                    })
                response = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": query, "gl": "tn", "hl": "en", "num": 10},
                )
                response.raise_for_status()
                organic = response.json().get("organic", [])
                query_result_count = len(organic)
                for result in organic:
                    url = result.get("link", "")
                    if not url or (url, searched) in seen:
                        continue
                    seen.add((url, searched))
                    domain = urllib.parse.urlparse(url).netloc.removeprefix("www.")
                    title = result.get("title", "")
                    snippet = result.get("snippet", "")
                    findings.append({
                        "searched": searched,
                        "searched_type": kind,
                        "category": category_of(domain),
                        "domain": domain,
                        "exact_match": exact_match(kind, searched, title, snippet),
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                    })
                if on_progress:
                    on_progress({
                        "phase": "searching",
                        "message": f"Finished public results for the submitted {kind} ({index + 1} of {len(queries)})",
                        "percentage": 5 + int(90 * (index + 1) / max(1, len(queries))),
                        **current_query,
                        "state": "complete",
                        "result_count": query_result_count,
                    })
    except httpx.HTTPError as error:
        if isinstance(error, httpx.HTTPStatusError):
            failure_message = f"The public-search provider returned HTTP {error.response.status_code}."
        elif isinstance(error, httpx.TimeoutException):
            failure_message = "The public-search provider request timed out."
        else:
            failure_message = "The public-search provider could not be reached."
        if on_progress:
            on_progress({
                "phase": "search_failed",
                "message": failure_message,
                "percentage": 100,
                **(current_query or {}),
                "state": "failed",
            })
        raise ExposureSearchError(failure_message) from error
    return findings
