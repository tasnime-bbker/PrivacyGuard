"""Tamper-evident hash-chained Audit Log (Contract I-05 from Member A)."""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.crypto import sha256_hex
from app.c_modules.core.database import AuditLog

GENESIS_HASH = "0" * 64
EMAIL_SCRUB_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE_SCRUB_RE = re.compile(r"\+216[\s.\-]?\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}")


def _scrub_pii(text: str) -> str:
    out = EMAIL_SCRUB_RE.sub("<EMAIL_REDACTED>", text)
    return PHONE_SCRUB_RE.sub("<PHONE_REDACTED>", out)


def _compute_entry_hash(
    prev_hash: str,
    event_id: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    decision: str,
    metadata_str: str,
) -> str:
    payload = "|".join([
        prev_hash,
        event_id,
        actor_id,
        action,
        resource_type,
        resource_id or "",
        decision,
        metadata_str,
    ])
    return sha256_hex(payload)


async def log_audit(
    db: AsyncSession,
    *,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    decision: str = "allow",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    safe_meta: dict[str, Any] = {}
    for k, v in (metadata or {}).items():
        safe_meta[k] = _scrub_pii(v) if isinstance(v, str) else v

    res = await db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
    last = res.scalar_one_or_none()
    prev_hash = last.entry_hash if last else GENESIS_HASH

    event_id = str(uuid.uuid4())
    meta_str = json.dumps(safe_meta, sort_keys=True, ensure_ascii=False)
    rid = resource_id or ""
    entry_hash = _compute_entry_hash(
        prev_hash, event_id, actor_id, action, resource_type, rid, decision, meta_str
    )

    row = AuditLog(
        event_id=event_id,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=rid,
        decision=decision,
        metadata_json=meta_str,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.add(row)
    await db.flush()
    return row


async def verify_audit_chain(db: AsyncSession) -> dict[str, Any]:
    res = await db.execute(select(AuditLog).order_by(AuditLog.id.asc()))
    rows = res.scalars().all()
    expected_prev = GENESIS_HASH
    for r in rows:
        if r.prev_hash != expected_prev:
            return {"valid": False, "broken_at_id": r.id, "checked": len(rows)}
        expected_hash = _compute_entry_hash(
            r.prev_hash,
            r.event_id,
            r.actor_id,
            r.action,
            r.resource_type,
            r.resource_id,
            r.decision,
            r.metadata_json,
        )
        if r.entry_hash != expected_hash:
            return {"valid": False, "broken_at_id": r.id, "checked": len(rows)}
        expected_prev = r.entry_hash
    return {"valid": True, "checked": len(rows), "head_hash": expected_prev}
