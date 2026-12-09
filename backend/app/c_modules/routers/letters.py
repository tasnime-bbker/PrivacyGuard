"""C1: RGPD / Tunisian Law 2004-63 / INPDP Request Letters & Tracking."""
from __future__ import annotations

import ipaddress
import json
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import unescape
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException
from jinja2 import Template
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.config import settings
from app.c_modules.core.database import LegalRequest, Profile, get_db
from app.c_modules.stubs.contracts import FIXTURE_FINDINGS, stub_mask_pii

router = APIRouter(prefix="/api/v1/letters", tags=["C1-letters"])

WHITELISTED_RECIPIENTS = {
    "dpo@annuaire-public.example.tn": "Annuaire Public Tunisie (DPO)",
    "privacy@forum-etudiants.example.tn": "Administration Forum Étudiants",
    "abuse@breach-catalogue.example.org": "Archive Breach Support",
    "contact@inpdp.nat.tn": "INPDP Tunisie",
    "dpo@example.tn": "DPO Test Sandbox",
}

CONTROLLER_DIRECTORY = [
    {
        "domain": "annuaire-public.example.tn",
        "controller_name": "Annuaire Public Tunisie",
        "dpo_email": "dpo@annuaire-public.example.tn",
        "whitelisted": True,
        "verified_on": "2026-11-29",
    },
    {
        "domain": "forum-etudiants.example.tn",
        "controller_name": "Administration Forum Étudiants",
        "dpo_email": "privacy@forum-etudiants.example.tn",
        "whitelisted": True,
        "verified_on": "2026-11-29",
    },
    {
        "domain": "breach-catalogue.example.org",
        "controller_name": "Archive Breach Support",
        "dpo_email": "abuse@breach-catalogue.example.org",
        "whitelisted": True,
        "verified_on": "2026-11-29",
    },
    {
        "domain": "inpdp.nat.tn",
        "controller_name": "Instance Nationale de Protection des Données Personnelles (INPDP)",
        "dpo_email": "contact@inpdp.nat.tn",
        "whitelisted": True,
        "verified_on": "2026-11-29",
    },
]

