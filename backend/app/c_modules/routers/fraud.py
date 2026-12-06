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
from app.c_modules.stubs.contracts import stub_analyze_fraud

router = APIRouter(prefix="/api/v1/fraud", tags=["C7-fraud"])


class FraudAnalyzeRequest(BaseModel):
    content: str
    input_kind: str = "text"  # "text" | "eml" | "msg" | "screenshot"
    do_not_keep: bool = True


class AssistReportRequest(BaseModel):
    verdict_id: str
    recipient_id: str = "rec-tuncert"
    summary: str


@router.post("/analyze")
async def analyze_suspicious_message(
    body: FraudAnalyzeRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    verdict = stub_analyze_fraud(body.content, input_kind=body.input_kind)
    verdict_id = verdict["id"]

    if not body.do_not_keep:
        db.add(
            FraudVerdictRecord(
                id=verdict_id,
                user_id=user.id,
                input_kind=body.input_kind if body.input_kind in ("text", "eml", "msg", "screenshot") else "text",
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
        metadata={"risk_level": verdict["risk_level"], "do_not_keep": body.do_not_keep},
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
    ev_hash = hashlib.sha256(body.summary.encode("utf-8")).hexdigest()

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
        title=f"Signalement fraude assisté ({body.verdict_id[:8]})",
        draft_text=(
            f"Signalement transmis via PrivacyGuard AI à {rec_target['name']} (vérifié le {rec_target['verified_on']}).\n"
            f"Résumé : {body.summary}\nEmpreinte SHA-256 : {ev_hash}\n"
        ),
        evidence_dossier_json=json.dumps({
            "capture_reference": body.verdict_id,
            "capture_sha256": ev_hash,
            "captured_at": now_iso,
        }),
        escalation_chronology_json=json.dumps([
            {"date": now_iso, "actor": "Module 5 -> C2", "event": "Signalement pré-rempli généré (validation humaine requise)"}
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
