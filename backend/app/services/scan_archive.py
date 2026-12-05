from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import mimetypes
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

logger = logging.getLogger(__name__)
LOCAL_USER = str(UUID(int=0))
SECRET_PATH = re.compile(r"(?:cookies?|credentials?|secrets?|tokens?|chrome[_-]?profile|user data|^\.env(?:\.|$)|\.(?:key|pem|p12|pfx)$)", re.I)
SECRET_CONTENT = re.compile(
    rb'(?i)(?:-----BEGIN [^\r\n]+PRIVATE KEY-----|\b(?:Bearer\s+|api[_-]?key[=:]\s*)[A-Za-z0-9_.-]{16,}'
    rb'|"(?:authorization|password|access_token|refresh_token|sessionid|api_key|cookie|set-cookie)"\s*:\s*"[^"\r\n]{8,}")'
)
ALLOWED_SUFFIXES = {".json", ".xlsx", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".log", ".txt"}


def canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class ArchiveError(RuntimeError):
    pass


class ArchiveStore(Protocol):
    async def get(self, scan_id: str, owner: str | None = None) -> dict | None: ...
    async def put(self, table: str, value: dict | list[dict]) -> None: ...
    async def upload(self, key: str, content: bytes, content_type: str) -> None: ...
    async def download(self, key: str) -> bytes: ...
    async def delete(self, scan: dict) -> None: ...
    async def expired(self, now: str) -> list[dict]: ...
    async def for_owner(self, owner: str) -> list[dict]: ...


class MockArchive:
    """Process-local archive with no outbound calls."""

    def __init__(self):
        self.tables: dict[str, dict] = {name: {} for name in ("scan_sessions", "candidates", "scrape_results")}
        self.objects: dict[str, bytes] = {}

    async def get(self, scan_id, owner=None):
        row = self.tables["scan_sessions"].get(scan_id)
        return dict(row) if row and (owner is None or owner == row["user_id"]) else None

    async def put(self, table, value):
        for row in value if isinstance(value, list) else [value]:
            key = row["id"] if table == "scan_sessions" else (row["session_id"], row["id"])
            self.tables[table][key] = dict(row)

    async def upload(self, key, content, content_type):
        self.objects[key] = content

    async def download(self, key):
        return self.objects[key]

    async def delete(self, scan):
        for key in scan["file_manifest"]:
            self.objects.pop(key, None)
        self.tables["scan_sessions"].pop(scan["id"], None)
        for table in ("candidates", "scrape_results"):
            self.tables[table] = {key: value for key, value in self.tables[table].items() if key[0] != scan["id"]}

    async def expired(self, now):
        return [row.copy() for row in self.tables["scan_sessions"].values() if row["expires_at"] <= now]

    async def for_owner(self, owner):
        return [row.copy() for row in self.tables["scan_sessions"].values() if row["user_id"] == owner]


class SupabaseArchive:
    def __init__(self, url: str, key: str, bucket: str):
        parsed = urlsplit(url)
        if not key or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise ValueError("Configure an HTTPS Supabase URL and backend service-role key.")
        self.url = url.rstrip("/")
        self.headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        self.bucket = quote(bucket, safe="")
        self.private_bucket_verified = False

    async def request(self, method, path, *, headers=None, **kwargs):
        try:
            async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
                response = await client.request(method, f"{self.url}{path}", headers={**self.headers, **(headers or {})}, **kwargs)
                response.raise_for_status()
                return response
        except httpx.HTTPStatusError as error:
            raise ArchiveError(f"Supabase archive request returned HTTP {error.response.status_code}.") from None
        except httpx.RequestError:
            raise ArchiveError("Supabase archive service could not be reached.") from None

    async def get(self, scan_id, owner=None):
        params = {"id": f"eq.{scan_id}", "limit": 1}
        if owner is not None:
            params["user_id"] = f"eq.{owner}"
        response = await self.request("GET", "/rest/v1/scan_sessions", params=params)
        rows = response.json()
        return rows[0] if rows else None

    async def put(self, table, value):
        await self.request("POST", f"/rest/v1/{table}", json=value, headers={"Prefer": "resolution=merge-duplicates"})

    async def upload(self, key, content, content_type):
        if not self.private_bucket_verified:
            bucket = (await self.request("GET", f"/storage/v1/bucket/{self.bucket}")).json()
            if bucket.get("public") is not False:
                raise ArchiveError("Configure a private archive bucket before uploading.")
            self.private_bucket_verified = True
        path = f"/storage/v1/object/{self.bucket}/{quote(key, safe='/')}"
        await self.request("POST", path, content=content, headers={"x-upsert": "true", "Content-Type": content_type})

    async def download(self, key):
        path = f"/storage/v1/object/authenticated/{self.bucket}/{quote(key, safe='/')}"
        return (await self.request("GET", path)).content

    async def delete(self, scan):
        files = list(scan["file_manifest"])
        for offset in range(0, len(files), 100):
            await self.request("DELETE", f"/storage/v1/object/{self.bucket}", json={"prefixes": files[offset:offset + 100]})
        await self.request("DELETE", "/rest/v1/scan_sessions", params={"id": f"eq.{scan['id']}", "user_id": f"eq.{scan['user_id']}"})

    async def expired(self, now):
        response = await self.request("GET", "/rest/v1/scan_sessions", params={"expires_at": f"lte.{now}", "order": "expires_at.asc", "limit": 100})
        return response.json()

    async def for_owner(self, owner):
        rows = []
        for offset in range(0, 10000, 100):
            response = await self.request("GET", "/rest/v1/scan_sessions", params={"user_id": f"eq.{owner}", "order": "created_at.desc,id.asc", "limit": 100, "offset": offset})
            page = response.json()
            rows.extend(page)
            if len(page) < 100:
                return rows
        raise ArchiveError("The account archive exceeded the supported scan limit.")


