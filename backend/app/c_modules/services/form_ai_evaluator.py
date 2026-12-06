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


def _refresh_visitor_verdict(result: dict[str, Any]) -> None:
    """Recompute counts, score, verdict, and end-user recommendations consistently."""
    fields = result.get("fields", [])
    unnecessary = [f for f in fields if not f.get("necessary", True)]
    result["unnecessary_count"] = len(unnecessary)
    result["essential_count"] = len(fields) - len(unnecessary)

    tech = result.get("technical_checks", {})
    dark_patterns = result.get("dark_patterns", [])
    https_ok = bool(tech.get("https", True))
    typosquat_flag = bool(tech.get("typosquat_risk", False))
    third_party_count = len(set(tech.get("third_party_scripts", [])))
    policy_found = bool(result.get("policy_summary", {}).get("found", False))
    check_policy = result.get("input_mode") != "live_dom"

    base_score = 5.0 if fields else 0.0
    score = (
        base_score
        + len(unnecessary) * 18.0
        + len(dark_patterns) * 20.0
        + (0.0 if https_ok else 30.0)
        + (15.0 if typosquat_flag else 0.0)
        + min(15.0, third_party_count * 5.0)
        + (10.0 if check_policy and not policy_found else 0.0)
    )
    score = min(100.0, round(score, 1))
    result["risk_score"] = score

    if score >= 65:
        verdict_level = "high"
        verdict_title = "Formulaire intrusif — Prudence recommandée"
        verdict_summary = "Ce formulaire demande des informations excessives ou contient des pièges avant validation."
    elif score >= 30:
        verdict_level = "moderate"
        verdict_title = "Formulaire perfectible — Vigilance modérée"
        verdict_summary = "Certains champs facultatifs ou cases cochées méritent votre attention avant d'envoyer."
    else:
        verdict_level = "low"
        verdict_title = "Formulaire sobre et proportionné"
        verdict_summary = "Les champs demandés restent adaptés à l'objectif déclaré."

    result["verdict"] = {
        "level": verdict_level,
        "title": verdict_title,
        "summary": verdict_summary,
    }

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
            recs.append(f"Laissez vides les champs facultatifs superflus : {', '.join(opt_labels)}.")
        if req_labels:
            recs.append(f"Champs obligatoires excessifs ({', '.join(req_labels)}) : évitez de valider si ce service n'est pas indispensable.")
    if dark_patterns or any(f.get("type") == "checkbox" and not f.get("necessary", True) for f in fields):
        recs.append("Décochez les cases commerciales ou partenaires avant de soumettre.")
    if result.get("exposure_correlation"):
        recs.append("Certaines informations demandées figurent déjà dans des expositions publiques connues : limitez leur diffusion.")
    if not https_ok:
        recs.append("Page non chiffrée (HTTP) : ne saisissez aucune donnée personnelle.")
    if check_policy and not policy_found:
        recs.append("Aucune politique de confidentialité visible sur ce formulaire.")
    if not recs:
        recs.append("Aucune donnée excessive ni piège détecté : vous pouvez valider sereinement.")
    result["recommendations"] = recs


def evaluate_form_with_ai(result: dict[str, Any], form_visible_text: str = "") -> dict[str, Any]:
    """Enrich deterministic field necessity judgments using local Ollama AI when available."""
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
            "Tu aides un internaute à savoir quels champs d'un formulaire sont vraiment nécessaires selon son objectif. "
            "Pour chaque champ reçu, retourne son `name` exact, `necessary` (true uniquement si indispensable à l'objectif, "
            "false si excessif ou optionnel comme téléphone/CIN/marketing non requis), et `reason` (1 courte phrase claire "
            "adressée à l'internaute, en français)."
        )
        user_prompt = (
            f"Objectif du formulaire : « {result.get('purpose')} »\n"
            f"Champs (sans aucune valeur saisie) : {safe_fields}\n"
            f"Contexte texte visible : {form_visible_text[:350]}"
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
        is_critical_excess = any(k in blob for k in ("cin", "iban", "rib", "cvv", "passport", "passeport", "ssn"))
        if is_critical_excess and not f.get("necessary", True):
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

    _refresh_visitor_verdict(result)
    result["analysis_engine"] = f"hybrid_ai ({model_name})"
    return result
