"""Automated tests for Member C Work Packages (C0-C8)."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import init_db
from app.main import app


@pytest.mark.req("FR-S80")
@pytest.mark.asyncio
async def test_c1_letters_and_c2_reports_workflow():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        auth = await client.post("/api/v1/auth/demo-login")
        assert auth.status_code == 200
        headers = {"Authorization": f"Bearer {auth.json()['access_token']}"}

        # C1: Generate FR erasure letter from fixture finding
        gen = await client.post(
            "/api/v1/letters/generate",
            json={
                "finding_id": "find-001",
                "request_type": "erasure_art17",
                "language": "fr",
                "controller_name": "Annuaire Public Tunisie",
                "controller_email": "dpo@annuaire-public.example.tn",
                "controller_validated": True,
            },
            headers=headers,
        )
        assert gen.status_code == 200
        lid = gen.json()["id"]
        assert gen.json()["whitelisted_recipient"] is True

        # FR-S84: Must block sending without explicit confirmation
        blocked = await client.post(f"/api/v1/letters/{lid}/send", json={"channel": "copy", "confirm_send": False}, headers=headers)
        assert blocked.status_code == 400

        # Confirm send -> sets 30-day deadline
        sent = await client.post(f"/api/v1/letters/{lid}/send", json={"channel": "copy", "confirm_send": True}, headers=headers)
        assert sent.status_code == 200
        assert sent.json()["deadline_at"] is not None

        # FR-S85: Simulate clock +31 days -> overdue True
        sim_clk = await client.post(f"/api/v1/letters/{lid}/simulate-clock", json={"days_elapsed": 31}, headers=headers)
        assert sim_clk.status_code == 200
        assert sim_clk.json()["overdue"] is True

        # C2: Verified recipients & mandatory human validation
        recs = await client.get("/api/v1/reports/recipients")
        assert recs.status_code == 200
        assert all("verified_on" in r for r in recs.json())

        rep = await client.post(
            "/api/v1/reports/draft",
            json={
                "category": "impersonation",
                "recipient_id": "rec-meta",
                "title": "Usurpation profil test",
                "incident_summary": "Faux profil utilisant mon nom",
                "finding_id": "find-001",
            },
            headers=headers,
        )
        assert rep.status_code == 200
        rid = rep.json()["id"]
        assert rep.json()["human_validated"] is False

        # Escalate before validation must fail
        esc_fail = await client.post(
            f"/api/v1/reports/{rid}/escalate",
            json={"authority_recipient_id": "rec-inpdp", "escalation_note": "test"},
            headers=headers,
        )
        assert esc_fail.status_code == 400

        # Validate then escalate
        val = await client.post(f"/api/v1/reports/{rid}/validate", json={"human_validated": True}, headers=headers)
        assert val.status_code == 200
        esc_ok = await client.post(
            f"/api/v1/reports/{rid}/escalate",
            json={"authority_recipient_id": "rec-inpdp", "escalation_note": "Aucune réponse"},
            headers=headers,
        )
        assert esc_ok.status_code == 200
        assert esc_ok.json()["status"] == "escalated"


@pytest.mark.req("FR-F10")
@pytest.mark.asyncio
async def test_c3_forms_and_c5_tutor_catalogue():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        auth = await client.post("/api/v1/auth/demo-login")
        headers = {"Authorization": f"Bearer {auth.json()['access_token']}"}

        canary = "CANARY_NO_TRANSMIT_98765"
        form = await client.post(
            "/api/v1/forms/analyze",
            json={
                "purpose": "newsletter",
                "html": f'<form><label for="e">Email</label><input id="e" name="email" type="email" value="{canary}"><input id="c" name="cin" type="text"><input type="checkbox" checked>Newsletter partenaires</form>',
            },
            headers=headers,
        )
        assert form.status_code == 200
        fdata = form.json()
        assert fdata["typed_values_stored"] is False
        assert canary not in str(fdata)
        assert fdata["unnecessary_count"] >= 1
        assert len(fdata["dark_patterns"]) >= 1

        # C5: 21 curated micro-lessons + metadata health + RAG citation & refusal
        cat = await client.get("/api/v1/tutor/catalogue", headers=headers)
        assert cat.status_code == 200
        assert cat.json()["total_lessons"] >= 20

        health = await client.get("/api/v1/tutor/links-health")
        assert health.status_code == 200
        assert health.json()["all_valid_metadata"] is True

        rag_ok = await client.post("/api/v1/tutor/ask", json={"question": "Comment fonctionne le k-anonymat et la MFA ?"})
        assert rag_ok.json()["grounded"] is True
        assert len(rag_ok.json()["citations"]) >= 1

        rag_no = await client.post("/api/v1/tutor/ask", json={"question": "Quelle est la météo demain à Madrid ?"})
        assert rag_no.json()["out_of_scope"] is True


@pytest.mark.req("FR-P15")
@pytest.mark.asyncio
async def test_c6_simulation_c7_fraud_and_c8_compliance_gate():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        auth = await client.post("/api/v1/auth/demo-login")
        headers = {"Authorization": f"Bearer {auth.json()['access_token']}"}

        # Clean previous simulation state & ensure gate G9 is checked
        await client.delete("/api/v1/simulation/stop-and-purge", headers=headers)
        await client.post("/api/v1/compliance/gates/G9/sign", json={"signer_name": "Supervisor", "status": "signed"}, headers=headers)
        await client.post("/api/v1/simulation/settings", json={"consent_granted": True, "paused": False, "allowed_attributes": ["full_name", "city"]}, headers=headers)

        # First simulation succeeds
        sim1 = await client.post("/api/v1/simulation/launch", json={"scenario_type": "urgent_delivery", "difficulty": 2, "channel": "in_app"}, headers=headers)
        assert sim1.status_code == 200
        sid = sim1.json()["id"]
        assert "[PRIVACYGUARD-SIMULATION]" in sim1.json()["body_text"]

        # Second simulation in same week blocked by default (FR-P11)
        sim2 = await client.post("/api/v1/simulation/launch", json={"scenario_type": "bank_mfa_reset", "difficulty": 2, "channel": "in_app"}, headers=headers)
        assert sim2.status_code == 429

        # Zero-collection training landing page
        land = await client.post(f"/api/v1/simulation/{sid}/training-landing", json={"discarded_preview_only": True}, headers=headers)
        assert land.status_code == 200
        assert land.json()["inputs_stored"] == 0

        # C7: Fraud triage + assisted reporting + Tutor link
        fraud = await client.post(
            "/api/v1/fraud/analyze",
            json={"content": "URGENT Poste Tunisienne http://p0ste-tn.xyz/pay code OTP", "input_kind": "text", "do_not_keep": True},
            headers=headers,
        )
        assert fraud.status_code == 200
        assert fraud.json()["stored"] is False
        assert fraud.json()["browser_links_opened"] is False
        assert fraud.json()["tutor_lesson_id"] == "lesson-phishing-01"
