"""Frozen Contract Stubs for Member A & Member B Dependencies (Section 5.1).

Provides clearly-labelled stubs so Member C (C0-C8) works standalone:
- I-03/I-04: Guardian & Consent stub (age gate + verified channel + simulation consent)
- I-08/I-09: Masking & LLM Gateway stub (safe bounded-field drafting, zero unmasked PII)
- I-10/I-16: Fixture Confirmed Findings with capture SHA-256 hashes & controller hints
- I-12: Simulation Scenario generator stub (fictional brands + [PRIVACYGUARD-SIMULATION])
- I-13/I-14: safe_inspect & FraudVerdict analyzer stub
"""
from __future__ import annotations

import email
import hashlib
import re
import uuid
from email.policy import default as email_policy
from typing import Any
from urllib.parse import urlparse

SIMULATION_MARKER = "[PRIVACYGUARD-SIMULATION]"

# I-16: Confirmed Findings fixtures from Member B (with A5 capture hashes)
FIXTURE_FINDINGS: list[dict[str, Any]] = [
    {
        "id": "find-001",
        "domain": "annuaire-public.example.tn",
        "source_url": "https://annuaire-public.example.tn/profil/amine-ben-ali",
        "capture_hash": hashlib.sha256(b"fixture-capture-annuaire-public-4091").hexdigest(),
        "captured_at": "2026-11-28T14:20:00Z",
        "category": "contact",
        "severity": "high",
        "masked_excerpt": "<PERSON_1>, Tunis — <EMAIL_1> / <PHONE_1> (données professionnelles publiées sans consentement)",
        "controller_hint": "Annuaire Public Tunisie",
        "controller_email": "dpo@annuaire-public.example.tn",
        "exposed_attributes": ["full_name", "email", "phone", "city", "employer"],
    },
    {
        "id": "find-002",
        "domain": "forum-etudiants.example.tn",
        "source_url": "https://forum-etudiants.example.tn/u/amine_tn",
        "capture_hash": hashlib.sha256(b"fixture-capture-forum-etudiants-2021").hexdigest(),
        "captured_at": "2026-11-28T15:05:00Z",
        "category": "old_account",
        "severity": "medium",
        "masked_excerpt": "Ancien profil public <HANDLE_1> actif à Tunis (école mentionnée).",
        "controller_hint": "Administration Forum Étudiants",
        "controller_email": "privacy@forum-etudiants.example.tn",
        "exposed_attributes": ["handle", "city", "school"],
    },
    {
        "id": "find-003",
        "domain": "breach-catalogue.example.org",
        "source_url": "https://breach-catalogue.example.org/2023/dump-19",
        "capture_hash": hashlib.sha256(b"fixture-capture-breach-catalogue-19").hexdigest(),
        "captured_at": "2026-11-29T09:12:00Z",
        "category": "leaked_password",
        "severity": "critical",
        "masked_excerpt": "Fuite de base de données (2023) exposant <EMAIL_1> et mot de passe haché.",
        "controller_hint": "Archive Breach Support",
        "controller_email": "abuse@breach-catalogue.example.org",
        "exposed_attributes": ["email", "breach_exposure"],
    },
]

