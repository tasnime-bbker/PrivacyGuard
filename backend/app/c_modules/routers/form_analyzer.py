"""C3: Form Analyzer Engine (FR-F01..FR-F14).

Hard privacy guarantee (FR-F10):
- Analyses ONLY structure, labels, technical posture, policy links, and dark patterns.
- Typed field values are explicitly ignored and NEVER stored or sent to an LLM.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import secrets
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import FormAnalysisRecord, Profile, get_db
from app.c_modules.services.form_ai_evaluator import evaluate_form_with_ai
from app.c_modules.stubs.contracts import FIXTURE_FINDINGS

router = APIRouter(prefix="/api/v1/forms", tags=["C3-forms"])

SENSITIVE_KEYWORDS = {
    "critical": ("password", "mot de passe", "pass", "cin", "carte d'identité", "identite", "passport", "passeport", "iban", "rib", "cvv", "ssn", "carte bancaire", "credit card"),
    "high": ("phone", "téléphone", "telephone", "tel", "mobile", "birth", "naissance", "dob", "address", "adresse", "salary", "salaire", "revenu", "income"),
    "medium": ("email", "mail", "name", "nom", "prénom", "prenom", "firstname", "lastname", "city", "ville", "company", "entreprise", "organisation", "age", "âge", "genre", "gender"),
}

PURPOSE_ESSENTIAL_MAP = {
    "newsletter": {"email", "mail"},
    "login": {"email", "mail", "password", "pass", "mot de passe", "username", "login"},
    "contact": {"name", "nom", "email", "mail", "message", "subject", "sujet", "objet"},
    "ecommerce_checkout": {"name", "nom", "email", "mail", "address", "adresse", "city", "ville", "zip", "postal", "phone", "tel", "téléphone"},
    "account_signup": {"name", "nom", "prenom", "prénom", "email", "mail", "password", "pass", "mot de passe", "username"},
}

MARKETING_OPTIN_KEYWORDS = (
    "newsletter", "marketing", "partenaire", "partners", "offre", "offers", "promo",
    "commercial", "publicit", "promotional", "subscribe", "partage", "third party", "tiers",
)


class FormAnalyzeRequest(BaseModel):
    url: str = ""
    html: str = ""
    purpose: str = "account_signup"
    fields_from_extension: list[dict[str, Any]] | None = None


class AliasGenerateRequest(BaseModel):
    base_email: str = "amine.benali@example.tn"
    service_domain: str = "newsletter.example.tn"


def _classify_field(name: str, label: str, ftype: str) -> str:
    blob = f"{name} {label} {ftype}".lower()
    for level in ("critical", "high", "medium"):
        if any(k in blob for k in SENSITIVE_KEYWORDS[level]):
            return level
    return "low"


def _is_field_necessary(name: str, label: str, ftype: str, purpose: str) -> tuple[bool, str]:
    blob = f"{name} {label} {ftype}".lower()
    if ftype == "checkbox" and any(k in blob for k in MARKETING_OPTIN_KEYWORDS):
        return False, "Option commerciale / partenaires : ne doit jamais être imposée ni pré-cochée (RGPD Art. 7)."
    is_custom = purpose not in PURPOSE_ESSENTIAL_MAP
    essential = PURPOSE_ESSENTIAL_MAP.get(purpose, {"email", "mail", "name", "nom"})
    if any(e in blob for e in essential):
        return True, f"Indispensable pour la finalité « {purpose} »."
    if any(k in blob for k in ("cin", "identite", "carte d'identité", "passport", "passeport", "birth", "naissance", "dob", "salary", "salaire", "revenu", "iban", "rib", "cvv", "ssn")):
        if purpose in ("newsletter", "contact", "account_signup", "login") or is_custom:
            return False, f"Donnée très sensible et a priori excessive pour « {purpose} » (minimisation RGPD Art. 5)."
    if any(k in blob for k in ("phone", "téléphone", "telephone", "tel", "mobile", "address", "adresse", "city", "ville", "company", "entreprise", "age", "âge", "gender", "genre")):
        if purpose in ("newsletter", "login"):
            return False, f"Information superflue pour une simple finalité « {purpose} »."
    if any(k in blob for k in ("name", "nom", "prénom", "prenom")) and purpose == "newsletter":
        return False, "Un nom complet n'est pas nécessaire pour recevoir une newsletter."
    return True, "Champ cohérent avec la finalité déclarée."


def analyze_form_structure(
    *,
    html: str = "",
    url: str = "",
    purpose: str = "account_signup",
    fields_override: list[dict[str, Any]] | None = None,
    sec_headers: dict[str, str] | None = None,
    redirects_count: int = 0,
) -> dict[str, Any]:
    started = time.perf_counter()
    fields: list[dict[str, Any]] = []
    dark_patterns: list[dict[str, str]] = []
    policy_links: list[str] = []
    third_party_scripts: list[str] = []

    input_mode = "live_dom" if fields_override is not None else ("url" if url and not html.strip() else "pasted_html")

    if fields_override is not None:
        for raw_f in fields_override:
            name = str(raw_f.get("name", ""))
            label = str(raw_f.get("label", name))
            ftype = str(raw_f.get("type", "text"))
            required = bool(raw_f.get("required", False))
            sensitivity = _classify_field(name, label, ftype)
            necessary, justif = _is_field_necessary(name, label, ftype, purpose)
            fields.append({
                "name": name,
                "label": label,
                "type": ftype,
                "required": required,
                "autocomplete": str(raw_f.get("autocomplete", "")),
                "sensitivity": sensitivity,
                "necessary": necessary,
                "justification": justif,
            })
            if raw_f.get("prechecked_consent"):
                dark_patterns.append({
                    "pattern": "prechecked_consent",
                    "severity": "high",
                    "detail": f"Case de consentement pré-cochée ({label or name}) — violation du consentement actif.",
                })
    elif html.strip():
        soup = BeautifulSoup(html, "html.parser")
        label_for = {
            str(lbl["for"]): lbl.get_text(" ", strip=True)
            for lbl in soup.find_all("label")
            if lbl.get("for")
        }
        for inp in soup.find_all(["input", "select", "textarea"]):
            ftype = str(inp.get("type", "text")).lower()
            if ftype in ("hidden", "submit", "button", "reset"):
                continue
            name = str(inp.get("name") or inp.get("id") or "")
            fid = str(inp.get("id") or "")
            parent_label_text = inp.parent.get_text(" ", strip=True) if inp.parent and inp.parent.name == "label" else ""
            label = label_for.get(fid) or parent_label_text or str(inp.get("placeholder") or inp.get("aria-label") or name)

            if ftype == "checkbox":
                sibling_text = str(inp.next_sibling or "")
                text_near = f"{label} {parent_label_text} {sibling_text}".lower()
                is_marketing = any(w in text_near for w in MARKETING_OPTIN_KEYWORDS)
                if inp.has_attr("checked") and (is_marketing or "accept" in text_near or "consent" in text_near or "rgpd" in text_near):
                    dark_patterns.append({
                        "pattern": "prechecked_marketing_box",
                        "severity": "high",
                        "detail": f"Case pré-cochée détectée : « {(label or sibling_text).strip()[:90]} » — un consentement doit être actif.",
                    })
                if inp.has_attr("required") and is_marketing:
                    dark_patterns.append({
                        "pattern": "forced_marketing_consent",
                        "severity": "high",
                        "detail": f"Consentement forcé : la case « {(label or sibling_text).strip()[:90]} » est marquée obligatoire.",
                    })

            sensitivity = _classify_field(name, label, ftype)
            necessary, justif = _is_field_necessary(name, label, ftype, purpose)
            fields.append({
                "name": name,
                "label": label,
                "type": ftype,
                "required": inp.has_attr("required"),
                "autocomplete": str(inp.get("autocomplete", "")),
                "sensitivity": sensitivity,
                "necessary": necessary,
                "justification": justif,
            })

        # Confirm-shaming or forced bundling text check (FR-F07)
        full_text = soup.get_text(" ", strip=True).lower()
        if any(p in full_text for p in (
            "non merci, je préfère payer plus",
            "no thanks, i don't care",
            "en continuant vous acceptez tous nos partenaires",
            "en cliquant vous acceptez de recevoir",
            "partager avec nos partenaires",
            "share with partners",
        )):
            dark_patterns.append({
                "pattern": "forced_bundling_or_confirm_shaming",
                "severity": "medium",
                "detail": "Formulation manipulative (consentement groupé avec partenaires ou culpabilisation) détectée.",
            })

        for frm in soup.find_all("form"):
            act = str(frm.get("action") or "").strip().lower()
            if act.startswith("http://"):
                dark_patterns.append({
                    "pattern": "insecure_form_action",
                    "severity": "high",
                    "detail": f"Le formulaire envoie ses données en HTTP non chiffré ({act[:80]}).",
                })

        for a in soup.find_all("a", href=True):
            txt = a.get_text(" ", strip=True).lower()
            href = str(a["href"])
            if any(k in txt or k in href.lower() for k in ("privacy", "confidentialit", "rgpd", "données personnelles", "legal")):
                policy_links.append(href)

        target_host = urlparse(url).hostname or ""
        for sc in soup.find_all("script", src=True):
            shost = urlparse(str(sc["src"])).hostname or ""
            if shost and target_host and shost != target_host:
                third_party_scripts.append(shost)

    parsed_url = urlparse(url) if url else None
    host = (parsed_url.hostname or "") if parsed_url else ""
    https_ok = (parsed_url.scheme == "https") if parsed_url and parsed_url.scheme else True
    typosquat_flag = bool(host and ("0" in host or "xn--" in host))

    technical_checks = {
        "https": https_ok,
        "typosquat_risk": typosquat_flag,
        "third_party_scripts": sorted(set(third_party_scripts))[:10],
        "redirects_count": redirects_count,
        "security_headers": sec_headers or {"strict-transport-security": "not_checked_offline"},
    }

    policy_summary = {
        "found": len(policy_links) > 0,
        "links": list(dict.fromkeys(policy_links))[:5],
        "summary": (
            f"{len(policy_links)} lien(s) vers une politique de confidentialité détecté(s). Vérifiez la durée de conservation et le DPO."
            if policy_links
            else "Aucun lien vers une politique de confidentialité détecté dans ce formulaire."
        ),
    }

    # FR-F11: Correlation with user's exposed attributes from I-16 findings
    field_blobs = " ".join(f"{f['name']} {f['label']} {f['type']}".lower() for f in fields)
    correlations: list[dict[str, str]] = []
    for finding in FIXTURE_FINDINGS:
        for attr in finding["exposed_attributes"]:
            if attr in field_blobs or (attr == "phone" and "tel" in field_blobs):
                correlations.append({
                    "attribute": attr,
                    "exposed_on": finding["domain"],
                    "note": f"Cet attribut ({attr}) figure déjà dans une exposition connue sur {finding['domain']}. Utilisez un alias ou minimisez.",
                })

    unnecessary = [f for f in fields if not f["necessary"]]
    essential_count = len(fields) - len(unnecessary)
    score_breakdown: list[dict[str, Any]] = []

    pts_unnecessary = len(unnecessary) * 18.0
    if pts_unnecessary:
        score_breakdown.append({"label": f"{len(unnecessary)} champ(s) excessif(s) / optionnel(s)", "points": int(pts_unnecessary)})

    pts_dp = len(dark_patterns) * 20.0
    if pts_dp:
        score_breakdown.append({"label": f"{len(dark_patterns)} piège(s) d'interface (dark pattern)", "points": int(pts_dp)})

    pts_http = 0.0 if https_ok else 30.0
    if pts_http:
        score_breakdown.append({"label": "Connexion HTTP non chiffrée", "points": int(pts_http)})

    pts_typo = 15.0 if typosquat_flag else 0.0
    if pts_typo:
        score_breakdown.append({"label": "Domaine suspect (typosquatting / punycode)", "points": int(pts_typo)})

    pts_scripts = min(15.0, len(set(third_party_scripts)) * 5.0)
    if pts_scripts:
        score_breakdown.append({"label": f"{len(set(third_party_scripts))} script(s) tiers détecté(s)", "points": int(pts_scripts)})

    pts_policy = 10.0 if not policy_links and html.strip() else 0.0
    if pts_policy:
        score_breakdown.append({"label": "Aucun lien vers une politique de confidentialité", "points": int(pts_policy)})

    base_score = 5.0 if fields else 0.0
    score = min(100.0, round(base_score + pts_unnecessary + pts_dp + pts_http + pts_typo + pts_scripts + pts_policy, 1))

    if score >= 65:
        verdict_level = "high"
        verdict_title = "Formulaire intrusif — Prudence recommandée"
        verdict_summary = "Ce formulaire collecte des données excessives ou utilise des pièges d'interface. Évitez de fournir les champs superflus."
    elif score >= 30:
        verdict_level = "moderate"
        verdict_title = "Formulaire perfectible — Vigilance modérée"
        verdict_summary = "Certains points (consentement, transparence ou champs optionnels) méritent votre attention avant validation."
    else:
        verdict_level = "low"
        verdict_title = "Formulaire sobre et respectueux"
        verdict_summary = "La collecte semble proportionnée à la finalité déclarée et aucun piège majeur n'a été détecté."

    recs: list[str] = []
    if unnecessary:
        optional_unnec = [f["label"] or f["name"] for f in unnecessary if not f["required"] and f.get("type") != "checkbox"]
        req_unnec = [f["label"] or f["name"] for f in unnecessary if f["required"] and f.get("type") != "checkbox"]
        if optional_unnec:
            recs.append(f"Laissez vides les champs facultatifs superflus : {', '.join(optional_unnec)}.")
        if req_unnec:
            recs.append(f"Champs obligatoires excessifs ({', '.join(req_unnec)}) : vérifiez si ce service est vraiment indispensable.")
    if dark_patterns or any(f.get("type") == "checkbox" and not f.get("necessary", True) for f in fields):
        recs.append("Décochez les cases marketing ou partenaires avant de soumettre le formulaire.")
    if correlations:
        recs.append("Certaines informations demandées figurent déjà dans des expositions publiques connues : limitez leur diffusion.")
    if not policy_links and html.strip():
        recs.append("Aucune politique de confidentialité liée : vérifiez comment le site gère vos données avant de valider.")
    if not https_ok:
        recs.append("Page non chiffrée (HTTP) : ne saisissez aucune donnée personnelle ou mot de passe.")
    if not recs:
        recs.append("Formulaire globalement sobre et conforme au principe de minimisation.")

    duration_ms = int((time.perf_counter() - started) * 1000)
    return {
        "target_url": url,
        "domain": host,
        "purpose": purpose,
        "is_custom_purpose": purpose not in PURPOSE_ESSENTIAL_MAP,
        "input_mode": input_mode,
        "risk_score": score,
        "verdict": {
            "level": verdict_level,
            "title": verdict_title,
            "summary": verdict_summary,
        },
        "score_breakdown": score_breakdown,
        "fields": fields,
        "field_count": len(fields),
        "essential_count": essential_count,
        "unnecessary_count": len(unnecessary),
        "technical_checks": technical_checks,
        "policy_summary": policy_summary,
        "dark_patterns": dark_patterns,
        "exposure_correlation": correlations[:5],
        "recommendations": recs,
        "analysis_duration_ms": duration_ms,
        "typed_values_stored": False,
    }


@router.post("/analyze")
async def analyze_form(
    body: FormAnalyzeRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    html_to_parse = body.html
    sec_headers: dict[str, str] = {}
    redirects = 0
    if body.url and not html_to_parse.strip() and body.fields_from_extension is None:
        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                resp = await client.get(body.url, headers={"User-Agent": "PrivacyGuardAI-FormAnalyzer/1.0"})
                redirects = len(resp.history)
                sec_headers = {
                    k: v
                    for k, v in resp.headers.items()
                    if k.lower() in ("strict-transport-security", "content-security-policy", "x-frame-options")
                }
                if resp.status_code < 400:
                    html_to_parse = resp.text[:250_000]
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Unable to fetch URL safely: {exc}")

    if not html_to_parse.strip() and body.fields_from_extension is None:
        raise HTTPException(status_code=400, detail="Provide 'html', 'url', or 'fields_from_extension'")

    result = analyze_form_structure(
        html=html_to_parse,
        url=body.url,
        purpose=body.purpose,
        fields_override=body.fields_from_extension,
        sec_headers=sec_headers,
        redirects_count=redirects,
    )

    visible_text = ""
    if html_to_parse.strip():
        visible_text = BeautifulSoup(html_to_parse, "html.parser").get_text(" ", strip=True)[:600]
    result = await asyncio.to_thread(evaluate_form_with_ai, result, visible_text)

    rec = FormAnalysisRecord(
        user_id=user.id,
        target_url=result["target_url"],
        domain=result["domain"],
        purpose=result["purpose"],
        input_mode=result["input_mode"],
        risk_score=result["risk_score"],
        field_count=result["field_count"],
        unnecessary_count=result["unnecessary_count"],
        fields_json=json.dumps(result["fields"], ensure_ascii=False),
        technical_checks_json=json.dumps(result["technical_checks"], ensure_ascii=False),
        policy_summary_json=json.dumps(result["policy_summary"], ensure_ascii=False),
        dark_patterns_json=json.dumps(result["dark_patterns"], ensure_ascii=False),
        recommendations_json=json.dumps(result["recommendations"], ensure_ascii=False),
        exposure_correlation_json=json.dumps(result["exposure_correlation"], ensure_ascii=False),
        analysis_duration_ms=result["analysis_duration_ms"],
    )
    db.add(rec)
    await db.commit()
    return result


@router.post("/aliases/generate")
async def generate_aliases(body: AliasGenerateRequest):
    """FR-F12: Generate disposable/tagged email and handle aliases."""
    local, dom = (body.base_email.split("@", 1) + ["example.tn"])[:2]
    slug = "".join(c for c in body.service_domain.split(".")[0].lower() if c.isalnum())[:12] or "site"
    suffix = secrets.token_hex(2)
    return {
        "email_plus_alias": f"{local}+{slug}.{suffix}@{dom}",
        "relay_alias": f"pg.{slug}.{suffix}@relay.privacyguard.local",
        "handle_alias": f"@{slug}_user_{suffix}",
    }


@router.get("/history")
async def form_history(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(FormAnalysisRecord)
        .where(FormAnalysisRecord.user_id == user.id)
        .order_by(FormAnalysisRecord.created_at.desc())
        .limit(30)
    )
    return [
        {
            "id": r.id,
            "target_url": r.target_url,
            "domain": r.domain,
            "purpose": r.purpose,
            "input_mode": r.input_mode,
            "risk_score": r.risk_score,
            "field_count": r.field_count,
            "unnecessary_count": r.unnecessary_count,
            "dark_patterns": json.loads(r.dark_patterns_json or "[]"),
            "recommendations": json.loads(r.recommendations_json or "[]"),
            "analysis_duration_ms": r.analysis_duration_ms,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in res.scalars().all()
    ]


@router.get("/history/export.csv")
async def export_history_csv(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """FR-F13: Export analysed forms history as CSV."""
    res = await db.execute(
        select(FormAnalysisRecord).where(FormAnalysisRecord.user_id == user.id).order_by(FormAnalysisRecord.created_at.desc())
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "domain", "purpose", "input_mode", "risk_score", "field_count", "unnecessary_count", "created_at"])
    for r in res.scalars().all():
        writer.writerow([r.id, r.domain, r.purpose, r.input_mode, r.risk_score, r.field_count, r.unnecessary_count, r.created_at])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv")