TEMPLATES: dict[str, dict[str, Template]] = {
    "erasure_art17": {
        "fr": Template(
            "Objet : Demande d'effacement de données personnelles (Article 17 RGPD / Loi 2004-63)\n\n"
            "Madame, Monsieur ({{ controller_name }}),\n\n"
            "En application de l'article 17 du RGPD et de la loi organique tunisienne n° 2004-63, "
            "je vous demande l'effacement immédiat des données personnelles me concernant à l'adresse : {{ source_url }}.\n"
            "Motif / Précision : {{ bounded_reason }}\n\n"
            "Conformément au délai légal d'un (1) mois, merci de me confirmer la suppression.\n"
            "Cordialement,\n{{ requester_name }}"
        ),
        "en": Template(
            "Subject: Personal Data Erasure Request (GDPR Art. 17 / Tunisian Law 2004-63)\n\n"
            "Dear {{ controller_name }},\n\n"
            "Pursuant to GDPR Article 17, I request the immediate erasure of personal data concerning me at: {{ source_url }}.\n"
            "Details: {{ bounded_reason }}\n\n"
            "Please confirm erasure within the statutory one-month period.\nSincerely,\n{{ requester_name }}"
        ),
        "ar": Template(
            "الموضوع: طلب محو المعطيات الشخصية (القانون الأساسي عدد 63 لسنة 2004 / الفصل 17 RGPD)\n\n"
            "السيد(ة) {{ controller_name }}،\n\n"
            "عملاً بأحكام القانون الأساسي عدد 63 لسنة 2004، أطلب محو معطياتي الشخصية المنشورة على الرابط: {{ source_url }}.\n"
            "التوضيح: {{ bounded_reason }}\n\n"
            "أرجو تأكيد التنفيذ في الأجل القانوني المحدد بشهر واحد.\nمع الشكر،\n{{ requester_name }}"
        ),
    },
    "access_art15": {
        "fr": Template(
            "Objet : Demande de droit d'accès aux données personnelles (Article 15 RGPD / Loi 2004-63)\n\n"
            "Madame, Monsieur ({{ controller_name }}),\n\n"
            "Je sollicite une copie lisible de l'ensemble des données me concernant détenues sur {{ source_url }}.\n"
            "Précision : {{ bounded_reason }}\n\n"
            "Cordialement,\n{{ requester_name }}"
        ),
        "en": Template(
            "Subject: Subject Access Request (GDPR Art. 15)\n\n"
            "Dear {{ controller_name }},\n\n"
            "Please provide a copy of all personal data held about me regarding {{ source_url }}.\n"
            "Context: {{ bounded_reason }}\n\nSincerely,\n{{ requester_name }}"
        ),
        "ar": Template(
            "الموضوع: طلب النفاذ إلى المعطيات الشخصية (الفصل 15 RGPD / القانون 2004-63)\n\n"
            "السيد(ة) {{ controller_name }}،\n"
            "أطلب نسخة من جميع معطياتي الشخصية المحفوظة لديكم بخصوص: {{ source_url }}.\n"
            "مع الشكر،\n{{ requester_name }}"
        ),
    },
    "rectification_art16": {
        "fr": Template(
            "Objet : Demande de rectification de données personnelles (Article 16 RGPD)\n\n"
            "Madame, Monsieur ({{ controller_name }}),\n\n"
            "Les informations publiées sur {{ source_url }} sont inexactes ou obsolètes ({{ bounded_reason }}). "
            "Je demande leur rectification immédiate.\nCordialement,\n{{ requester_name }}"
        ),
    },
    "objection_art21": {
        "fr": Template(
            "Objet : Exercice du droit d'opposition au traitement (Article 21 RGPD / Loi 2004-63)\n\n"
            "Madame, Monsieur ({{ controller_name }}),\n\n"
            "Je m'oppose au traitement et à la diffusion de mes données sur {{ source_url }} ({{ bounded_reason }}).\n"
            "Cordialement,\n{{ requester_name }}"
        ),
    },
    "delisting": {
        "fr": Template(
            "Objet : Demande de déréférencement moteur de recherche (Droit à l'oubli)\n\n"
            "À l'attention de {{ controller_name }},\n\n"
            "Je demande le déréférencement des résultats pointant vers {{ source_url }}.\n"
            "Motif : {{ bounded_reason }}\n\n"
            "Cordialement,\n{{ requester_name }}"
        ),
    },
    "inpdp_2004_63": {
        "fr": Template(
            "Objet : Plainte / Saisine INPDP (Loi organique tunisienne n° 2004-63)\n\n"
            "À l'attention de l'Instance Nationale de Protection des Données Personnelles (INPDP),\n\n"
            "Je porte à votre connaissance le maintien illicite de mes données sur {{ source_url }} "
            "par {{ controller_name }} malgré ma demande préalable.\n"
            "Détails : {{ bounded_reason }}\n\n"
            "Respectueusement,\n{{ requester_name }}"
        ),
    },
}


class LetterDraftRequest(BaseModel):
    finding_id: str = ""
    request_type: str = "erasure_art17"
    language: str = "fr"
    controller_name: str
    controller_email: str = ""
    controller_validated: bool = False
    source_url: str = ""
    bounded_reason: str = "Données personnelles exposées sans consentement préalable"
    evidence_hash: str = ""


class LetterSendRequest(BaseModel):
    channel: str = "copy"  # "copy" | "download" | "smtp"
    confirm_send: bool = False


class LetterStatusUpdate(BaseModel):
    status: str  # "ready" | "sent" | "replied" | "resolved" | "escalated"


class LetterEditRequest(BaseModel):
    subject: str | None = None
    body_text: str | None = None
    controller_name: str | None = None
    controller_email: str | None = None
    source_url: str | None = None


class SimulatedClockRequest(BaseModel):
    days_elapsed: int = 31


@router.get("/findings")
async def get_confirmed_findings_stub():
    """Contract I-16 stub: Confirmed findings from Member B with capture hashes."""
    return {"stub": True, "findings": FIXTURE_FINDINGS}


@router.get("/controllers")
async def identify_controller(domain: str = ""):
    """FR-S83: Controller/DPO identification assistant."""
    d = domain.lower().strip()
    matches = [c for c in CONTROLLER_DIRECTORY if not d or d in c["domain"] or d in c["controller_name"].lower()]
    return {"matches": matches, "all_whitelisted": list(WHITELISTED_RECIPIENTS.keys())}


