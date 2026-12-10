from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import secrets
import sqlite3
import time
import unicodedata
from contextlib import closing
from dataclasses import dataclass, field
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from fastapi import HTTPException, Request
from PIL import Image, ImageOps

from .auth import _auth_origin
from .scan_jobs import state_directory

GRAPH = "https://graph.facebook.com/v21.0"
DIALOG = "https://www.facebook.com/v21.0/dialog/oauth"
ATTEMPT_SECONDS = 300
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
MAX_PHOTO_DISTANCE = 8
FACEBOOK_HOSTS = {"facebook.com", "www.facebook.com", "m.facebook.com", "web.facebook.com", "mbasic.facebook.com"}
FACEBOOK_IMAGE_HOSTS = ("fbcdn.net", "fbsbx.com")
DISCOVERY_IMAGE_HOSTS = (*FACEBOOK_IMAGE_HOSTS, "idcrawl.com")
ID = re.compile(r"[0-9]{1,32}")
AVATAR = re.compile(r"data:image/(?:png|jpeg|gif|webp|avif);base64,([a-z0-9+/]+={0,2})", re.I)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    app_id: str
    app_secret: str = field(repr=False)
    redirect_uri: str


@dataclass
class Attempt:
    state: str
    profile: str
    settings: Settings
    expected_id: str
    expires_at: float
    status: str = "pending"
    message: str = ""


def settings(request: Request | None = None) -> Settings:
    app_id = os.getenv("FACEBOOK_APP_ID", "").strip()
    secret = os.getenv("FACEBOOK_APP_SECRET", "").strip()
    redirect = os.getenv("FACEBOOK_REDIRECT_URI", "").strip()
    missing = [name for name, value in (
        ("FACEBOOK_APP_ID", app_id),
        ("FACEBOOK_APP_SECRET", secret),
        ("FACEBOOK_REDIRECT_URI", redirect),
    ) if not value]
    if missing:
        raise HTTPException(503, f"Set {', '.join(missing)} in the root .env and restart the backend.")
    if not ID.fullmatch(app_id):
        raise HTTPException(503, "FACEBOOK_APP_ID must be the numeric App ID from the Meta dashboard.")
    if redirect != f"{_auth_origin()}/auth/facebook/callback":
        raise HTTPException(503, "Set FACEBOOK_REDIRECT_URI to APP_ORIGIN followed by /auth/facebook/callback.")
    return Settings(app_id, secret, f"{_auth_origin(request)}/auth/facebook/callback")


