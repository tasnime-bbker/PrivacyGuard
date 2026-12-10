"""C6: Phishing Simulation Delivery, Consent, Caps & Zero-Collection Landing (Module 2)."""
from __future__ import annotations

import json
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.audit import log_audit
from app.c_modules.core.auth import get_current_user
from app.c_modules.core.config import settings
from app.c_modules.core.database import ComplianceGate, Profile, SimulationRecord, SimulationSettings, get_db
from app.c_modules.stubs.contracts import SIMULATION_SCENARIO_STUBS, stub_generate_simulation

router = APIRouter(prefix="/api/v1/simulation", tags=["C6-simulation"])


class SimSettingsUpdate(BaseModel):
    consent_granted: bool
    paused: bool = False
    allowed_attributes: list[str] = Field(default_factory=lambda: ["full_name", "city"])
    preferred_channel: str = Field(default="in_app", pattern="^(in_app|smtp|sms_sandbox)$")
    window_start_hour: int = Field(default=8, ge=0, le=23)
    window_end_hour: int = Field(default=20, ge=1, le=23)


class SimulationLaunchRequest(BaseModel):
    scenario_type: str = "urgent_delivery"
    difficulty: int = Field(default=2, ge=1, le=5)
    channel: str = Field(default="in_app", pattern="^(in_app|smtp|sms_sandbox)$")
    allowed_attribute_types: list[str] = Field(default_factory=lambda: ["full_name", "city"])
    bypass_weekly_cap_for_test: bool = False
    language: str = "fr"


class SimulationEventRequest(BaseModel):
    event: str = Field(pattern="^(opened|clicked|reported|trusted|debriefed)$")
    reaction_delay_seconds: int | None = None


class ZeroCollectLandingRequest(BaseModel):
    # Intentionally accepts arbitrary payload only to discard it immediately (FR-P08 / C6 acceptance)
    discarded_preview_only: bool = True


async def _get_or_init_settings(db: AsyncSession, user_id: str) -> SimulationSettings:
    res = await db.execute(select(SimulationSettings).where(SimulationSettings.user_id == user_id))
    st = res.scalar_one_or_none()
    if not st:
        st = SimulationSettings(user_id=user_id, consent_granted=False)
        db.add(st)
        await db.commit()
        await db.refresh(st)
    return st


