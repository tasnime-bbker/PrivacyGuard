"""Hybrid AI Form Evaluator (Deterministic Rules + Local Ollama Contextual Field Audit).

Hard privacy guarantee (FR-F10):
- NEVER transmits typed `input.value` strings or user personal data to any LLM.
- Uses local Ollama (`qwen2.5:1.5b`) strictly to judge field necessity in the user's
  stated context (`purpose`), while keeping dark-pattern detection, security checks,
  verdict titles, and visitor recommendations 100% consistent and deterministic.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.c_modules.core.config import settings
from app.c_modules.services.ollama_helper import pick_installed_ollama_model


class _AiFieldJudgment(BaseModel):
    name: str
    necessary: bool
    reason: str


class _AiFormAuditSchema(BaseModel):
    field_judgments: list[_AiFieldJudgment] = Field(default_factory=list)


def _refresh_visitor_verdict(result: dict[str, Any], language: str = "fr") -> None:
    """Recompute counts, score, verdict, and end-user recommendations consistently."""
    en = str(language).lower().startswith("en")
    fields = result.get("fields", [])
    unnecessary = [f for f in fields if not f.get("necessary", True)]
    result["unnecessary_count"] = len(unnecessary)
    result["essential_count"] = len(fields) - len(unnecessary)

    tech = result.get("technical_checks", {})
    dark_patterns = result.get("dark_patterns", [])
    red_flags = result.get("red_flags", [])
    https_ok = bool(tech.get("https", True))
    third_party_count = len(set(tech.get("third_party_scripts", [])))
    policy_found = bool(result.get("policy_summary", {}).get("found", False))

    pts_red_flags = sum(float(rf.get("points", 25)) for rf in red_flags)
    pts_dp = sum(
        20.0
        for dp in dark_patterns
        if not (dp.get("pattern") == "insecure_form_action" and any(rf.get("category") == "domain_transport_mismatch" for rf in red_flags))
    )
    pts_http = 0.0 if https_ok or any(rf.get("category") == "domain_transport_mismatch" for rf in red_flags) else 30.0
    pts_policy = 8.0 if (not policy_found and (red_flags or unnecessary or dark_patterns)) else 0.0

    score = (
        pts_red_flags
        + len(unnecessary) * 18.0
        + pts_dp
        + pts_http
        + min(15.0, third_party_count * 5.0)
        + pts_policy
    )
    score = min(100.0, round(score, 1))
    result["risk_score"] = score

    if score >= 85 or len(red_flags) >= 3:
        result["suspicion_status"] = "highly_suspicious"
        verdict_level = "high"
        verdict_title = "Highly Suspicious Form — Combined Fraud Signals" if en else "Formulaire hautement suspect — Signaux cumulés"
        verdict_summary = (
            "Multiple critical red flags detected across content, sensitive fields, hidden tracking, transport/domain, or scripts."
            if en
            else "Plusieurs signaux critiques détectés (ingénierie sociale, champs cachés, données sensibles, transport ou scripts)."
        )
    elif score >= 25 or len(red_flags) >= 1:
        result["suspicion_status"] = "suspicious"
        verdict_level = "high" if score >= 55 else "moderate"
        rf_names = ", ".join(dict.fromkeys(str(rf.get("category", "")).replace("_", " ") for rf in red_flags[:3] if rf.get("category")))
        verdict_title = (
            f"Suspicious Form ({rf_names})" if rf_names and en
            else f"Formulaire suspect ({rf_names})" if rf_names
            else ("Improvable Form — Moderate Caution" if en else "Formulaire suspect / perfectible — Prudence requise")
        )
        verdict_summary = (
            "Red flags or excessive data collection were detected in this form."
            if en
            else "Des signaux d'alerte ou une collecte excessive ont été relevés."
        )
    else:
        result["suspicion_status"] = "not_suspicious"
        verdict_level = "low"
        verdict_title = "Not Suspicious — Clean & Proportionate Form" if en else "Non suspect — Formulaire sobre et sûr"
        verdict_summary = (
            "Clean HTTPS form structure proportionate to its context with zero red flags."
            if en
            else "Formulaire HTTPS propre et proportionné sans aucun signal rouge détecté."
        )

    result["verdict"] = {
        "level": verdict_level,
        "title": verdict_title,
        "summary": verdict_summary,
    }
    if not red_flags and result.get("recommendations"):
        pass

    if red_flags:
        return

    recs: list[str] = []
    if unnecessary:
        opt_labels = [
            f.get("label") or f.get("name")
            for f in unnecessary
            if not f.get("required") and f.get("type") != "checkbox"
        ]
        req_labels = [
            f.get("label") or f.get("name")
            for f in unnecessary
            if f.get("required") and f.get("type") != "checkbox"
        ]
        if opt_labels:
            recs.append(
                f"Leave unnecessary optional fields blank: {', '.join(opt_labels)}."
                if en
                else f"Laissez vides les champs facultatifs superflus : {', '.join(opt_labels)}."
            )
        if req_labels:
            recs.append(
                f"Excessive required fields ({', '.join(req_labels)}): avoid submitting unless essential."
                if en
                else f"Champs obligatoires excessifs ({', '.join(req_labels)}) : évitez de valider si ce service n'est pas indispensable."
            )
    if dark_patterns or any(f.get("type") == "checkbox" and not f.get("necessary", True) for f in fields):
        recs.append(
            "Uncheck marketing or partner boxes before submitting."
            if en
            else "Décochez les cases commerciales ou partenaires avant de soumettre."
        )
    if result.get("exposure_correlation") and (unnecessary or dark_patterns):
        recs.append(
            "Some requested fields already appear in known public exposures: limit sharing."
            if en
            else "Certaines informations demandées figurent déjà dans des expositions publiques connues : limitez leur diffusion."
        )
    if not https_ok:
        recs.append(
            "Unencrypted page (HTTP): do not enter any personal data."
            if en
            else "Page non chiffrée (HTTP) : ne saisissez aucune donnée personnelle."
        )
    if not policy_found and (unnecessary or dark_patterns):
        recs.append(
            "No visible privacy policy link found on this form."
            if en
            else "Aucune politique de confidentialité visible sur ce formulaire."
        )
    if not recs:
        recs.append(
            "No red flags or excessive data detected: safe to proceed."
            if en
            else "Aucun signal rouge ni donnée excessive détecté : vous pouvez valider sereinement."
        )
    result["recommendations"] = recs


def evaluate_form_with_ai(result: dict[str, Any], form_visible_text: str = "", language: str = "fr") -> dict[str, Any]:
    """Enrich deterministic field necessity judgments using local Ollama AI when available."""
    en = str(language).lower().startswith("en")
    model_name = pick_installed_ollama_model()
    if not model_name or not result.get("fields"):
        result["analysis_engine"] = "deterministic_rules"
        return result

    try:
        from app.llm_gateway.passerelle import interroger_modele_valide

        safe_fields = [
            {
                "name": f.get("name", ""),
                "label": f.get("label", ""),
                "type": f.get("type", "text"),
                "required": bool(f.get("required", False)),
            }
            for f in result["fields"][:25]
        ]

        system_prompt = (
            "You help a user check which form fields are genuinely needed for their stated purpose. "
            "For each field, return exact `name`, `necessary` (true only if strictly required for the purpose, "
            "false if excessive or optional marketing), and `reason` (1 short clear sentence in English)."
            if en
            else "Tu aides un internaute à savoir quels champs d'un formulaire sont vraiment nécessaires selon son objectif. "
            "Pour chaque champ reçu, retourne son `name` exact, `necessary` (true uniquement si indispensable à l'objectif, "
            "false si excessif ou optionnel comme téléphone/CIN/marketing non requis), et `reason` (1 courte phrase claire "
            "adressée à l'internaute, en français)."
        )
        user_prompt = (
            f"Objectif / Purpose: '{result.get('purpose')}'\n"
            f"Fields (no values): {safe_fields}\n"
            f"Visible text snippet: {form_visible_text[:350]}"
        )

        ai_out = interroger_modele_valide(
            user_prompt,
            _AiFormAuditSchema,
            systeme=system_prompt,
            modele=model_name,
            hote=settings.ollama_base_url,
            delai_s=30.0,
        )
    except Exception:
        result["analysis_engine"] = "deterministic_rules"
        return result

    is_custom = bool(result.get("is_custom_purpose"))
    purpose_key = str(result.get("purpose", "")).lower().strip()
    core_essential_map = {
        "newsletter": ("email", "mail"),
        "login": ("email", "mail", "password", "pass", "mot de passe", "username", "login"),
        "contact": ("name", "nom", "full_name", "email", "mail", "message", "subject", "sujet", "objet"),
        "ecommerce_checkout": ("name", "nom", "full_name", "email", "mail", "address", "adresse", "city", "ville", "zip", "postal", "phone", "tel"),
        "account_signup": ("name", "nom", "full_name", "prenom", "prénom", "email", "mail", "password", "pass", "mot de passe", "username"),
    }
    protected_tokens = core_essential_map.get(purpose_key, ())

    ai_by_name = {j.name.lower().strip(): j for j in ai_out.field_judgments if j.name.strip()}
    for f in result["fields"]:
        key = (f.get("name") or f.get("label") or "").lower().strip()
        alt_key = (f.get("label") or "").lower().strip()
        j = ai_by_name.get(key) or ai_by_name.get(alt_key)
        if not j:
            continue

        blob = f"{f.get('name', '')} {f.get('label', '')}".lower()
        is_marketing_box = f.get("type") == "checkbox" and any(
            k in blob for k in ("newsletter", "marketing", "partenaire", "promo", "commercial", "offre")
        )
        if is_marketing_box:
            continue

        # Never downgrade critical excessive fields like CIN/IBAN/CVV/Passport to necessary=True
        is_critical_excess = any(k in blob for k in ("cin", "iban", "rib", "cvv", "passport", "passeport", "ssn", "pin", "card"))
        if is_critical_excess and not f.get("necessary", True):
            continue

        # Never allow small local LLM hallucinations to flag core essential fields (e.g. Name/Email/Message in a contact form) as excessive
        is_core_essential = bool(protected_tokens) and any(tok in blob for tok in protected_tokens)
        if is_core_essential and f.get("necessary", True):
            continue

        if is_custom:
            f["necessary"] = bool(j.necessary)
            if j.reason.strip():
                f["justification"] = j.reason.strip()
        elif f.get("necessary", True) and not j.necessary:
            f["necessary"] = False
            if j.reason.strip():
                f["justification"] = j.reason.strip()
        elif not f.get("necessary", True) and j.reason.strip():
            f["justification"] = j.reason.strip()

    _refresh_visitor_verdict(result, language=language)
    result["analysis_engine"] = f"hybrid_ai ({model_name})"
    return result