# I-12: Simulation scenarios with strictly fictional brands
SIMULATION_SCENARIO_STUBS: dict[str, dict[str, Any]] = {
    "urgent_delivery": {
        "brand": "ColisExpress Maghreb",
        "subject": "Colis #CEM-48291 en attente de dédouanement",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Votre colis destiné à {city} nécessite un règlement de 4,50 TND sous 24h : "
            "https://colis-azur-verif.example.invalid/pay\n\nColisExpress Maghreb"
        ),
        "clues": [
            "Urgence artificielle (« sous 24h »)",
            "Demande de frais de dédouanement par lien direct",
            "Domaine externe non officiel (.example.invalid)",
        ],
    },
    "bank_mfa_reset": {
        "brand": "Banque Azur Méditerranée",
        "subject": "Alerte sécurité : réinitialisation de votre accès",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Une connexion suspecte a été détectée sur votre espace. Confirmez votre numéro {phone} et code OTP : "
            "https://azur-sec-check.example.invalid/otp\n\nDépartement Sécurité"
        ),
        "clues": [
            "Prétexte d'alerte sécurité bancaire",
            "Demande de code OTP via un lien externe",
            "Adresse URL factice",
        ],
    },
    "hr_policy_update": {
        "brand": "CloudDocs Atlas",
        "subject": "Signature obligatoire du règlement interne ({employer})",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "La direction de {employer} vous prie de signer l'avenant avant ce soir via {email} : "
            "https://clouddocs-atlas.example.invalid/sign"
        ),
        "clues": [
            "Exploitation de votre employeur connu publiquement",
            "Délai contraint (« avant ce soir »)",
            "Domaine tiers externe",
        ],
    },
    "campus_scholarship": {
        "brand": "Portail Campus Horizon",
        "subject": "Revalidation dossier bourse ({school})",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Votre dossier étudiant ({school}) doit être revalidé sous 48h : "
            "https://campus-horizon.example.invalid/verify"
        ),
        "clues": [
            "Ciblage basé sur l'établissement scolaire exposé",
            "Lien hors domaine académique",
        ],
    },
    "tax_refund_scam": {
        "brand": "Portail e-Fiscalité & CNSS",
        "subject": "Remboursement d'un trop-perçu fiscal de 340,00 TND",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Suite à la régularisation annuelle, vous êtes éligible à un remboursement de 340,00 TND. "
            "Saisissez votre carte bancaire ou RIB sous 24h pour recevoir le virement : "
            "https://remboursement-fiscal-tn.example.invalid/rib"
        ),
        "clues": [
            "Appât financier inattendu (« remboursement de 340 TND »)",
            "Demande de carte bancaire ou RIB pour recevoir de l'argent",
            "Nom de domaine non gouvernemental (.example.invalid au lieu de .gov.tn)",
        ],
    },
    "social_copyright_strike": {
        "brand": "Support Sécurité Réseaux",
        "subject": "Avertissement : suspension de votre compte sous 12 heures",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Votre profil ({email}) a fait l'objet d'un signalement pour violation de droits d'auteur. "
            "Faites appel immédiatement via ce formulaire pour éviter la suppression définitive : "
            "https://meta-appeal-center.example.invalid/appeal"
        ),
        "clues": [
            "Pression psychologique extrême (« suppression sous 12 heures »)",
            "Menace de perte de compte sans détails précis",
            "Domaine d'appel externe usurpant la plateforme",
        ],
    },
    "cloud_storage_full": {
        "brand": "Messagerie Cloud Pro",
        "subject": "Boîte mail saturée à 99 % — messages entrants bloqués",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Votre espace lié à {email} a atteint 99 % de capacité. Vos prochains messages seront rejetés "
            "si vous ne revalidez pas votre mot de passe pour débloquer +10 Go gratuits : "
            "https://webmail-quota-fix.example.invalid/login"
        ),
        "clues": [
            "Prétexte technique courant (« boîte mail pleine »)",
            "Demande de reconnexion par mot de passe sur un lien externe",
            "Lien différent du fournisseur officiel de messagerie",
        ],
    },
    "ceo_giftcard_fraud": {
        "brand": "Direction Interne ({employer})",
        "subject": "Demande confidentielle urgente — en réunion",
        "body": (
            "{marker}\nBonjour {name},\n\n"
            "Je suis en déplacement pour {employer} et je ne peux pas appeler. "
            "Peux-tu acheter 3 cartes prépayées de 100 TND et m'envoyer les codes sur {email} avant 17h ? "
            "Je te rembourse dès mon retour.\nMerci."
        ),
        "clues": [
            "Usurpation d'un supérieur ou collègue (« fraude au président »)",
            "Refus d'appel téléphonique (« je ne peux pas appeler »)",
            "Demande inhabituelle de cartes prépayées / codes confidentiels urgents",
        ],
    },
}

OFFICIAL_TUNISIAN_DOMAINS = {
    "poste.tn": ["poste tunisienne", "la poste", "rapidpost"],
    "biat.com.tn": ["biat"],
    "stb.com.tn": ["stb"],
    "cnss.tn": ["cnss"],
    "finances.gov.tn": ["impots", "impôts", "finances"],
    "tunisietelecom.tn": ["tunisie telecom", "tunisie télécom"],
    "ooredoo.tn": ["ooredoo"],
}


def stub_mask_pii(text: str) -> str:
    """Stub for I-08 masking service before bounded LLM drafting."""
    masked = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "<EMAIL_1>", text)
    masked = re.sub(r"\+216[\s.\-]?\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}", "<PHONE_1>", masked)
    return masked


def stub_generate_simulation(scenario_type: str, difficulty: int, attrs: dict[str, str]) -> dict[str, Any]:
    """Stub for I-12 SimulationScenario generator from B6."""
    tpl = SIMULATION_SCENARIO_STUBS.get(scenario_type) or SIMULATION_SCENARIO_STUBS["urgent_delivery"]
    ctx = {
        "marker": SIMULATION_MARKER,
        "name": attrs.get("full_name", "Utilisateur"),
        "city": attrs.get("city", "Tunis"),
        "phone": attrs.get("phone", "+216 00 000 000"),
        "employer": attrs.get("employer", "votre organisation"),
        "email": attrs.get("email", "vous@exemple.local"),
        "school": attrs.get("school", "votre établissement"),
    }
    body = tpl["body"].format(**ctx)
    brand = tpl["brand"].format(**ctx)
    subject_text = tpl["subject"].format(**ctx)
    clues = list(tpl["clues"])
    if difficulty >= 4:
        clues.append("Personnalisation multicritères (nom + contexte professionnel/local)")

    return {
        "id": str(uuid.uuid4()),
        "stub": True,
        "scenario_type": scenario_type if scenario_type in SIMULATION_SCENARIO_STUBS else "urgent_delivery",
        "difficulty": difficulty,
        "fictional_brand": brand,
        "subject": f"{SIMULATION_MARKER} {subject_text}",
        "body_text": body,
        "simulation_marker": SIMULATION_MARKER,
        "clues": clues,
    }


