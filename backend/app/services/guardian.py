from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException

from .auth import limits, principal
from .scan_jobs import state_directory

CAPABILITIES = {"discovery", "public_search", "social_scrape", "email_checks", "cloud_archive"}


def enabled():
    import os

    return os.getenv("GUARDIAN_ENABLED", "false").casefold() == "true"


def audit(action: str, outcome: str):
    directory = state_directory()
    directory.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(directory / "audit.sqlite3", isolation_level=None)
    try:
        connection.execute("create table if not exists events (id integer primary key, at text not null, action text not null, outcome text not null, previous text not null, digest text not null)")
        connection.execute("begin immediate")
        last = connection.execute("select digest from events order by id desc limit 1").fetchone()
        previous = last[0] if last else "0" * 64
        at = datetime.now(timezone.utc).isoformat()
        fingerprint = hashlib.sha256(f"{previous}\n{at}\n{action}\n{outcome}".encode()).hexdigest()
        connection.execute("insert into events (at, action, outcome, previous, digest) values (?, ?, ?, ?, ?)",
                           (at, action, outcome, previous, fingerprint))
        connection.execute("commit")
    finally:
        connection.close()


def check(action: str, context: dict):
    if not enabled():
        return
    if action not in CAPABILITIES:
        raise ValueError("Unknown Guardian action.")
    account = principal.get()
    if account is None or not account.verified or not context.get("verified") or context.get("owner_id") != account.id:
        audit(action, "denied")
        raise HTTPException(403, "A verified email is required.")
    if not context.get("consents", {}).get(action):
        audit(action, "denied")
        raise HTTPException(403, "Consent is required for this action.")
    try:
        limits.check(("guardian", account.id, action), 12, 3600)
    except HTTPException:
        audit(action, "rate_limited")
        raise
    audit(action, "allowed")
