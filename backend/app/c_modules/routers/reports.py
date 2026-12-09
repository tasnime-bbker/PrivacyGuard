"""C2: Incident Reports, Verified Recipient Directory, Evidence Dossier & Escalation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import IncidentReport, Profile, get_db
from app.c_modules.stubs.contracts import FIXTURE_FINDINGS, stub_mask_pii

router = APIRouter(prefix="/api/v1/reports", tags=["C2-reports"])

# FR-S101: Hand-verified institutional & platform recipient directory with 'verified_on' dates
VERIFIED_RECIPIENTS = [
    {
        "id": "rec-inpdp",
        "name": "INPDP — Instance Nationale de Protection des Données Personnelles",
        "kind": "DPA (Tunisie)",
        "email": "contact@inpdp.nat.tn",
        "portal_url": "https://www.inpdp.nat.tn/",
        "verified_on": "2026-11-29",
        "supported_categories": ["breach", "impersonation", "harassment", "fraud"],
    },
    {
        "id": "rec-cnil",
        "name": "CNIL — Commission Nationale de l'Informatique et des Libertés",
        "kind": "EU DPA",
        "email": "plaintes@cnil.fr",
        "portal_url": "https://www.cnil.fr/fr/plaintes",
        "verified_on": "2026-11-29",
        "supported_categories": ["breach", "impersonation", "fraud"],
    },
    {
        "id": "rec-tuncert",
        "name": "ANSI / TunCERT — Agence Nationale de la Sécurité Informatique",
        "kind": "CERT National",
        "email": "cert@ansi.tn",
        "portal_url": "https://www.ansi.tn/",
        "verified_on": "2026-11-29",
        "supported_categories": ["fraud", "breach", "impersonation"],
    },
    {
        "id": "rec-meta",
        "name": "Meta Safety & Impersonation Reporting",
        "kind": "Plateforme",
        "email": "support-impersonation@meta.example",
        "portal_url": "https://www.facebook.com/help/contact/295309487309948",
        "verified_on": "2026-11-29",
        "supported_categories": ["impersonation", "intimate_content", "harassment"],
    },
    {
        "id": "rec-google",
        "name": "Google Legal Removal & Phishing Report",
        "kind": "Plateforme",
        "email": "removals@google.example",
        "portal_url": "https://support.google.com/legal/troubleshooter/1114905",
        "verified_on": "2026-11-29",
        "supported_categories": ["intimate_content", "fraud", "impersonation"],
    },
    {
        "id": "rec-cybercrime",
        "name": "Unité Nationale de Lutte contre la Cybercriminalité",
        "kind": "Autorité Judiciaire",
        "email": "signalement@cybercrime.interieur.example.tn",
        "portal_url": "https://www.interieur.gov.tn/",
        "verified_on": "2026-11-29",
        "supported_categories": ["intimate_content", "harassment", "fraud", "impersonation"],
    },
]

CATEGORY_LABELS = {
    "impersonation": "Usurpation d'identité",
    "intimate_content": "Contenu intime non consenti",
    "harassment": "Cyberharcèlement",
    "breach": "Non-respect RGPD / Fuite de données",
    "fraud": "Fraude / Hameçonnage",
}

CATEGORY_TEMPLATES = {
    "impersonation": "Signalement d'usurpation d'identité / faux profil exploitant mes données personnelles.",
    "intimate_content": "Signalement urgent de diffusion non consentie de contenu intime (retrait prioritaire).",
    "harassment": "Signalement de cyberharcèlement ciblé et divulgation malveillante d'informations personnelles.",
    "breach": "Notification de non-respect RGPD ou fuite de données personnelles exposant mes informations.",
    "fraud": "Signalement d'escroquerie / campagne d'hameçonnage usurpant une identité ou organisation.",
}


class ReportCreateRequest(BaseModel):
    category: str  # predefined key OR custom category text
    language: str = "fr"
    recipient_id: str
    title: str
    incident_summary: str
    evidence_url: str = ""
    capture_hash: str = ""
    finding_id: str = ""


class ReportEditRequest(BaseModel):
    title: str | None = None
    category: str | None = None
    draft_text: str | None = None
    evidence_url: str | None = None


class ReportValidateRequest(BaseModel):
    edited_draft: str | None = None
    human_validated: bool = True


class ReportEscalateRequest(BaseModel):
    authority_recipient_id: str = "rec-inpdp"
    escalation_note: str


@router.get("/recipients")
async def get_verified_recipients():
    return VERIFIED_RECIPIENTS


@router.get("")
async def list_reports(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(IncidentReport).where(IncidentReport.user_id == user.id).order_by(IncidentReport.created_at.desc())
    )
    rows = res.scalars().all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "language": r.language,
            "recipient_id": r.recipient_id,
            "recipient_name": r.recipient_name,
            "recipient_email": r.recipient_email,
            "recipient_verified_on": r.recipient_verified_on,
            "human_validated": r.human_validated,
            "status": r.status,
            "title": r.title,
            "draft_text": r.draft_text,
            "evidence_dossier": json.loads(r.evidence_dossier_json or "{}"),
            "escalation_chronology": json.loads(r.escalation_chronology_json or "[]"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/draft")
async def create_report_draft(
    body: ReportCreateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    recipient = next((r for r in VERIFIED_RECIPIENTS if r["id"] == body.recipient_id), None)
    if not recipient:
        raise HTTPException(status_code=400, detail="Unknown recipient_id")

    finding = next((f for f in FIXTURE_FINDINGS if f["id"] == body.finding_id), None)
    ev_url = body.evidence_url or (finding["source_url"] if finding else "https://exemple.tn/incident")
    ev_hash = body.capture_hash or (
        finding["capture_hash"] if finding else hashlib.sha256(body.incident_summary.encode("utf-8")).hexdigest()
    )

    masked_summary = stub_mask_pii(body.incident_summary)
    clean_category = (body.category or "breach").strip()[:80] or "breach"
    category_label = CATEGORY_LABELS.get(clean_category, clean_category)
    base_tpl = CATEGORY_TEMPLATES.get(
        clean_category,
        f"Signalement motivé au titre de la catégorie « {category_label} ».",
    )
    now_iso = datetime.now(timezone.utc).isoformat()

    draft = (
        f"Objet : {body.title}\n"
        f"À l'attention de : {recipient['name']} ({recipient['email']})\n"
        f"Catégorie : {category_label}\n\n"
        f"{base_tpl}\n\n"
        f"Faits constatés : {masked_summary}\n"
        f"URL concernée : {ev_url}\n"
        f"Date du constat : {now_iso[:10]}\n"
    )

    dossier = {
        "capture_reference": finding["id"] if finding else "manual-upload",
        "source_url": ev_url,
        "capture_sha256": ev_hash,
        "captured_at": finding["captured_at"] if finding else now_iso,
        "consultation_history": [
            {"timestamp": now_iso, "event": "Dossier de preuves généré par l'utilisateur"},
        ],
    }
    chronology = [
        {"date": now_iso, "actor": "Utilisateur", "event": f"Brouillon créé ({category_label})"},
    ]

    rep = IncidentReport(
        user_id=user.id,
        category=clean_category,
        language=body.language,
        recipient_id=recipient["id"],
        recipient_name=recipient["name"],
        recipient_email=recipient["email"],
        recipient_verified_on=recipient["verified_on"],
        human_validated=False,
        status="draft",
        title=body.title,
        draft_text=draft,
        evidence_dossier_json=json.dumps(dossier, ensure_ascii=False),
        escalation_chronology_json=json.dumps(chronology, ensure_ascii=False),
    )
    db.add(rep)
    await db.flush()
    await log_audit(
        db,
        actor_id=user.id,
        action="c2.report_drafted",
        resource_type="incident_report",
        resource_id=rep.id,
        metadata={"category": rep.category, "recipient": recipient["id"]},
    )
    await db.commit()
    return {
        "id": rep.id,
        "status": rep.status,
        "human_validated": rep.human_validated,
        "draft_text": rep.draft_text,
        "evidence_dossier": dossier,
    }


@router.post("/{report_id}/validate")
async def validate_and_submit_report(
    report_id: str,
    body: ReportValidateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-S103: Mandatory human validation before submission."""
    res = await db.execute(select(IncidentReport).where(IncidentReport.id == report_id, IncidentReport.user_id == user.id))
    rep = res.scalar_one_or_none()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    if not body.human_validated:
        raise HTTPException(status_code=400, detail="FR-S103: Human validation is mandatory")

    if body.edited_draft is not None:
        rep.draft_text = body.edited_draft
    rep.human_validated = True
    rep.status = "submitted"

    now_iso = datetime.now(timezone.utc).isoformat()
    chronology = json.loads(rep.escalation_chronology_json or "[]")
    chronology.append({"date": now_iso, "actor": "Utilisateur", "event": "Validation humaine effectuée & signalement soumis"})
    rep.escalation_chronology_json = json.dumps(chronology, ensure_ascii=False)

    dossier = json.loads(rep.evidence_dossier_json or "{}")
    dossier.setdefault("consultation_history", []).append({"timestamp": now_iso, "event": "Dossier validé et exporté"})
    rep.evidence_dossier_json = json.dumps(dossier, ensure_ascii=False)

    await log_audit(db, actor_id=user.id, action="c2.report_validated_submitted", resource_type="incident_report", resource_id=rep.id)
    await db.commit()
    return {"id": rep.id, "status": rep.status, "human_validated": rep.human_validated}


