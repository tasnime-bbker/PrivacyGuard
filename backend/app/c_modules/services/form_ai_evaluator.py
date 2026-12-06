"""Hybrid AI Form Evaluator (Deterministic Rules + Local Ollama Semantic Audit).

Hard privacy guarantee (FR-F10):
- NEVER transmits typed `input.value` strings or user personal data to any LLM.
- Only field structure (`name`, `label`, `type`, `required`), `purpose`, and sanitized
  visible form text are inspected.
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
    verdict_title: str = Field(min_length=4, max_length=120)
    verdict_summary: str = Field(min_length=8, max_length=280)
    extra_dark_patterns: list[str] = Field(default_factory=list, max_length=3)
    field_judgments: list[_AiFieldJudgment] = Field(default_factory=list)
    top_recommendations: list[str] = Field(default_factory=list, max_length=4)


def evaluate_form_with_ai(result: dict[str, Any], form_visible_text: str = "") -> dict[str, Any]:
    """Enrich deterministic form analysis with local Ollama AI when available."""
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
                "rule_necessary": bool(f.get("necessary", True)),
            }
            for f in result["fields"][:25]
        ]

        system_prompt = (
            "Tu es un auditeur expert RGPD / Loi 2004-63 spécialisé en minimisation des données et dark patterns. "
            "À partir de la finalité du formulaire et des intitulés de champs uniquement, évalue la nécessité de chaque champ, "
            "détecte les éventuels pièges d'interface subtils (consentement caché, culpabilisation, partage partenaires) "
            "dans le texte visible, et donne un verdict clair et concis en français."
        )
        user_prompt = (
            f"Finalité déclarée : {result.get('purpose')}\n"
            f"HTTPS actif : {result.get('technical_checks', {}).get('https', True)}\n"
            f"Politique de confidentialité présente : {result.get('policy_summary', {}).get('found', False)}\n"
            f"Champs détectés : {safe_fields}\n"
            f"Extrait texte visible du formulaire (sans valeurs saisies) : {form_visible_text[:600]}"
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

    # Merge AI semantic judgments conservatively: never downgrade an explicit deterministic excessive flag
    ai_by_name = {j.name.lower().strip(): j for j in ai_out.field_judgments if j.name.strip()}
    for f in result["fields"]:
        key = (f.get("name") or f.get("label") or "").lower().strip()
        j = ai_by_name.get(key)
        if not j:
            continue
        if f.get("necessary", True) and not j.necessary:
            f["necessary"] = False
            if j.reason.strip():
                f["justification"] = j.reason.strip()
        elif not f.get("necessary", True) and j.reason.strip():
            # Keep deterministic excessive classification, refine clarity if AI gave a crisp reason
            f["justification"] = j.reason.strip()

    existing_dp_texts = {d.get("detail", "").lower() for d in result.get("dark_patterns", [])}
    for dp_text in ai_out.extra_dark_patterns:
        clean_dp = dp_text.strip()
        if clean_dp and clean_dp.lower() not in existing_dp_texts:
            result.setdefault("dark_patterns", []).append({
                "pattern": "ai_semantic_dark_pattern",
                "severity": "medium",
                "detail": clean_dp,
            })

    # Recompute counts & risk score cleanly using the same objective weighting
    unnecessary = [f for f in result["fields"] if not f["necessary"]]
    result["unnecessary_count"] = len(unnecessary)
    result["essential_count"] = len(result["fields"]) - len(unnecessary)

    tech = result.get("technical_checks", {})
    base_score = 5.0 if result["fields"] else 0.0
    score = (
        base_score
        + len(unnecessary) * 18.0
        + len(result.get("dark_patterns", [])) * 20.0
        + (0.0 if tech.get("https", True) else 30.0)
        + (15.0 if tech.get("typosquat_risk") else 0.0)
        + min(15.0, len(set(tech.get("third_party_scripts", []))) * 5.0)
        + (10.0 if result.get("input_mode") != "live_dom" and not result.get("policy_summary", {}).get("found", True) else 0.0)
    )
    result["risk_score"] = min(100.0, round(score, 1))

    result["verdict"] = {
        "level": "high" if result["risk_score"] >= 65 else ("moderate" if result["risk_score"] >= 30 else "low"),
        "title": ai_out.verdict_title.strip(),
        "summary": ai_out.verdict_summary.strip(),
    }
    if ai_out.top_recommendations:
        result["recommendations"] = [r.strip() for r in ai_out.top_recommendations if r.strip()]

    result["analysis_engine"] = f"hybrid_ai ({model_name})"
    return result