def profile_key(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in FACEBOOK_HOSTS or parsed.username is not None or parsed.port is not None:
        raise ValueError("Expected a direct Facebook profile URL.")
    path = parsed.path.strip("/").lower()
    if path == "profile.php":
        ids = parse_qs(parsed.query).get("id", [])
        if len(ids) == 1 and ID.fullmatch(ids[0]):
            return f"https://www.facebook.com/profile.php?id={ids[0]}"
    elif match := re.fullmatch(r"people/[^/]+/([0-9]{1,32})", path):
        return f"https://www.facebook.com/profile.php?id={match[1]}"
    elif re.fullmatch(r"[a-z0-9.]{1,100}", path) and path not in {
        "login", "l.php", "profile.php", "permalink.php", "story.php", "groups", "pages", "watch", "share", "marketplace",
    }:
        return f"https://www.facebook.com/{path}"
    raise ValueError("Expected a direct Facebook profile URL.")


def expected_id_for_profile(profile: str) -> str:
    try:
        raw = json.loads(os.getenv("FACEBOOK_PROFILE_BINDINGS") or "{}")
        if not isinstance(raw, dict):
            raise ValueError
        bindings = {}
        for url, account_id in raw.items():
            key = profile_key(url)
            if not isinstance(account_id, str) or not ID.fullmatch(account_id) or (key in bindings and bindings[key] != account_id):
                raise ValueError
            bindings[key] = account_id
        if len(set(bindings.values())) != len(bindings):
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(503, "FACEBOOK_PROFILE_BINDINGS must map verified Facebook profile URLs to unique app-scoped IDs.") from None
    if profile not in bindings:
        raise HTTPException(422, "Add this candidate's profile URL and trusted app-scoped ID to FACEBOOK_PROFILE_BINDINGS, then restart the backend.")
    return bindings[profile]


def begin(session_id: str, candidate: dict, request: Request | None = None) -> tuple[Attempt, str]:
    config = settings(request)
    try:
        target = profile_key(candidate["profile"])
    except ValueError:
        raise HTTPException(400, "Choose a direct Facebook profile URL to verify.") from None
    account_id = expected_id_for_profile(target)
    state = json.dumps({"candidateId": candidate["id"], "csrfToken": f"{session_id}.{secrets.token_urlsafe(32)}"}, separators=(",", ":"))
    attempt = Attempt(state, target, config, account_id, time.monotonic() + ATTEMPT_SECONDS)
    query = urlencode({
        "client_id": config.app_id, "redirect_uri": config.redirect_uri, "state": state,
        "scope": "public_profile", "response_type": "code",
    })
    return attempt, f"{DIALOG}?{query}"


def state_subject(state: str) -> tuple[str, str]:
    try:
        payload = json.loads(state)
        if not isinstance(payload, dict):
            raise ValueError
        candidate_id = payload["candidateId"]
        token = payload["csrfToken"]
        if not isinstance(candidate_id, str) or not isinstance(token, str):
            raise ValueError
        session_id, separator, nonce = token.partition(".")
        if not separator or not session_id or not nonce:
            raise ValueError
        return session_id, candidate_id
    except (KeyError, ValueError, RecursionError):
        raise HTTPException(400, "Facebook verification state is invalid. Start a new verification.") from None


def normalize_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.casefold())
    return " ".join("".join(char for char in text if not unicodedata.combining(char)).split())


def image_hash(data: bytes) -> int:
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image dimensions exceed the limit.")
        small = ImageOps.exif_transpose(image).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = small.tobytes()
    value = 0
    for y in range(8):
        for x in range(8):
            offset = y * 9 + x
            value = (value << 1) | int(pixels[offset] > pixels[offset + 1])
    return value


async def download_image(client: httpx.AsyncClient, url: str | None, hosts: tuple[str, ...]) -> bytes:
    try:
        parsed = urlsplit(url or "")
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.username is not None or parsed.port not in {None, 443}
                or not any(host == domain or host.endswith(f".{domain}") for domain in hosts)):
            raise ValueError
        async with client.stream("GET", url) as response:
            if response.status_code != 200 or not response.headers.get("content-type", "").lower().startswith("image/"):
                raise ValueError
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                data.extend(chunk)
                if len(data) > MAX_IMAGE_BYTES:
                    raise ValueError
            if not data:
                raise ValueError
            return bytes(data)
    except (ValueError, httpx.HTTPError):
        raise HTTPException(422, "A profile photo could not be retrieved from a supported image source.") from None


async def candidate_image(client: httpx.AsyncClient, candidate: dict) -> bytes:
    avatar = candidate.get("avatar_data_url") or ""
    if len(avatar) <= 250_000 and (inline := AVATAR.fullmatch(avatar)):
        return base64.b64decode(inline[1], validate=True)
    return await download_image(client, candidate.get("image_url"), DISCOVERY_IMAGE_HOSTS)