@router.get("")
async def list_letters(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(LegalRequest).where(LegalRequest.user_id == user.id).order_by(LegalRequest.created_at.desc())
    )
    rows = res.scalars().all()
    now = datetime.now(timezone.utc)
    out = []
    for r in rows:
        days_left = None
        overdue = False
        if r.deadline_at:
            dl = r.deadline_at if r.deadline_at.tzinfo else r.deadline_at.replace(tzinfo=timezone.utc)
            delta = (dl - now).days
            days_left = delta
            overdue = delta < 0 and r.status in ("sent", "replied")
        bounded = {}
        try:
            bounded = json.loads(r.bounded_fields_json or "{}")
        except Exception:
            bounded = {}
        finding = next((f for f in FIXTURE_FINDINGS if f["id"] == r.finding_id), None)
        out.append({
            "id": r.id,
            "finding_id": r.finding_id,
            "request_type": r.request_type,
            "language": r.language,
            "controller_name": r.controller_name,
            "controller_email": r.controller_email,
            "controller_validated": r.controller_validated,
            "whitelisted_recipient": r.whitelisted_recipient,
            "send_channel": r.send_channel,
            "status": r.status,
            "subject": r.subject,
            "body_text": r.body_text,
            "source_url": bounded.get("source_url") or (finding["source_url"] if finding else ""),
            "bounded_reason": bounded.get("bounded_reason", ""),
            "finding_excerpt": finding["masked_excerpt"] if finding else "",
            "evidence_hash": r.evidence_hash,
            "recheck_status": r.recheck_status,
            "last_rechecked_at": r.last_rechecked_at.isoformat() if r.last_rechecked_at else None,
            "deadline_at": r.deadline_at.isoformat() if r.deadline_at else None,
            "days_remaining": days_left,
            "overdue": overdue,
            "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return out


@router.post("/generate")
async def generate_letter(
    body: LetterDraftRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    finding = next((f for f in FIXTURE_FINDINGS if f["id"] == body.finding_id), None)
    source_url = body.source_url or (finding["source_url"] if finding else "https://exemple.tn/profil")
    ev_hash = body.evidence_hash or (finding["capture_hash"] if finding else "SHA256-NON-FOURNI")

    # FR-S82: bounded short field sanitized via masking stub before local Jinja2 assembly
    safe_reason = stub_mask_pii(body.bounded_reason.strip()[:280])

    tpl_group = TEMPLATES.get(body.request_type) or TEMPLATES["erasure_art17"]
    tpl = tpl_group.get(body.language) or tpl_group["fr"]

    rendered = tpl.render(
        controller_name=body.controller_name,
        source_url=source_url,
        bounded_reason=safe_reason,
        evidence_hash=ev_hash,
        requester_name=user.display_name or user.email,
    )
    subject = rendered.splitlines()[0].replace("Objet :", "").replace("Subject:", "").replace("الموضوع:", "").strip()
    whitelisted = body.controller_email.lower().strip() in WHITELISTED_RECIPIENTS

    req = LegalRequest(
        user_id=user.id,
        finding_id=body.finding_id,
        request_type=body.request_type,
        language=body.language,
        controller_name=body.controller_name,
        controller_email=body.controller_email.strip(),
        controller_validated=body.controller_validated,
        whitelisted_recipient=whitelisted,
        status="ready" if body.controller_validated else "draft",
        subject=subject,
        body_text=rendered,
        bounded_fields_json=json.dumps({"bounded_reason": safe_reason, "source_url": source_url}, ensure_ascii=False),
        evidence_hash=ev_hash,
    )
    db.add(req)
    await db.flush()
    await log_audit(
        db,
        actor_id=user.id,
        action="c1.letter_generated",
        resource_type="legal_request",
        resource_id=req.id,
        metadata={"type": body.request_type, "lang": body.language, "whitelisted": whitelisted},
    )
    await db.commit()
    return {
        "id": req.id,
        "status": req.status,
        "subject": req.subject,
        "body_text": req.body_text,
        "whitelisted_recipient": whitelisted,
        "evidence_hash": ev_hash,
    }


@router.post("/{letter_id}/send")
async def send_letter(
    letter_id: str,
    body: LetterSendRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-S84: Copy/download or SMTP to whitelisted address ONLY after explicit confirmation."""
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")

    if not body.confirm_send:
        await log_audit(
            db,
            actor_id=user.id,
            action="c1.letter_send_blocked",
            resource_type="legal_request",
            resource_id=req.id,
            decision="deny",
            metadata={"reason": "missing_human_confirmation"},
        )
        await db.commit()
        raise HTTPException(status_code=400, detail="FR-S84: Explicit confirmation required before sending")

    if body.channel == "smtp":
        if not req.whitelisted_recipient or req.controller_email.lower() not in WHITELISTED_RECIPIENTS:
            raise HTTPException(status_code=403, detail="FR-S84: SMTP sending allowed only to whitelisted addresses")
        # Attempt SMTP delivery if local MailHog/SMTP is running; otherwise record sandbox dispatch
        try:
            msg = EmailMessage()
            msg["Subject"] = req.subject
            msg["From"] = settings.smtp_from
            msg["To"] = req.controller_email
            msg.set_content(req.body_text)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=2) as server:
                server.send_message(msg)
        except Exception:
            pass

    now = datetime.now(timezone.utc)
    req.send_channel = body.channel
    req.status = "sent"
    req.sent_at = now
    req.deadline_at = now + timedelta(days=30)

    await log_audit(
        db,
        actor_id=user.id,
        action="c1.letter_sent_confirmed",
        resource_type="legal_request",
        resource_id=req.id,
        metadata={"channel": body.channel, "deadline_days": 30},
    )
    await db.commit()
    return {
        "id": req.id,
        "status": req.status,
        "send_channel": req.send_channel,
        "sent_at": req.sent_at.isoformat(),
        "deadline_at": req.deadline_at.isoformat(),
    }


@router.post("/{letter_id}/status")
async def update_letter_status(
    letter_id: str,
    body: LetterStatusUpdate,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")
    req.status = body.status
    await log_audit(db, actor_id=user.id, action="c1.letter_status", resource_type="legal_request", resource_id=req.id, metadata={"status": body.status})
    await db.commit()
    return {"id": req.id, "status": req.status}


@router.patch("/{letter_id}")
async def edit_letter_draft(
    letter_id: str,
    body: LetterEditRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allow modifying a GDPR letter only before it is sent."""
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")
    if req.status not in ("draft", "ready"):
        raise HTTPException(status_code=400, detail="Impossible de modifier une lettre déjà envoyée ou clôturée.")

    if body.subject is not None:
        req.subject = body.subject.strip()
    if body.body_text is not None:
        req.body_text = body.body_text.strip()
    if body.controller_name is not None:
        req.controller_name = body.controller_name.strip()
    if body.controller_email is not None:
        req.controller_email = body.controller_email.strip()
        req.whitelisted_recipient = req.controller_email.lower() in WHITELISTED_RECIPIENTS
    if body.source_url is not None:
        try:
            bounded = json.loads(req.bounded_fields_json or "{}")
        except Exception:
            bounded = {}
        bounded["source_url"] = body.source_url.strip()
        req.bounded_fields_json = json.dumps(bounded, ensure_ascii=False)

    await log_audit(db, actor_id=user.id, action="c1.letter_edited", resource_type="legal_request", resource_id=req.id)
    await db.commit()
    return {"id": req.id, "status": req.status, "subject": req.subject}


@router.delete("/{letter_id}")
async def delete_letter_draft(
    letter_id: str,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allow deleting a GDPR letter only before it is sent."""
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")
    if req.status not in ("draft", "ready"):
        raise HTTPException(status_code=400, detail="Impossible de supprimer une lettre déjà envoyée ou clôturée.")

    await log_audit(db, actor_id=user.id, action="c1.letter_deleted", resource_type="legal_request", resource_id=req.id)
    await db.delete(req)
    await db.commit()
    return {"deleted": True, "id": letter_id}


@router.post("/{letter_id}/simulate-clock")
async def simulate_deadline_clock(
    letter_id: str,
    body: SimulatedClockRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Test FR-S85 1-month deadline engine with a simulated clock."""
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")
    if not req.sent_at:
        req.sent_at = datetime.now(timezone.utc) - timedelta(days=body.days_elapsed)
    else:
        base_sent = req.sent_at if req.sent_at.tzinfo else req.sent_at.replace(tzinfo=timezone.utc)
        req.sent_at = base_sent - timedelta(days=body.days_elapsed)
    req.deadline_at = req.sent_at + timedelta(days=30)
    await db.commit()
    dl = req.deadline_at if req.deadline_at.tzinfo else req.deadline_at.replace(tzinfo=timezone.utc)
    return {
        "id": req.id,
        "deadline_at": dl.isoformat(),
        "overdue": dl < datetime.now(timezone.utc),
    }


def _is_safe_public_url(url: str) -> tuple[bool, bool]:
    """Return (is_safe_to_fetch, is_fixture_placeholder)."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, False
    host = parsed.hostname.lower()
    if host.endswith((".example.tn", ".example.org", ".example.com", ".invalid", ".local")):
        return False, True
    if host in ("localhost", "127.0.0.1", "::1"):
        return False, False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False, False
    except ValueError:
        pass
    return True, False


@router.post("/{letter_id}/recheck")
async def trigger_periodic_recheck(
    letter_id: str,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-S87: Re-check target source URL and locate the user-concerned snippet."""
    res = await db.execute(select(LegalRequest).where(LegalRequest.id == letter_id, LegalRequest.user_id == user.id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Letter not found")

    try:
        bounded = json.loads(req.bounded_fields_json or "{}")
    except Exception:
        bounded = {}
    finding = next((f for f in FIXTURE_FINDINGS if f["id"] == req.finding_id), None)
    source_url = bounded.get("source_url") or (finding["source_url"] if finding else "")
    concerned_excerpt = finding["masked_excerpt"] if finding else bounded.get("bounded_reason", "")

    # Candidate highlight keywords from user display name and URL slug
    raw_name = (user.display_name or "").replace("(Synthétique)", "").strip()
    slug_parts = [p for p in re.split(r"[/\-_?=&]+", urlparse(source_url).path) if len(p) >= 3]
    highlight_terms = [t for t in ([raw_name] + slug_parts[-2:]) if t]

    http_status: int | None = None
    matched_snippet = ""
    safe_fetch, is_fixture = _is_safe_public_url(source_url)

    if req.status == "resolved":
        req.recheck_status = "removed_verified"
    elif is_fixture:
        req.recheck_status = "still_indexed_monitor"
        matched_snippet = concerned_excerpt or "Extrait de démonstration associé à l'empreinte SHA-256."
    elif safe_fetch:
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                resp = await client.get(source_url, headers={"User-Agent": "PrivacyGuard-Recheck/1.0"})
                http_status = resp.status_code
                if resp.status_code in (404, 410):
                    req.recheck_status = "removed_verified"
                else:
                    plain = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", resp.text or "")))
                    found_pos = -1
                    for term in highlight_terms:
                        idx = plain.lower().find(term.lower())
                        if idx != -1:
                            found_pos = idx
                            break
                    if found_pos != -1:
                        start = max(0, found_pos - 90)
                        end = min(len(plain), found_pos + 180)
                        matched_snippet = f"...{plain[start:end].strip()}..."
                        req.recheck_status = "still_indexed_monitor"
                    else:
                        req.recheck_status = "not_found_on_page"
                        matched_snippet = plain[:220].strip()
        except Exception:
            req.recheck_status = "unreachable_source"
    else:
        req.recheck_status = "still_indexed_monitor"

    req.last_rechecked_at = datetime.now(timezone.utc)
    await log_audit(
        db,
        actor_id=user.id,
        action="c1.letter_recheck",
        resource_type="legal_request",
        resource_id=req.id,
        metadata={"recheck_status": req.recheck_status, "http_status": http_status},
    )
    await db.commit()
    return {
        "id": req.id,
        "recheck_status": req.recheck_status,
        "last_rechecked_at": req.last_rechecked_at.isoformat(),
        "source_url": source_url,
        "is_fixture": is_fixture,
        "http_status": http_status,
        "concerned_excerpt": concerned_excerpt,
        "matched_snippet": matched_snippet,
        "highlight_terms": highlight_terms,
    }