@router.post("/{report_id}/escalate")
async def escalate_to_authority(
    report_id: str,
    body: ReportEscalateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-S86: Escalation dossier for INPDP / EU DPA with chronology."""
    res = await db.execute(select(IncidentReport).where(IncidentReport.id == report_id, IncidentReport.user_id == user.id))
    rep = res.scalar_one_or_none()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    if not rep.human_validated:
        raise HTTPException(status_code=400, detail="Validate the report before escalating")

    auth = next((r for r in VERIFIED_RECIPIENTS if r["id"] == body.authority_recipient_id), VERIFIED_RECIPIENTS[0])
    now_iso = datetime.now(timezone.utc).isoformat()
    chronology = json.loads(rep.escalation_chronology_json or "[]")
    chronology.append({"date": now_iso, "actor": auth["name"], "event": f"Escalade ouverte : {body.escalation_note}"})
    rep.escalation_chronology_json = json.dumps(chronology, ensure_ascii=False)
    rep.status = "escalated"
    await log_audit(db, actor_id=user.id, action="c2.report_escalated", resource_type="incident_report", resource_id=rep.id, metadata={"authority": auth["id"]})
    await db.commit()
    return {"id": rep.id, "status": rep.status, "chronology": chronology, "authority": auth}


@router.patch("/{report_id}")
async def edit_report_draft(
    report_id: str,
    body: ReportEditRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allow editing a report draft before it is validated/submitted."""
    res = await db.execute(select(IncidentReport).where(IncidentReport.id == report_id, IncidentReport.user_id == user.id))
    rep = res.scalar_one_or_none()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    if rep.status != "draft" or rep.human_validated:
        raise HTTPException(status_code=400, detail="Impossible de modifier un signalement déjà validé ou soumis.")

    if body.title is not None:
        rep.title = body.title.strip()
    if body.category is not None:
        rep.category = body.category.strip()[:80] or rep.category
    if body.draft_text is not None:
        rep.draft_text = body.draft_text.strip()
    if body.evidence_url is not None:
        dossier = json.loads(rep.evidence_dossier_json or "{}")
        dossier["source_url"] = body.evidence_url.strip()
        rep.evidence_dossier_json = json.dumps(dossier, ensure_ascii=False)

    await log_audit(db, actor_id=user.id, action="c2.report_edited", resource_type="incident_report", resource_id=rep.id)
    await db.commit()
    return {"id": rep.id, "title": rep.title, "category": rep.category, "status": rep.status}


@router.delete("/{report_id}")
async def delete_report_draft(
    report_id: str,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allow deleting a report draft before validation/submission."""
    res = await db.execute(select(IncidentReport).where(IncidentReport.id == report_id, IncidentReport.user_id == user.id))
    rep = res.scalar_one_or_none()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    if rep.status != "draft" or rep.human_validated:
        raise HTTPException(status_code=400, detail="Impossible de supprimer un signalement déjà validé ou soumis.")

    await log_audit(db, actor_id=user.id, action="c2.report_deleted", resource_type="incident_report", resource_id=rep.id)
    await db.delete(rep)
    await db.commit()
    return {"deleted": True, "id": report_id}
