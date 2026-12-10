"""C7: Fraud Analysis Experience & Assisted Reporting (Module 5 UX)."""
from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import FraudVerdictRecord, IncidentReport, Profile, get_db
from app.c_modules.routers.reports import VERIFIED_RECIPIENTS
from app.c_modules.services.fraud_ai_evaluator import analyze_fraud_hybrid
from app.c_modules.services.ocr_helper import extract_text_from_image_base64
from app.c_modules.stubs.contracts import stub_mask_pii

router = APIRouter(prefix="/api/v1/fraud", tags=["C7-fraud"])


ALLOWED_INPUT_KINDS = ("text", "email", "eml", "msg", "screenshot", "sms", "messaging", "sms_msg", "url")


class FraudAnalyzeRequest(BaseModel):
    content: str = ""
    input_kind: str = "text"
    image_base64: str | None = None
    source_url: str | None = None
    language: str = "fr"
    do_not_keep: bool = True
    use_ai: bool = True


class AssistReportRequest(BaseModel):
    verdict_id: str
    recipient_id: str = "rec-tuncert"
    summary: str
    fraud_type_label: str = ""
    defanged_urls: list[str] = []
    risk_score: int = 0
    risk_level: str = ""
    channel: str = ""
    suspicious_findings: list[str] = []
    language: str = "fr"