@router.get("/settings")
async def get_simulation_settings(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    st = await _get_or_init_settings(db, user.id)
    gate_res = await db.execute(select(ComplianceGate).where(ComplianceGate.id == "G9"))
    gate = gate_res.scalar_one_or_none()
    return {
        "consent_granted": st.consent_granted,
        "paused": st.paused,
        "allowed_attributes": json.loads(st.allowed_attributes_json or "[]"),
        "preferred_channel": st.preferred_channel,
        "window_start_hour": st.window_start_hour,
        "window_end_hour": st.window_end_hour,
        "weekly_cap": st.weekly_cap,
        "age_verified": user.age_verified,
        "ethics_protocol_signed": bool(gate and gate.status == "signed"),
    }


@router.post("/settings")
async def update_simulation_settings(
    body: SimSettingsUpdate,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    st = await _get_or_init_settings(db, user.id)
    st.consent_granted = body.consent_granted
    st.paused = body.paused
    st.allowed_attributes_json = json.dumps(body.allowed_attributes)
    st.preferred_channel = body.preferred_channel
    st.window_start_hour = body.window_start_hour
    st.window_end_hour = body.window_end_hour
    await log_audit(db, actor_id=user.id, action="c6.settings_updated", resource_type="simulation_settings", metadata={"consent": body.consent_granted, "paused": body.paused})
    await db.commit()
    return {"updated": True, "consent_granted": st.consent_granted, "paused": st.paused}


@router.get("/scenarios")
async def list_scenarios():
    return [
        {
            "scenario_type": k,
            "fictional_brand": v["brand"],
            "is_phishing": bool(v.get("is_phishing", True)),
            "subject": v["fr"]["subject"],
        }
        for k, v in SIMULATION_SCENARIO_STUBS.items()
    ]


def _scenario_meta(scenario_type: str, lang: str = "fr") -> dict[str, object]:
    tpl = SIMULATION_SCENARIO_STUBS.get(scenario_type) or SIMULATION_SCENARIO_STUBS["urgent_delivery"]
    is_en = str(lang or "fr").lower().startswith("en")
    brand = tpl.get("brand_en", tpl["brand"]) if is_en else tpl["brand"]
    preview_url = tpl.get("preview_url_en", tpl.get("preview_url", "")) if is_en else tpl.get("preview_url", "")
    return {
        "is_phishing": bool(tpl.get("is_phishing", True)),
        "sender": tpl.get("sender", brand),
        "reply_to": tpl.get("reply_to", tpl.get("sender", brand)),
        "auth_header": tpl.get("auth_header", "SPF: pass | DMARC: pass"),
        "preview_url": preview_url,
        "localized_brand": brand,
    }


def _legacy_brand_label(stored_brand: str, scenario_type: str, lang: str) -> str:
    is_en = str(lang or "fr").lower().startswith("en")
    if scenario_type in SIMULATION_SCENARIO_STUBS:
        tpl = SIMULATION_SCENARIO_STUBS[scenario_type]
        return tpl.get("brand_en", tpl["brand"]) if is_en else tpl["brand"]
    if not is_en:
        return stored_brand
    legacy_en = {
        "ColisExpress Maghreb": "Parcel Express",
        "Banque Azur Méditerranée": "Azure Mediterranean Bank",
        "Direction Interne": "Executive Leadership",
        "Support Sécurité Réseaux": "Social Security Support",
        "Messagerie Cloud Pro": "Cloud Mail Pro",
    }
    return legacy_en.get(stored_brand, stored_brand)


def _is_verdict_correct(is_phishing: bool, status: str) -> bool | None:
    if status in ("delivered", "opened"):
        return None
    if is_phishing:
        return status == "reported"
    return status == "trusted"


@router.get("/inbox")
async def list_simulations(
    lang: str = "fr",
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(SimulationRecord).where(SimulationRecord.user_id == user.id).order_by(SimulationRecord.created_at.desc())
    )
    rows = res.scalars().all()
    decided_rows = [r for r in rows if r.status in ("reported", "trusted", "clicked", "debriefed")]
    correct_count = sum(
        1 for r in decided_rows
        if _is_verdict_correct(bool(_scenario_meta(r.scenario_type, lang)["is_phishing"]), r.status) is True
    )
    reported = sum(1 for r in rows if r.status == "reported")
    clicked = sum(1 for r in rows if r.status == "clicked")
    delays = [r.reaction_delay_seconds for r in rows if r.reaction_delay_seconds is not None]
    return {
        "messages": [
            {
                "id": s.id,
                "scenario_type": s.scenario_type,
                "difficulty": s.difficulty,
                "channel": s.channel,
                "subject": s.subject,
                "body_text": s.body_text,
                "fictional_brand": _legacy_brand_label(s.fictional_brand, s.scenario_type, lang),
                **_scenario_meta(s.scenario_type, lang),
                "verdict_correct": _is_verdict_correct(bool(_scenario_meta(s.scenario_type, lang)["is_phishing"]), s.status),
                "clues": json.loads(s.clues_json or "[]"),
                "status": s.status,
                "reaction_delay_seconds": s.reaction_delay_seconds,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in rows
        ],
        "stats": {
            "total": len(rows),
            "reported": reported,
            "clicked": clicked,
            "detection_rate": round((correct_count / len(decided_rows)) * 100, 1) if decided_rows else 0.0,
            "avg_reaction_seconds": round(sum(delays) / len(delays), 1) if delays else None,
        },
    }


@router.post("/launch")
async def launch_simulation(
    body: SimulationLaunchRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    st = await _get_or_init_settings(db, user.id)
    if st.paused:
        # Automatically resume when user explicitly picks an in-app training case
        st.paused = False
        await db.commit()

    # FR-P11 Weekly cap (second simulation in same week blocked by default)
    if not body.bypass_weekly_cap_for_test:
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        recent = await db.execute(
            select(SimulationRecord).where(
                SimulationRecord.user_id == user.id,
                SimulationRecord.created_at >= week_ago,
            )
        )
        if recent.scalars().first():
            raise HTTPException(status_code=429, detail="FR-P11: Second simulation in the same week is blocked by default")

    synthetic_pool = {
        "full_name": user.display_name or "Amine Ben Ali",
        "email": user.email,
        "phone": "+216 22 345 678",
        "city": "Tunis",
        "employer": "NovaTech Tunisie",
        "school": "INSAT",
    }
    allowed = {k: v for k, v in synthetic_pool.items() if k in body.allowed_attribute_types}
    sim_data = stub_generate_simulation(body.scenario_type, body.difficulty, allowed, language=body.language)

    if body.channel == "smtp":
        try:
            msg = EmailMessage()
            msg["Subject"] = sim_data["subject"]
            msg["From"] = settings.smtp_from
            msg["To"] = user.email
            msg.set_content(sim_data["body_text"])
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=2) as srv:
                srv.send_message(msg)
        except Exception:
            pass

    rec = SimulationRecord(
        id=sim_data["id"],
        user_id=user.id,
        scenario_type=sim_data["scenario_type"],
        difficulty=sim_data["difficulty"],
        channel=body.channel,
        allowed_attributes_json=json.dumps(body.allowed_attribute_types),
        subject=sim_data["subject"],
        body_text=sim_data["body_text"],
        fictional_brand=sim_data["fictional_brand"],
        clues_json=json.dumps(sim_data["clues"], ensure_ascii=False),
        status="delivered",
    )
    db.add(rec)
    await log_audit(db, actor_id=user.id, action="c6.simulation_delivered", resource_type="simulation", resource_id=rec.id, metadata={"channel": body.channel})
    await db.commit()
    return sim_data


@router.post("/{simulation_id}/event")
async def record_simulation_event(
    simulation_id: str,
    body: SimulationEventRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(SimulationRecord).where(SimulationRecord.id == simulation_id, SimulationRecord.user_id == user.id))
    sim = res.scalar_one_or_none()
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    sim.status = body.event
    if body.reaction_delay_seconds is not None:
        sim.reaction_delay_seconds = body.reaction_delay_seconds
    await log_audit(db, actor_id=user.id, action=f"c6.simulation_{body.event}", resource_type="simulation", resource_id=sim.id)
    await db.commit()
    return {
        "id": sim.id,
        "status": sim.status,
        "clues": json.loads(sim.clues_json or "[]"),
        "fictional_brand": sim.fictional_brand,
        "zero_data_collected": True,
    }


@router.post("/{simulation_id}/training-landing")
async def zero_collection_training_landing(
    simulation_id: str,
    _body: ZeroCollectLandingRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """C6 Acceptance: Any typed input on the training landing page is discarded and NEVER stored (0 collected)."""
    res = await db.execute(select(SimulationRecord).where(SimulationRecord.id == simulation_id, SimulationRecord.user_id == user.id))
    sim = res.scalar_one_or_none()
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    sim.status = "debriefed"
    await db.commit()
    return {
        "id": sim.id,
        "inputs_stored": 0,
        "discarded": True,
        "clues": json.loads(sim.clues_json or "[]"),
    }


@router.delete("/stop-and-purge")
async def stop_and_purge_simulations(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """FR-P14: Instant stop + deletion of campaign data."""
    await db.execute(delete(SimulationRecord).where(SimulationRecord.user_id == user.id))
    st = await _get_or_init_settings(db, user.id)
    st.consent_granted = False
    st.paused = True
    await log_audit(db, actor_id=user.id, action="c6.stop_and_purge", resource_type="simulation")
    await db.commit()
    return {"stopped": True, "purged": True}