def stub_analyze_fraud(content: str, input_kind: str = "text") -> dict[str, Any]:
    """Stub for I-13/I-14 FraudVerdict (A8 safe_inspect + B7 FraudVerdict)."""
    analysis_text = content
    headers_info: dict[str, Any] = {}
    from_domain = ""

    if input_kind in ("eml", "msg"):
        msg = email.message_from_string(content, policy=email_policy)
        from_hdr = str(msg.get("From", ""))
        reply_to = str(msg.get("Reply-To", ""))
        auth_res = str(msg.get("Authentication-Results", "")).lower()
        from_domain = from_hdr.split("@")[-1].rstrip("> ").lower() if "@" in from_hdr else ""
        reply_domain = reply_to.split("@")[-1].rstrip("> ").lower() if "@" in reply_to else ""
        headers_info = {
            "from": from_hdr,
            "reply_to": reply_to,
            "reply_to_mismatch": bool(reply_domain and from_domain and reply_domain != from_domain),
            "spf_fail": "spf=fail" in auth_res or "spf=softfail" in auth_res,
            "dmarc_fail": "dmarc=fail" in auth_res,
        }
        analysis_text = f"{msg.get('Subject', '')}\n{content}"

    urls = re.findall(r"https?://[^\s<>\"')\]]+", analysis_text, flags=re.IGNORECASE)
    signals: list[dict[str, Any]] = []
    score = 0.0

    for u in urls:
        parsed = urlparse(u)
        host = (parsed.hostname or "").lower()
        flags: list[str] = []
        if parsed.scheme != "https":
            flags.append("non_https")
        if any(host.endswith(t) for t in (".xyz", ".top", ".tk", ".click", ".loan")):
            flags.append("suspicious_tld")
        if "0" in host or "xn--" in host:
            flags.append("homoglyph_or_punycode")
        if flags:
            pts = min(40, len(flags) * 15)
            score += pts
            signals.append({"type": "url", "detail": f"Lien suspect ({host}) : {', '.join(flags)}", "points": pts})

    lower = analysis_text.lower()
    if any(w in lower for w in ("urgent", "24h", "suspendu", "bloqué", "immédiat", "عاجل")):
        score += 20
        signals.append({"type": "linguistic", "detail": "Sentiment d'urgence artificielle détecté", "points": 20})
    if any(w in lower for w in ("otp", "mot de passe", "password", "carte", "iban", "pin", "tnd", "payer")):
        score += 25
        signals.append({"type": "linguistic", "detail": "Demande d'identifiant, code OTP ou paiement", "points": 25})
    for official, aliases in OFFICIAL_TUNISIAN_DOMAINS.items():
        if any(a in lower for a in aliases) and (not from_domain or official not in from_domain):
            score += 25
            signals.append({"type": "sender", "detail": f"Usurpation potentielle d'organisme officiel ({official})", "points": 25})
            break
    if headers_info.get("reply_to_mismatch") or headers_info.get("spf_fail") or headers_info.get("dmarc_fail"):
        score += 20
        signals.append({"type": "header", "detail": "Anomalie d'en-tête email (SPF/DMARC ou Reply-To différent)", "points": 20})

    risk_score = min(100.0, round(score, 1))
    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "moderate"
    else:
        risk_level = "low"

    return {
        "id": str(uuid.uuid4()),
        "stub": True,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "signals": signals,
        "explanation": [s["detail"] for s in signals] or ["Aucun signal critique majeur détecté ; vérifiez toujours l'expéditeur."],
        "recommendations": [
            "Ne cliquez jamais sur les liens contenus dans ce message.",
            "Accédez au service en saisissant vous-même l'adresse officielle dans le navigateur.",
            "Conservez les captures et utilisez l'assistant de signalement ci-dessous si une fraude est avérée.",
        ],
        "already_clicked_steps": [
            "1. Changez immédiatement le mot de passe du compte concerné depuis un appareil sûr.",
            "2. Révoquez les sessions actives et activez l'authentification TOTP / Passkey.",
            "3. En cas de saisie bancaire, contactez votre banque pour faire opposition immédiatement.",
            "4. Signalez l'incident à l'opérateur, au service usurpé et au CERT / autorités (FR-D10).",
        ],
        "tutor_lesson_id": "lesson-phishing-01",
        "confidence": 0.86 if signals else 0.72,
        "limits": "Verdict basé sur le contrat I-14 (analyse technique + signaux linguistiques masqués). Indication probabiliste, non une preuve absolue.",
        "browser_links_opened": False,
    }
