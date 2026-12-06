"""C3: Form Analyzer Engine (FR-F01..FR-F14).

Hard privacy guarantee (FR-F10):
- Analyses ONLY structure, labels, technical posture, policy links, and dark patterns.
- Typed field values are explicitly ignored and NEVER stored or sent to an LLM.
"""
from __future__ import annotations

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
from app.c_modules.stubs.contracts import FIXTURE_FINDINGS

router = APIRouter(prefix="/api/v1/forms", tags=["C3-forms"])

SENSITIVE_KEYWORDS = {
    "critical": ("password", "mot de passe", "cin", "carte d'identité", "passport", "passeport", "iban", "rib", "cvv", "ssn", "carte bancaire"),
    "high": ("phone", "téléphone", "tel", "mobile", "birth", "naissance", "address", "adresse", "salary", "salaire"),
    "medium": ("email", "mail", "name", "nom", "prénom", "firstname", "lastname", "city", "ville", "company", "entreprise"),
}

PURPOSE_ESSENTIAL_MAP = {
    "newsletter": {"email"},
    "login": {"email", "password"},
    "contact": {"name", "email"},
    "ecommerce_checkout": {"name", "email", "address", "phone"},
    "account_signup": {"name", "email", "password"},
}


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
    essential = PURPOSE_ESSENTIAL_MAP.get(purpose, {"email", "name"})
    if any(e in blob for e in essential):
        return True, f"Nécessaire pour la finalité « {purpose} »."
    if any(k in blob for k in ("cin", "passport", "birth", "naissance", "salary", "iban", "cvv")) and purpose in ("newsletter", "contact", "account_signup"):
        return False, f"Donnée excessive pour « {purpose} » (minimisation RGPD Art. 5 / Loi 2004-63)."
    if any(k in blob for k in ("phone", "téléphone", "address", "adresse")) and purpose == "newsletter":
        return False, "Téléphone ou adresse inutile pour une newsletter."
    return True, "Champ acceptable selon la finalité déclarée."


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
            label = label_for.get(fid) or str(inp.get("placeholder") or inp.get("aria-label") or name)

            if ftype == "checkbox" and inp.has_attr("checked"):
                sibling_text = str(inp.next_sibling or "")
                parent_text = inp.parent.get_text(" ", strip=True) if inp.parent and inp.parent.name == "label" else ""
                text_near = f"{label} {parent_text} {sibling_text}".lower()
                if any(w in text_near for w in ("newsletter", "marketing", "partenaire", "offre", "promo", "partner")):
                    dark_patterns.append({
                        "pattern": "prechecked_marketing_box",
                        "severity": "high",
                        "detail": f"Case marketing pré-cochée : « {(label or parent_text or sibling_text).strip()[:80]} »",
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
        if any(p in full_text for p in ("non merci, je préfère payer plus", "no thanks, i don't care about security", "en continuant vous acceptez tous nos partenaires")):
            dark_patterns.append({
                "pattern": "forced_bundling_or_confirm_shaming",
                "severity": "medium",
                "detail": "Formulation manipulative (consentement groupé ou culpabilisation) détectée.",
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
    score = 10.0 + len(unnecessary) * 18.0 + len(dark_patterns) * 20.0 + (0 if https_ok else 30.0)
    score += (15.0 if typosquat_flag else 0.0) + min(15.0, len(set(third_party_scripts)) * 5.0)
    score += (10.0 if not policy_links and html.strip() else 0.0)
    score = min(100.0, round(score, 1))

    recs: list[str] = []
    if unnecessary:
        recs.append(f"Évitez de remplir {len(unnecessary)} champ(s) excessif(s) : {', '.join(f['label'] or f['name'] for f in unnecessary)}.")
    if dark_patterns:
        recs.append("Décochez les cases marketing pré-sélectionnées avant validation.")
    if correlations:
        recs.append("Certaines données demandées sont déjà exposées publiquement : utilisez un alias dédié (FR-F12).")
    if not https_ok:
        recs.append("Page non chiffrée (HTTP) : abandonnez la saisie.")
    if not recs:
        recs.append("Formulaire globalement sobre et conforme au principe de minimisation.")

    duration_ms = int((time.perf_counter() - started) * 1000)
    return {
        "target_url": url,
        "domain": host,
        "purpose": purpose,
        "input_mode": input_mode,
        "risk_score": score,
        "fields": fields,
        "field_count": len(fields),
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