@dataclass(frozen=True)
class ArchiveFile:
    path: Path
    key: str
    sha256: str


def sensitive_content(content: bytes) -> bool:
    if SECRET_CONTENT.search(content):
        return True
    return any(value and len(value) >= 12 and value.encode() in content for name, value in os.environ.items()
               if name.endswith(("_API_KEY", "_TOKEN", "_ROLE_KEY", "_PASSWORD", "_SECRET")))


def archive_files(root: Path, *, confirmed: bool) -> tuple[list[ArchiveFile], list[dict]]:
    files = []
    excluded = []
    for directory, subdirectories, names in os.walk(root):
        parent = Path(directory)
        for name in subdirectories[:]:
            path = parent / name
            if SECRET_PATH.search(name) or path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                subdirectories.remove(name)
                excluded.append({"path": path.relative_to(root).as_posix(), "reason": "restricted directory"})
        for name in sorted(names):
            path = parent / name
            local = path.relative_to(root)
            if not confirmed and local.parts[0] == "idcrawl":
                reason = "unconfirmed profile discovery"
            elif path.is_symlink() or not path.is_file() or SECRET_PATH.search(name) or path.suffix.lower() not in ALLOWED_SUFFIXES:
                reason = "restricted path or file type"
            else:
                content = path.read_bytes()
                reason = "credential pattern" if sensitive_content(content) else None
            if reason:
                excluded.append({"path": local.as_posix(), "reason": reason})
            else:
                files.append(ArchiveFile(path, f"{root.name}/{local.as_posix()}", digest(content)))
    return files, sorted(excluded, key=lambda entry: entry["path"])