@router.post("/analyze")
async def analyze_suspicious_message(
    body: FraudAnalyzeRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    safe_kind = body.input_kind if body.input_kind in ALLOWED_INPUT_KINDS else "text"
    safe_lang = "en" if str(body.language).lower().startswith("en") else "fr"

    extracted_text = ""
    if body.image_base64 and body.image_base64.strip():
        try:
            extracted_text = await asyncio.to_thread(extract_text_from_image_base64, body.image_base64)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    parts = [p.strip() for p in (extracted_text, body.content, body.source_url or "") if p and p.strip()]
    effective_content = "\n".join(parts)
    if not effective_content:
        detail = (
            "Unable to read text from the screenshot or input. Please upload a clearer image or paste the message."
            if safe_lang == "en"
            else "Impossible d'extraire du texte exploitable depuis la capture ou l'entrée. Fournissez une image nette ou collez le contenu."
        )
        raise HTTPException(status_code=400, detail=detail)

    verdict = await asyncio.to_thread(
        analyze_fraud_hybrid,
        effective_content,
        input_kind=safe_kind,
        use_ai=body.use_ai,
        language=safe_lang,
    )
    verdict_id = verdict["id"]

    if not body.do_not_keep:
        db.add(
            FraudVerdictRecord(
                id=verdict_id,
                user_id=user.id,
                input_kind=safe_kind,
                risk_score=verdict["risk_score"],
                risk_level=verdict["risk_level"],
                signals_json=json.dumps(verdict["signals"], ensure_ascii=False),
                explanation_json=json.dumps(verdict["explanation"], ensure_ascii=False),
                recommendations_json=json.dumps(verdict["recommendations"], ensure_ascii=False),
            )
        )

    await log_audit(
        db,
        actor_id=user.id,
        action="c7.fraud_analyzed",
        resource_type="fraud_verdict",
        resource_id=verdict_id,
        metadata={
            "risk_level": verdict["risk_level"],
            "fraud_type": verdict.get("fraud_type"),
            "channel": verdict.get("channel_detected"),
            "has_screenshot_ocr": bool(extracted_text),
            "do_not_keep": body.do_not_keep,
        },
    )
    await db.commit()

    return {
        **verdict,
        "extracted_text": extracted_text,
        "stored": not body.do_not_keep,
    }


@router.post("/assist-report")
async def assist_fraud_report(
    body: AssistReportRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-D10: Assisted reporting to operator, impersonated service, or authorities (creates a C2 draft)."""
    safe_lang = "en" if str(body.language).lower().startswith("en") else "fr"
    rec_target = next((r for r in VERIFIED_RECIPIENTS if r["id"] == body.recipient_id), VERIFIED_RECIPIENTS[2])
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_summary = stub_mask_pii(body.summary.strip())
    ev_hash = hashlib.sha256((safe_summary or body.verdict_id).encode("utf-8")).hexdigest()

    risk_label = body.fraud_type_label or ("Suspicious Incident" if safe_lang == "en" else "Incident suspect")
    score_txt = f"{body.risk_score}/100" if body.risk_score else ("High" if safe_lang == "en" else "Élevé")
    level_map = (
        {"critical": "Critical", "high": "High", "moderate": "Moderate", "low": "Low"}
        if safe_lang == "en"
        else {"critical": "Critique", "high": "Élevé", "moderate": "Modéré", "low": "Faible"}
    )
    level_txt = level_map.get(body.risk_level, body.risk_level or ("Review" if safe_lang == "en" else "À vérifier"))
    channel_txt = (body.channel or "message").upper()

    findings_lines = [f"- {stub_mask_pii(item)}" for item in body.suspicious_findings[:6] if item.strip()]
    findings_block = "\n".join(findings_lines) if findings_lines else f"- {safe_summary}"
    urls_block = (
        "\n".join(f"- {u}" for u in body.defanged_urls[:5])
        if body.defanged_urls
        else ("- No external URLs extracted" if safe_lang == "en" else "- Aucun lien web externe extrait")
    )

    if safe_lang == "en":
        report_title = f"Fraud Report: {risk_label} (Score {score_txt})"
        draft_text = (
            f"Subject: {report_title}\n"
            f"To: {rec_target['name']} ({rec_target['email']})\n"
            f"Surface / Channel: {channel_txt}\n"
            f"Observed Date: {now_iso[:10]}\n\n"
            f"1. Incident Overview\n"
            f"Attack Type: {risk_label} (Severity: {level_txt} — Risk Score: {score_txt})\n\n"
            f"2. Suspicious Elements Observed (Personal Identifiers Masked)\n"
            f"{findings_block}\n\n"
            f"3. Defanged URLs Observed\n"
            f"{urls_block}\n\n"
            f"4. Summary & Request for Action\n"
            f"{safe_summary}\n"
            f"I request the review of this incident report and, where applicable, blocking of the associated fraudulent resources.\n\n"
            f"Evidence Hash (SHA-256): {ev_hash}\n"
        )
        chrono_event = "Pre-filled draft created from Fraud Inspector (human review required)"
    else:
        report_title = f"Signalement fraude : {risk_label} (Score {score_txt})"
        draft_text = (
            f"Objet : {report_title}\n"
            f"À l'attention de : {rec_target['name']} ({rec_target['email']})\n"
            f"Support concerné : {channel_txt}\n"
            f"Date du constat : {now_iso[:10]}\n\n"
            f"1. Nature de l'incident détecté\n"
            f"Type d'attaque : {risk_label} (Niveau : {level_txt} — Score de risque : {score_txt})\n\n"
            f"2. Éléments suspects localisés (identifiants personnels masqués)\n"
            f"{findings_block}\n\n"
            f"3. Liens neutralisés observés\n"
            f"{urls_block}\n\n"
            f"4. Synthèse & demande d'intervention\n"
            f"{safe_summary}\n"
            f"Je sollicite la prise en charge de ce signalement et, le cas échéant, le blocage des ressources frauduleuses associées.\n\n"
            f"Empreinte de preuve (SHA-256) : {ev_hash}\n"
        )
        chrono_event = "Brouillon pré-rempli généré (validation humaine requise)"

    report = IncidentReport(
        id=str(uuid.uuid4()),
        user_id=user.id,
        category="fraud",
        language=safe_lang,
        recipient_id=rec_target["id"],
        recipient_name=rec_target["name"],
        recipient_email=rec_target["email"],
        recipient_verified_on=rec_target["verified_on"],
        human_validated=False,
        status="draft",
        title=report_title,
        draft_text=draft_text,
        evidence_dossier_json=json.dumps({
            "capture_reference": body.verdict_id,
            "capture_sha256": ev_hash,
            "captured_at": now_iso,
            "defanged_urls": body.defanged_urls[:5],
        }),
        escalation_chronology_json=json.dumps([
            {"date": now_iso, "actor": "Inspecteur Fraude -> Signalements", "event": chrono_event}
        ]),
    )
    db.add(report)
    await log_audit(db, actor_id=user.id, action="c7.assisted_report_created", resource_type="incident_report", resource_id=report.id)
    await db.commit()
    return {"report_id": report.id, "recipient": rec_target, "status": "draft"}


@router.get("/history")
async def fraud_history(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(FraudVerdictRecord)
        .where(FraudVerdictRecord.user_id == user.id)
        .order_by(FraudVerdictRecord.created_at.desc())
        .limit(20)
    )
    return [
        {
            "id": r.id,
            "input_kind": r.input_kind,
            "risk_score": r.risk_score,
            "risk_level": r.risk_level,
            "explanation": json.loads(r.explanation_json or "[]"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in res.scalars().all()
    ]
