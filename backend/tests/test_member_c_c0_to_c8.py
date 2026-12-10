"""Automated tests for Member C Work Packages (C0-C8) inside merged backend/."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.c_modules.core.database import init_db
from app.main import app


async def _auth_headers(client: AsyncClient) -> dict[str, str]:
    email = "tasnime.test@example.com"
    res = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "PrivacyGuardTest2026!", "display_name": "Tasnime Test", "birth_year": 2000},
    )
    if res.status_code == 409:
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "PrivacyGuardTest2026!"},
        )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.mark.asyncio
async def test_c1_letters_and_c2_reports_workflow():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        demo = await client.post("/api/v1/auth/demo-login")
        assert demo.status_code in (404, 405)

        headers = await _auth_headers(client)

        upd = await client.put(
            "/api/v1/auth/me",
            json={"display_name": "Tasnime B.", "city": "Tunis", "phone": "+216 20 000 000"},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["display_name"] == "Tasnime B."
        assert upd.json()["city"] == "Tunis"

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

        blocked = await client.post(f"/api/v1/letters/{lid}/send", json={"channel": "copy", "confirm_send": False}, headers=headers)
        assert blocked.status_code == 400

        sent = await client.post(f"/api/v1/letters/{lid}/send", json={"channel": "copy", "confirm_send": True}, headers=headers)
        assert sent.status_code == 200
        assert sent.json()["deadline_at"] is not None

        sim_clk = await client.post(f"/api/v1/letters/{lid}/simulate-clock", json={"days_elapsed": 31}, headers=headers)
        assert sim_clk.status_code == 200
        assert sim_clk.json()["overdue"] is True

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

        esc_fail = await client.post(
            f"/api/v1/reports/{rid}/escalate",
            json={"authority_recipient_id": "rec-inpdp", "escalation_note": "test"},
            headers=headers,
        )
        assert esc_fail.status_code == 400

        val = await client.post(f"/api/v1/reports/{rid}/validate", json={"human_validated": True}, headers=headers)
        assert val.status_code == 200
        esc_ok = await client.post(
            f"/api/v1/reports/{rid}/escalate",
            json={"authority_recipient_id": "rec-inpdp", "escalation_note": "Aucune réponse"},
            headers=headers,
        )
        assert esc_ok.status_code == 200
        assert esc_ok.json()["status"] == "escalated"


@pytest.mark.asyncio
async def test_c3_forms_and_c5_tutor_catalogue():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = await _auth_headers(client)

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

        cat = await client.get("/api/v1/tutor/catalogue", headers=headers)
        assert cat.status_code == 200
        assert cat.json()["total_lessons"] >= 20

        rag_ok = await client.post("/api/v1/tutor/ask", json={"question": "Comment fonctionne le k-anonymat et la MFA ?"})
        assert rag_ok.json()["grounded"] is True

        rag_kw = await client.post("/api/v1/tutor/ask", json={"question": "report", "language": "en"})
        assert rag_kw.json()["grounded"] is True
        assert rag_kw.json()["out_of_scope"] is False
        assert rag_kw.json()["confidence"] >= 0.45
        assert any("report" in c["lesson_id"] for c in rag_kw.json()["citations"])

        rag_when = await client.post("/api/v1/tutor/ask", json={"question": "when should i make a report?", "language": "en"})
        assert rag_when.json()["grounded"] is True
        assert rag_when.json()["out_of_scope"] is False
        assert "30" in rag_when.json()["answer"]

        rag_role = await client.post("/api/v1/tutor/ask", json={"question": "what is the role of making a report in self search steps?", "language": "fr"})
        assert rag_role.json()["grounded"] is True
        assert rag_role.json()["confidence"] >= 0.45
        assert "report" in rag_role.json()["answer"].lower() or "self-search" in rag_role.json()["answer"].lower()

        rag_no = await client.post("/api/v1/tutor/ask", json={"question": "Quelle est la météo demain à Madrid ?"})
        assert rag_no.json()["out_of_scope"] is True

        rag_no_en = await client.post("/api/v1/tutor/ask", json={"question": "What is the weather tomorrow in Madrid?", "language": "en"})
        assert rag_no_en.json()["out_of_scope"] is True
        assert "out of scope" in rag_no_en.json()["answer"].lower()


@pytest.mark.asyncio
async def test_c6_simulation_c7_fraud_and_c8_compliance_gate():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = await _auth_headers(client)

        await client.delete("/api/v1/simulation/stop-and-purge", headers=headers)
        await client.post("/api/v1/compliance/gates/G9/sign", json={"signer_name": "Supervisor", "status": "signed"}, headers=headers)
        await client.post("/api/v1/simulation/settings", json={"consent_granted": True, "paused": False, "allowed_attributes": ["full_name", "city"]}, headers=headers)

        sim1 = await client.post("/api/v1/simulation/launch", json={"scenario_type": "urgent_delivery", "difficulty": 2, "channel": "in_app", "language": "en"}, headers=headers)
        assert sim1.status_code == 200
        sid = sim1.json()["id"]
        assert "[PRIVACYGUARD-SIMULATION]" in sim1.json()["body_text"]
        assert sim1.json()["is_phishing"] is True
        assert sim1.json()["auth_header"]

        sim_legit = await client.post("/api/v1/simulation/launch", json={"scenario_type": "legit_parcel_pickup", "difficulty": 3, "channel": "in_app", "bypass_weekly_cap_for_test": True, "language": "en"}, headers=headers)
        assert sim_legit.status_code == 200
        assert sim_legit.json()["is_phishing"] is False
        legit_id = sim_legit.json()["id"]
        await client.post(f"/api/v1/simulation/{legit_id}/event", json={"event": "trusted", "reaction_delay_seconds": 5}, headers=headers)

        sim2 = await client.post("/api/v1/simulation/launch", json={"scenario_type": "bank_mfa_reset", "difficulty": 2, "channel": "in_app"}, headers=headers)
        assert sim2.status_code == 429

        inbox_res = await client.get("/api/v1/simulation/inbox", headers=headers)
        assert inbox_res.status_code == 200
        legit_row = next(m for m in inbox_res.json()["messages"] if m["id"] == legit_id)
        assert legit_row["verdict_correct"] is True
        assert inbox_res.json()["stats"]["detection_rate"] == 100.0

        land = await client.post(f"/api/v1/simulation/{sid}/training-landing", json={"discarded_preview_only": True}, headers=headers)
        assert land.status_code == 200
        assert land.json()["inputs_stored"] == 0

        fraud = await client.post(
            "/api/v1/fraud/analyze",
            json={"content": "URGENT Poste Tunisienne http://p0ste-tn.xyz/pay code OTP", "input_kind": "sms", "do_not_keep": True, "use_ai": False},
            headers=headers,
        )
        assert fraud.status_code == 200
        fdata = fraud.json()
        assert fdata["stored"] is False
        assert fdata["browser_links_opened"] is False
        assert fdata["risk_level"] in ("high", "critical")
        assert any("hxxp://p0ste-tn[.]xyz/pay" in u["defanged"] for u in fdata["extracted_urls"])
        assert "shared_otp_or_card" in fdata["emergency_playbooks"]

        eml_scam = await client.post(
            "/api/v1/fraud/analyze",
            json={
                "input_kind": "eml",
                "do_not_keep": True,
                "use_ai": False,
                "content": (
                    'From: "BIAT Sécurité" <alerte@evil-support.top>\n'
                    "Reply-To: hacker@other-domain.xyz\n"
                    "Authentication-Results: mx; spf=fail; dmarc=fail\n"
                    "Subject: Compte bloque\n"
                    "Content-Type: text/html; charset=utf-8\n\n"
                    '<a href="http://b1at-login.xyz/otp">https://www.biat.com.tn</a>'
                ),
            },
            headers=headers,
        )
        assert eml_scam.status_code == 200
        edata = eml_scam.json()
        assert edata["email_forensics"]["display_name_spoofing"] is True
        assert edata["email_forensics"]["spf"] == "fail"
        assert len(edata["email_forensics"]["mismatched_anchors"]) >= 1
        assert edata["risk_level"] == "critical"
        assert len(edata["suspicious_parts"]) >= 2
        assert any(a["key"] == "usurpation" for a in edata["attack_types"])

        harass = await client.post(
            "/api/v1/fraud/analyze",
            json={
                "content": "Menace : si vous ne payez pas en bitcoin, je vais diffuser vos photos à vos contacts.",
                "input_kind": "text",
                "do_not_keep": True,
                "use_ai": False,
            },
            headers=headers,
        )
        assert harass.status_code == 200
        hdata = harass.json()
        assert any(a["key"] == "harcelement" for a in hdata["attack_types"])
        assert any(p["zone"] == "body" for p in hdata["suspicious_parts"])

        clean = await client.post(
            "/api/v1/fraud/analyze",
            json={
                "content": "Information La Poste Tunisienne : votre colis est disponible au guichet. Suivi sur https://www.poste.tn",
                "input_kind": "text",
                "do_not_keep": True,
                "use_ai": False,
            },
            headers=headers,
        )
        assert clean.status_code == 200
        assert clean.json()["risk_level"] == "low"