class ScanArchive:
    def __init__(self, store: ArchiveStore, key: bytes, retention_days: int, *, remote: bool = False):
        if len(key) != 32 or retention_days < 1:
            raise ValueError("Configure a 32-byte scan encryption key and positive retention period.")
        self.store = store
        self.key = key
        self.retention_days = retention_days
        self.remote = remote
        self.lock = asyncio.Lock()

    def cipher(self, owner: str) -> AESGCM:
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=UUID(owner).bytes, info=b"privacyguard scan index v1").derive(self.key)
        return AESGCM(key)

    def encrypt(self, owner: str, value: object, purpose: str) -> str:
        nonce = os.urandom(12)
        return base64.urlsafe_b64encode(nonce + self.cipher(owner).encrypt(nonce, canonical_json(value), purpose.encode())).decode()

    def decrypt(self, owner: str, value: str, purpose: str):
        ciphertext = base64.urlsafe_b64decode(value)
        return json.loads(self.cipher(owner).decrypt(ciphertext[:12], ciphertext[12:], purpose.encode()))

    async def mirror(self, scan_id: str, owner: str, created_at: str, root: Path, snapshot: dict):
        async with self.lock:
            previous = await self.store.get(scan_id, owner)
            if previous and previous["archive_state"] == "deleting":
                raise ArchiveError("The scan archive is pending deletion.")
            expires_at = (datetime.fromisoformat(created_at) + timedelta(days=self.retention_days)).isoformat()
            if datetime.fromisoformat(expires_at) <= datetime.now(timezone.utc):
                return
            files, excluded = await asyncio.to_thread(archive_files, root, confirmed=bool(snapshot["selected_candidates"]))
            manifest = dict(previous["file_manifest"] if previous else {})
            manifest.update({file.key: file.sha256 for file in files})
            row = {"id": scan_id, "user_id": owner, "created_at": created_at, "expires_at": expires_at,
                   "archive_state": "pending", "archive_error": None, "file_manifest": manifest, "excluded_files": excluded}
            await self.store.put("scan_sessions", row)
            try:
                for file in files:
                    content = await asyncio.to_thread(file.path.read_bytes)
                    if sensitive_content(content) or digest(content) != file.sha256:
                        raise ArchiveError("A session artifact changed before upload.")
                    content_type = mimetypes.guess_type(file.path.name)[0] or "application/octet-stream"
                    await self.store.upload(file.key, content, content_type)
                    if digest(await self.store.download(file.key)) != file.sha256:
                        raise ArchiveError(f"SHA-256 mismatch for {file.key.split('/', 1)[1]}.")
                await self.index(scan_id, owner, created_at, snapshot)
            except Exception as error:
                row["archive_state"] = "failed"
                row["archive_error"] = str(error) if isinstance(error, ArchiveError) else "Archive operation failed."
                await self.store.put("scan_sessions", row)
                raise
            row["archive_state"] = "complete"
            await self.store.put("scan_sessions", row)

    async def index(self, scan_id, owner, collected_at, snapshot):
        common = {"session_id": scan_id, "user_id": owner}
        candidates = [{**common, "id": row["id"], "platform": row["platform"],
                       "payload": {"ciphertext": self.encrypt(owner, row, f"candidate:{scan_id}:{row['id']}")}}
                      for row in snapshot["selected_candidates"] if row.get("id") and row.get("platform")]
        results = []
        records = [(run["platform"], run.get("profile", ""), run) for run in snapshot["agent_runs"] if run.get("platform")]
        records.extend(("Public Search", row["url"], row) for row in snapshot["results"] if row.get("url"))
        for platform, url, value in records:
            if sensitive_content(canonical_json(value)):
                continue
            content_hash = digest(canonical_json(value))
            record_id = str(uuid5(NAMESPACE_URL, f"{scan_id}:{platform}:{content_hash}"))
            purpose = f"result:{scan_id}:{record_id}"
            results.append({**common, "id": record_id, "platform": platform, "url": self.encrypt(owner, url, f"{purpose}:url"),
                            "output": {"ciphertext": self.encrypt(owner, value, purpose)},
                            "collected_at": collected_at, "content_hash": content_hash})
        for table, rows in (("candidates", candidates), ("scrape_results", results)):
            for offset in range(0, len(rows), 20):
                await self.store.put(table, rows[offset:offset + 20])

    async def delete(self, scan_id: str, owner: str):
        async with self.lock:
            if row := await self.store.get(scan_id, owner):
                row["archive_state"] = "deleting"
                await self.store.put("scan_sessions", row)
                await self.store.delete(row)

    async def cleanup(self):
        cutoff = datetime.now(timezone.utc).isoformat()
        while batch := await self.store.expired(cutoff):
            for row in batch:
                await self.delete(row["id"], row["user_id"])

    async def snapshot(self, scan_id, owner, folder):
        row = await self.store.get(scan_id, owner)
        if not row or row["archive_state"] != "complete" or datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            return None
        key = f"{folder}/results.json"
        checksum = row["file_manifest"].get(key)
        if not checksum:
            return None
        content = await self.store.download(key)
        if digest(content) != checksum:
            raise ArchiveError("The archived results failed SHA-256 verification.")
        return row, content


def configured_archive() -> ScanArchive:
    mode = os.getenv("SCAN_ARCHIVE_MODE", "mock").lower()
    days = int(os.getenv("SCAN_RETENTION_DAYS", "30"))
    if mode == "mock":
        return ScanArchive(MockArchive(), os.urandom(32), days)
    if mode != "supabase":
        raise ValueError("SCAN_ARCHIVE_MODE must be mock or supabase.")
    key = base64.b64decode(os.getenv("SCAN_ENCRYPTION_KEY", ""), altchars=b"-_", validate=True)
    store = SupabaseArchive(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_SERVICE_ROLE_KEY", ""),
                            os.getenv("SCAN_ARCHIVE_BUCKET", "scan-artifacts"))
    return ScanArchive(store, key, days, remote=True)
