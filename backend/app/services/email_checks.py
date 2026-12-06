from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from urllib.parse import quote

import httpx

XPOSED = "https://api.xposedornot.com/v1"
HIBP = "https://haveibeenpwned.com/api/v3"
GRAVATAR = "https://api.gravatar.com/v3"
LIMITS = {"XposedOrNot": ((2, 1), (25, 3600), (100, 86400)), "Gravatar": ((100, 3600),), "Have I Been Pwned": ((12, 60),)}


class EmailChecks:
    def __init__(self, live=False, transport=None):
        self.live = live
        self.transport = transport
        self.salt = os.urandom(32)
        self.lock = asyncio.Lock()
        self.events = defaultdict(deque)
        self.retry_at = defaultdict(float)
        self.cache: dict[tuple, tuple[float, dict]] = {}

    async def request(self, provider, url):
        async with self.lock:
            now = time.monotonic()
            events = self.events[provider]
            while events and events[0] <= now - max(window for _, window in LIMITS[provider]):
                events.popleft()
            if now < self.retry_at[provider] or any(
                sum(stamp > now - window for stamp in events) >= maximum for maximum, window in LIMITS[provider]
            ):
                return "rate_limited", None
            events.append(now)
        try:
            async with httpx.AsyncClient(timeout=10, transport=self.transport, follow_redirects=False,
                                         headers={"User-Agent": "PrivacyGuard/1.0"}) as client:
                response = await client.get(url)
            if response.status_code == 429:
                suggested = response.headers.get("Retry-After", "")
                cooldown = max(60, min(86400, int(suggested))) if suggested.isascii() and suggested.isdecimal() else 3600
                async with self.lock:
                    self.retry_at[provider] = max(self.retry_at[provider], time.monotonic() + cooldown)
                return "rate_limited", None
            if response.status_code == 404:
                return "not_found", None
            response.raise_for_status()
            return "found", response.json()
        except (httpx.HTTPError, ValueError):
            return "unavailable", None

    async def check(self, email):
        if not self.live:
            return [{"provider": provider, "status": "mock", "items": []} for provider in ("XposedOrNot", "Gravatar")]
        email = email.strip().casefold()
        keyed = hmac.new(self.salt, email.encode(), "sha256").hexdigest()
        hashed = hashlib.sha256(email.encode()).hexdigest()
        entries = [
            ("XposedOrNot", f"{XPOSED}/check-email/{quote(email, safe='')}?details"),
            ("Gravatar", f"{GRAVATAR}/profiles/{hashed}"),
        ]
        out = []
        for provider, endpoint in entries:
            key = (provider, keyed)
            if (saved := self.cache.get(key)) and saved[0] > time.monotonic():
                out.append(saved[1])
                continue
            status, payload = await self.request(provider, endpoint)
            items = []
            if isinstance(payload, dict) and provider == "XposedOrNot":
                breaches = payload.get("breaches")
                for group in breaches if isinstance(breaches, list) else []:
                    fields = group if isinstance(group, list) else [group]
                    items.extend(name for name in fields if isinstance(name, str) and 0 < len(name) <= 120)
                details = payload.get("exposedBreaches")
                detail_rows = details.get("breaches_details") if isinstance(details, dict) else None
                for entry in detail_rows if isinstance(detail_rows, list) else []:
                    if isinstance(entry, dict) and isinstance(entry.get("breach"), str):
                        items.append(entry["breach"][:120])
                items = list(dict.fromkeys(items))
            elif isinstance(payload, dict) and provider == "Gravatar":
                fields = ("display_name", "profile_url", "avatar_url", "description", "location")
                items = [{field: payload[field][:2000] for field in fields if isinstance(payload.get(field), str)}]
            result = {"provider": provider, "status": status, "items": items}
            if status in {"found", "not_found"}:
                self.remember(key, result)
            out.append(result)
        return out

    def remember(self, key, result):
        now = time.monotonic()
        if len(self.cache) >= 500:
            self.cache = {key: entry for key, entry in self.cache.items() if entry[0] > now}
            if len(self.cache) >= 500:
                self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (now + 3600, result)

    async def catalogue(self, name=None):
        attribution = {"provider": "Have I Been Pwned", "url": "https://haveibeenpwned.com/", "license": "CC BY 4.0"}
        if not self.live:
            return {"status": "mock", "breaches": [], "attribution": attribution}
        if name and (not name.isascii() or not all(char.isalnum() or char in " _.+-" for char in name)):
            return {"status": "not_found", "breaches": [], "attribution": attribution}
        cache_key = ("catalogue", name)
        if (saved := self.cache.get(cache_key)) and saved[0] > time.monotonic():
            return saved[1]
        status, payload = await self.request("Have I Been Pwned", f"{HIBP}/breach/{quote(name, safe='')}" if name else f"{HIBP}/breaches")
        entries = payload if isinstance(payload, list) else [payload]
        fields = ("Name", "Title", "BreachDate", "Description", "DataClasses")
        result = {"status": status, "breaches": [{key: value[key] for key in fields if key in value}
                                                 for value in entries if isinstance(value, dict)], "attribution": attribution}
        if status in {"found", "not_found"}:
            self.remember(cache_key, result)
        return result
