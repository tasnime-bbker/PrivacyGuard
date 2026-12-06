"""C7: Fraud Analysis Experience & Assisted Reporting (Module 5 UX)."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import FraudVerdictRecord, IncidentReport, Profile, get_db
from app.c_modules.routers.reports import VERIFIED_RECIPIENTS
from app.c_modules.services.fraud_ai_evaluator import analyze_fraud_hybrid
from app.c_modules.stubs.contracts import stub_mask_pii

router = APIRouter(prefix="/api/v1/fraud", tags=["C7-fraud"])


ALLOWED_INPUT_KINDS = ("text", "eml", "msg", "screenshot", "sms", "messaging", "url")


class FraudAnalyzeRequest(BaseModel):
    content: str
    input_kind: str = "text"  # "text" | "eml" | "msg" | "screenshot" | "sms" | "messaging" | "url"
    do_not_keep: bool = True
    use_ai: bool = True


class AssistReportRequest(BaseModel):
    verdict_id: str
    recipient_id: str = "rec-tuncert"
    summary: str
    fraud_type_label: str = ""
    defanged_urls: list[str] = []


@router.post("/analyze")
async def analyze_suspicious_message(
    body: FraudAnalyzeRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    safe_kind = body.input_kind if body.input_kind in ALLOWED_INPUT_KINDS else "text"
    verdict = analyze_fraud_hybrid(body.content, input_kind=safe_kind, use_ai=body.use_ai)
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
            "do_not_keep": body.do_not_keep,
        },
    )
    await db.commit()

    return {
        **verdict,
        "stored": not body.do_not_keep,
    }


@router.post("/assist-report")
async def assist_fraud_report(
    body: AssistReportRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-D10: Assisted reporting to operator, impersonated service, or authorities (creates a C2 draft)."""
    rec_target = next((r for r in VERIFIED_RECIPIENTS if r["id"] == body.recipient_id), VERIFIED_RECIPIENTS[2])
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_summary = stub_mask_pii(body.summary)
    ev_hash = hashlib.sha256(safe_summary.encode("utf-8")).hexdigest()
    type_line = f"Catégorie détectée : {body.fraud_type_label}\n" if body.fraud_type_label else ""
    urls_line = (
        f"Liens neutralisés observés : {', '.join(body.defanged_urls[:5])}\n"
        if body.defanged_urls
        else ""
    )

    report = IncidentReport(
        id=str(uuid.uuid4()),
        user_id=user.id,
        category="fraud",
        language="fr",
        recipient_id=rec_target["id"],
        recipient_name=rec_target["name"],
        recipient_email=rec_target["email"],
        recipient_verified_on=rec_target["verified_on"],
        human_validated=False,
        status="draft",
        title=f"Signalement fraude ({body.fraud_type_label or body.verdict_id[:8]})",
        draft_text=(
            f"Signalement transmis via PrivacyGuard AI à {rec_target['name']} (vérifié le {rec_target['verified_on']}).\n"
            f"{type_line}"
            f"Résumé : {safe_summary}\n"
            f"{urls_line}"
            f"Empreinte SHA-256 : {ev_hash}\n"
        ),
        evidence_dossier_json=json.dumps({
            "capture_reference": body.verdict_id,
            "capture_sha256": ev_hash,
            "captured_at": now_iso,
            "defanged_urls": body.defanged_urls[:5],
        }),
        escalation_chronology_json=json.dumps([
            {"date": now_iso, "actor": "Inspecteur Fraude -> Signalements", "event": "Brouillon pré-rempli généré (validation humaine requise)"}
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