async def verify_account(attempt: Attempt, code: str, candidate: dict) -> str:
    config = attempt.settings
    try:
        async with asyncio.timeout(25), httpx.AsyncClient(timeout=8, follow_redirects=False, trust_env=False) as client:
            exchange = await client.get(f"{GRAPH}/oauth/access_token", params={
                "client_id": config.app_id, "client_secret": config.app_secret,
                "redirect_uri": config.redirect_uri, "code": code,
            })
            if exchange.status_code != 200:
                raise HTTPException(422, "Facebook rejected the authorization code. Start a new verification.")
            token = exchange.json()["access_token"]
            if not isinstance(token, str) or not token:
                raise ValueError
            response = await client.get(
                f"{GRAPH}/me", params={"fields": "id,name,picture.type(large)"},
                headers={"Authorization": f"Bearer {token}"},
            )
            if response.status_code != 200:
                raise HTTPException(422, "Facebook could not provide the signed-in profile.")
            profile = response.json()
            if profile.get("id") != attempt.expected_id:
                raise HTTPException(403, "The signed-in Facebook account does not own this candidate profile.")
            picture = profile.get("picture")
            photo = picture.get("data") if isinstance(picture, dict) else None
            if not isinstance(photo, dict) or photo.get("is_silhouette") is not False:
                raise HTTPException(422, "Add a custom Facebook profile photo before verifying.")
            name = profile.get("name")
            if not isinstance(name, str) or not normalize_name(name) or normalize_name(name) != normalize_name(candidate["display_name"]):
                raise HTTPException(422, "The Facebook name does not match the candidate name.")
            stored_photo = await candidate_image(client, candidate)
            facebook_photo = await download_image(client, photo.get("url"), FACEBOOK_IMAGE_HOSTS)
            distance = (image_hash(stored_photo) ^ image_hash(facebook_photo)).bit_count()
    except (httpx.HTTPError, TimeoutError):
        raise HTTPException(503, "Facebook verification is temporarily unavailable.") from None
    except (ValueError, TypeError, KeyError, AttributeError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "Facebook returned profile details or a photo that could not be checked.") from None

    if distance > MAX_PHOTO_DISTANCE:
        raise HTTPException(422, "The Facebook profile photo does not match the candidate photo.")
    return attempt.expected_id


def claim(app_id: str, facebook_id: str, owner: str, profile: str) -> None:
    try:
        directory = state_directory()
        directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(directory / "facebook_ownership.sqlite3", timeout=2)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS ownership (
                app_id TEXT NOT NULL, facebook_id TEXT NOT NULL, owner TEXT NOT NULL, profile TEXT NOT NULL,
                PRIMARY KEY (app_id, facebook_id), UNIQUE (app_id, profile)
            )""")
            db.execute("INSERT OR IGNORE INTO ownership VALUES (?, ?, ?, ?)", (app_id, facebook_id, owner, profile))
            row = db.execute(
                "SELECT owner, profile FROM ownership WHERE app_id = ? AND facebook_id = ?", (app_id, facebook_id)
            ).fetchone()
            if row != (owner, profile):
                raise HTTPException(409, "This Facebook account or candidate profile is already linked to another verification.")
    except (OSError, sqlite3.Error) as error:
        logger.warning("Could not store Facebook ownership (%s).", type(error).__name__)
        raise HTTPException(503, "Facebook ownership could not be recorded. Try again.") from None


def purge(owner: str) -> None:
    path = state_directory() / "facebook_ownership.sqlite3"
    if path.is_file():
        try:
            with closing(sqlite3.connect(path, timeout=2)) as db, db:
                db.execute("DELETE FROM ownership WHERE owner = ?", (owner,))
        except sqlite3.Error:
            raise HTTPException(503, "Facebook ownership data could not be removed. Try again.") from None


def is_verified(session: dict, candidate: dict) -> bool:
    proof = session.get("facebook_verifications", {}).get(candidate.get("id"))
    if not proof or proof.get("app_id") != os.getenv("FACEBOOK_APP_ID", "").strip() or proof.get("profile") != candidate.get("profile"):
        return False
    try:
        return proof.get("facebook_app_scoped_id") == expected_id_for_profile(profile_key(candidate["profile"]))
    except (HTTPException, ValueError):
        return False


def require_verified(session: dict, candidates: list[dict], *, testing: bool = False) -> None:
    if not testing and any(row["platform"] == "Facebook" and not is_verified(session, row) for row in candidates):
        raise HTTPException(403, "Verify each selected Facebook profile before checking it.")
