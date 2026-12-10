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
import re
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
from app.c_modules.services.ocr_helper import extract_text_from_image_base64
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

_SUSPICIOUS_FORM_TLDS = (".xyz", ".top", ".tk", ".click", ".loan", ".buzz", ".cfd", ".icu", ".vip", ".shop", ".cc", ".gq", ".ml", ".ga", ".work", ".rest")

_HIDDEN_TRACKING_NAMES = (
    "victim", "target", "track", "referrer", "referer", "bank_domain", "bankdomain",
    "domain", "spoof", "token", "session", "uid", "user_id", "redirect", "next_url", "campaign",
)

_BRAND_HINTS_FOR_FORM: dict[str, tuple[str, ...]] = {
    "paypal.com": ("paypal",),
    "microsoft.com": ("microsoft", "office 365", "outlook"),
    "google.com": ("google", "gmail"),
    "apple.com": ("apple", "icloud"),
    "biat.com.tn": ("biat",),
    "stb.com.tn": ("stb bank",),
    "attijaribank.com.tn": ("attijari",),
    "poste.tn": ("poste tunisienne", "rapidpost"),
    "supabase.io": ("supabase",),
}


def _host_matches(host: str, domain: str) -> bool:
    h = host.lower().strip(".")
    d = domain.lower().strip(".")
    return h == d or h.endswith(f".{d}")


class FormAnalyzeRequest(BaseModel):
    url: str = ""
    html: str = ""
    image_base64: str | None = None
    purpose: str = "auto"
    language: str = "fr"
    fields_from_extension: list[dict[str, Any]] | None = None


def _infer_form_purpose(url: str, html: str, ocr_text: str) -> str:
    """Automatically infer the form category from URL, HTML/OCR text, and field signals."""
    blob = f"{url} {html[:4000]} {ocr_text[:2000]}".lower()
    if any(k in blob for k in ("newsletter", "subscribe", "abonnement", "infolettre")):
        return "newsletter"
    if any(k in blob for k in ("checkout", "shipping", "livraison", "commande", "panier", "cart", "billing", "delivery")):
        return "ecommerce_checkout"
    if any(k in blob for k in ("contact", "message", "support", "demande d'info", "inquiry")) and "password" not in blob and "mot de passe" not in blob:
        return "contact"
    if any(k in blob for k in ("sign in", "log in", "login", "connexion", "se connecter")) and not any(
        k in blob for k in ("sign up", "register", "inscription", "create account", "créer un compte")
    ):
        return "login"
    return "account_signup"


def _ocr_text_to_synthetic_fields(ocr_text: str) -> list[dict[str, Any]]:
    """Extract plausible form fields from OCR text lines of a form screenshot."""
    field_hints: tuple[tuple[str, str, str], ...] = (
        ("email password", "email_password", "password"),
        ("mail password", "email_password", "password"),
        ("mot de passe email", "email_password", "password"),
        ("email", "email", "email"),
        ("mail", "email", "email"),
        ("password", "password", "password"),
        ("mot de passe", "password", "password"),
        ("security answer", "security_answer", "text"),
        ("secret question", "security_answer", "text"),
        ("question secrète", "security_answer", "text"),
        ("otp", "otp", "text"),
        ("verification code", "otp", "text"),
        ("card number", "card_number", "text"),
        ("credit card", "card_number", "text"),
        ("carte bancaire", "card_number", "text"),
        ("cvv", "cvv", "text"),
        ("cvc", "cvv", "text"),
        ("pin", "pin", "password"),
        ("national id", "national_id", "text"),
        ("phone", "phone", "tel"),
        ("téléphone", "phone", "tel"),
        ("telephone", "phone", "tel"),
        ("cin", "cin", "text"),
        ("carte d'identité", "cin", "text"),
        ("passport", "passport", "text"),
        ("iban", "iban", "text"),
        ("rib", "rib", "text"),
        ("birth", "birthdate", "date"),
        ("naissance", "birthdate", "date"),
        ("address", "address", "text"),
        ("adresse", "address", "text"),
        ("name", "full_name", "text"),
        ("nom", "full_name", "text"),
        ("newsletter", "marketing_optin", "checkbox"),
        ("marketing", "marketing_optin", "checkbox"),
        ("partenaire", "partners_optin", "checkbox"),
        ("partner", "partners_optin", "checkbox"),
        ("promo", "promo_optin", "checkbox"),
    )
    found: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for line in ocr_text.splitlines():
        clean = line.strip()
        low = clean.lower()
        if not clean or len(clean) > 100:
            continue
        if low in ("message", "subject", "sujet", "objet", "comments", "commentaire") and "message" not in seen_names:
            seen_names.add("message")
            found.append({
                "name": "message",
                "label": clean,
                "type": "textarea",
                "required": False,
                "autocomplete": "",
            })
            continue
        for kw, fname, ftype in field_hints:
            if kw in low and fname not in seen_names:
                seen_names.add(fname)
                found.append({
                    "name": fname,
                    "label": clean[:70],
                    "type": ftype,
                    "required": "*" in clean or "obligatoire" in low or "required" in low,
                    "autocomplete": "",
                })
                break
    return found


class AliasGenerateRequest(BaseModel):
    base_email: str = "amine.benali@example.tn"
    service_domain: str = "newsletter.example.tn"


def _classify_field(name: str, label: str, ftype: str) -> str:
    blob = f"{name} {label} {ftype}".lower()
    for level in ("critical", "high", "medium"):
        if any(k in blob for k in SENSITIVE_KEYWORDS[level]):
            return level
    return "low"


def _is_field_necessary(name: str, label: str, ftype: str, purpose: str, language: str = "fr") -> tuple[bool, str]:
    en = str(language).lower().startswith("en")
    blob = f"{name} {label} {ftype}".lower()
    if ftype == "checkbox" and any(k in blob for k in MARKETING_OPTIN_KEYWORDS):
        return False, (
            "Marketing / partner opt-in: must never be forced or pre-checked (GDPR Art. 7)."
            if en
            else "Option commerciale / partenaires : ne doit jamais être imposée ni pré-cochée (RGPD Art. 7)."
        )
    is_custom = purpose not in PURPOSE_ESSENTIAL_MAP
    essential = PURPOSE_ESSENTIAL_MAP.get(purpose, {"email", "mail", "name", "nom"})
    if any(e in blob for e in essential):
        return True, (
            f"Essential for the stated purpose '{purpose}'."
            if en
            else f"Indispensable pour la finalité « {purpose} »."
        )
    if any(k in blob for k in ("cin", "identite", "carte d'identité", "passport", "passeport", "birth", "naissance", "dob", "salary", "salaire", "revenu", "iban", "rib", "cvv", "ssn")):
        if purpose in ("newsletter", "contact", "account_signup", "login") or is_custom:
            return False, (
                f"Highly sensitive data likely excessive for '{purpose}' (GDPR Art. 5 minimization)."
                if en
                else f"Donnée très sensible et a priori excessive pour « {purpose} » (minimisation RGPD Art. 5)."
            )
    if any(k in blob for k in ("phone", "téléphone", "telephone", "tel", "mobile", "address", "adresse", "city", "ville", "company", "entreprise", "age", "âge", "gender", "genre")):
        if purpose in ("newsletter", "login"):
            return False, (
                f"Superfluous information for a simple '{purpose}' purpose."
                if en
                else f"Information superflue pour une simple finalité « {purpose} »."
            )
    if any(k in blob for k in ("name", "nom", "prénom", "prenom")) and purpose == "newsletter":
        return False, (
            "A full name is not required simply to subscribe to a newsletter."
            if en
            else "Un nom complet n'est pas nécessaire pour recevoir une newsletter."
        )
    return True, ("Field aligns with the stated purpose." if en else "Champ cohérent avec la finalité déclarée.")


def analyze_form_structure(
    *,
    html: str = "",
    url: str = "",
    purpose: str = "account_signup",
    language: str = "fr",
    fields_override: list[dict[str, Any]] | None = None,
    visible_text_override: str = "",
    sec_headers: dict[str, str] | None = None,
    redirects_count: int = 0,
) -> dict[str, Any]:
    started = time.perf_counter()
    fields: list[dict[str, Any]] = []
    dark_patterns: list[dict[str, str]] = []
    red_flags: list[dict[str, Any]] = []
    policy_links: list[str] = []
    third_party_scripts: list[str] = []
    hidden_suspicious: list[str] = []
    autocomplete_off_inputs: list[str] = []
    mismatched_links: list[str] = []
    insecure_actions: list[str] = []
    lookalike_action_hosts: list[str] = []
    script_behaviors: list[str] = []
    en = str(language).lower().startswith("en")

    def _add_red_flag(category: str, label_fr: str, label_en: str, severity: str, points: int, excerpt: str, detail_fr: str, detail_en: str) -> None:
        red_flags.append({
            "category": category,
            "label": label_en if en else label_fr,
            "severity": severity,
            "points": points,
            "excerpt": excerpt[:220],
            "detail": detail_en if en else detail_fr,
        })

    input_mode = "live_dom" if fields_override is not None else ("url" if url and not html.strip() else "pasted_html")

    if fields_override is not None:
        for raw_f in fields_override:
            name = str(raw_f.get("name", ""))
            label = str(raw_f.get("label", name))
            ftype = str(raw_f.get("type", "text"))
            required = bool(raw_f.get("required", False))
            sensitivity = _classify_field(name, label, ftype)
            necessary, justif = _is_field_necessary(name, label, ftype, purpose, language)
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
        if visible_text_override.strip():
            full_text = visible_text_override.lower()
            urgency_hits = [w for w in ("urgent", "immediately", "immédiatement", "within 24 hours", "sous 24h", "24h", "48h", "suspended", "suspendu", "blocked", "bloqué", "terminated", "deactivated", "désactivé", "locked", "verrouillé", "last warning", "dernier rappel", "faute de quoi", "legal action", "account closure") if w in full_text]
            greeting_hits = [g for g in ("dear customer", "dear user", "dear member", "dear client", "valued customer", "dear account holder", "cher client", "cher utilisateur") if g in full_text]
            typo_hits = [t for t in ("kindly verify", "kindly confirm", "kindly update", "verifiy", "verfiy", "accout", "acount", "passwrod", "securty", "immediatly", "clic here", "update you details", "your informations") if t in full_text]
            if urgency_hits or typo_hits or (len(greeting_hits) >= 1 and bool(urgency_hits or typo_hits or "verify" in full_text or "confirm" in full_text)):
                se_signals = [*urgency_hits[:3], *greeting_hits[:2], *typo_hits[:2]]
                _add_red_flag(
                    "social_engineering",
                    "Ingénierie sociale (urgence, menace, formule générique ou fautes)",
                    "Social Engineering (threat/urgency wording, generic greeting, typos)",
                    "high",
                    32,
                    ", ".join(se_signals),
                    f"Texte manipulateur détecté dans le formulaire : {', '.join(se_signals)}.",
                    f"Manipulative pressure or pretext cues in form copy: {', '.join(se_signals)}.",
                )
            if "privacy policy" in full_text or "privacy_policy" in full_text or "politique de confidentialité" in full_text:
                policy_links.append("#visible-privacy-policy")
    elif html.strip():
        soup = BeautifulSoup(html, "html.parser")
        target_host = (urlparse(url).hostname or "").lower()
        label_for = {
            str(lbl["for"]): lbl.get_text(" ", strip=True)
            for lbl in soup.find_all("label")
            if lbl.get("for")
        }
        for frm in soup.find_all("form"):
            if str(frm.get("autocomplete") or "").strip().lower() == "off":
                autocomplete_off_inputs.append("<form autocomplete='off'>")
            for ev in ("onpaste", "oncopy", "oncut", "oncontextmenu", "onsubmit"):
                if frm.has_attr(ev):
                    script_behaviors.append(f"form {ev}")

        for inp in soup.find_all(["input", "select", "textarea"]):
            ftype = str(inp.get("type", "text")).lower()
            name = str(inp.get("name") or inp.get("id") or "")
            low_name = name.lower()

            if ftype == "hidden":
                # Never inspect/store field value; evaluate only attribute metadata/names.
                if low_name and low_name not in ("_csrf", "csrf_token", "csrfmiddlewaretoken"):
                    if any(k in low_name for k in _HIDDEN_TRACKING_NAMES):
                        hidden_suspicious.append(name)
                continue

            if ftype in ("submit", "button", "reset"):
                continue

            ac = str(inp.get("autocomplete") or "").strip().lower()
            if ac == "off":
                autocomplete_off_inputs.append(name or ftype)
            for ev in ("onpaste", "oncopy", "oncut", "oncontextmenu"):
                if inp.has_attr(ev):
                    script_behaviors.append(f"{name or ftype} {ev}")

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
            necessary, justif = _is_field_necessary(name, label, ftype, purpose, language)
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
        visible_only = soup.get_text(" ", strip=True)
        full_text = visible_only.lower()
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

        # Social engineering: urgency/threat wording, generic greetings, or scam typos
        urgency_hits = [w for w in ("urgent", "immediately", "immédiatement", "within 24 hours", "sous 24h", "24h", "48h", "suspended", "suspendu", "blocked", "bloqué", "terminated", "deactivated", "désactivé", "locked", "verrouillé", "last warning", "dernier rappel", "faute de quoi", "legal action", "account closure") if w in full_text]
        greeting_hits = [g for g in ("dear customer", "dear user", "dear member", "dear client", "valued customer", "dear account holder", "cher client", "cher utilisateur") if g in full_text]
        typo_hits = [t for t in ("kindly verify", "kindly confirm", "kindly update", "verifiy", "verfiy", "accout", "acount", "passwrod", "securty", "immediatly", "clic here", "update you details", "your informations") if t in full_text]
        if urgency_hits or typo_hits or len(greeting_hits) >= 1 and bool(urgency_hits or typo_hits or "verify" in full_text or "confirm" in full_text):
            se_signals = [*urgency_hits[:3], *greeting_hits[:2], *typo_hits[:2]]
            _add_red_flag(
                "social_engineering",
                "Ingénierie sociale (urgence, menace, formule générique ou fautes)",
                "Social Engineering (threat/urgency wording, generic greeting, typos)",
                "high",
                32,
                ", ".join(se_signals),
                f"Texte manipulateur détecté dans le formulaire : {', '.join(se_signals)}.",
                f"Manipulative pressure or pretext cues in form copy: {', '.join(se_signals)}.",
            )

        # Form action transport & domain mismatch checks
        for frm in soup.find_all("form"):
            act = str(frm.get("action") or "").strip()
            act_low = act.lower()
            if act_low.startswith("http://"):
                insecure_actions.append(act[:90])
                dark_patterns.append({
                    "pattern": "insecure_form_action",
                    "severity": "high",
                    "detail": (
                        f"Unencrypted HTTP form submission endpoint ({act[:80]})."
                        if en
                        else f"Le formulaire envoie ses données en HTTP non chiffré ({act[:80]})."
                    ),
                })
            if act_low.startswith(("http://", "https://")):
                ahost = (urlparse(act).hostname or "").lower()
                if ahost:
                    is_bad_tld = ahost.endswith(_SUSPICIOUS_FORM_TLDS)
                    has_homoglyph = bool("xn--" in ahost or re.search(r"[a-z]0[a-z]|[a-z]1[a-z]", ahost))
                    host_differs_from_page = bool(target_host and not _host_matches(ahost, target_host) and not _host_matches(target_host, ahost))
                    brand_mismatch = False
                    for official, bwords in _BRAND_HINTS_FOR_FORM.items():
                        if any(bw in full_text for bw in bwords) and not _host_matches(ahost, official):
                            brand_mismatch = True
                            break
                    if is_bad_tld or has_homoglyph or host_differs_from_page or brand_mismatch:
                        lookalike_action_hosts.append(ahost)

        for a in soup.find_all("a", href=True):
            txt = a.get_text(" ", strip=True)
            txt_low = txt.lower()
            href = str(a["href"]).strip()
            if any(k in txt_low or k in href.lower() for k in ("privacy", "confidentialit", "rgpd", "données personnelles", "legal")):
                policy_links.append(href)
            if href.lower().startswith(("http://", "https://")):
                href_host = (urlparse(href).hostname or "").lower()
                vis_url_m = re.search(r"(?:https?://)?(?:www\.)?([a-z0-9\-]+\.[a-z]{2,})", txt_low)
                if vis_url_m and href_host:
                    vis_host = vis_url_m.group(1).lower()
                    if vis_host != href_host and not _host_matches(href_host, vis_host):
                        mismatched_links.append(f"'{txt[:45]}' -> '{href_host}'")

        # Inline & external script inspection (paste/right-click block, action rewriting)
        for el in soup.find_all(True):
            if el.name in ("body", "div", "section", "html"):
                for ev in ("onpaste", "oncopy", "oncut", "oncontextmenu", "onsubmit"):
                    if el.has_attr(ev):
                        script_behaviors.append(f"{el.name} {ev}")
        for sc in soup.find_all("script"):
            src = sc.get("src")
            if src:
                shost = (urlparse(str(src)).hostname or "").lower()
                if shost and target_host and shost != target_host:
                    third_party_scripts.append(shost)
            sc_body = (sc.string or sc.get_text() or "").lower()
            if sc_body.strip():
                if re.search(r"addeventlistener\(['\"]paste['\"]|onpaste\s*=|clipboarddata", sc_body):
                    script_behaviors.append("paste-blocking JS")
                if re.search(r"addeventlistener\(['\"]contextmenu['\"]|oncontextmenu\s*=", sc_body):
                    script_behaviors.append("right-click-blocking JS")
                if re.search(r"\.action\s*=|setattribute\(['\"]action['\"]", sc_body):
                    script_behaviors.append("submit-time form.action rewrite")
                if re.search(r"addeventlistener\(['\"]submit['\"][\s\S]{0,250}(?:fetch\(|xmlhttprequest|sendbeacon|\.action)", sc_body):
                    script_behaviors.append("submit-time JS interception/exfiltration")

    parsed_url = urlparse(url) if url else None
    host = (parsed_url.hostname or "") if parsed_url else ""
    https_ok = ((parsed_url.scheme == "https") if parsed_url and parsed_url.scheme else True) and not insecure_actions
    typosquat_flag = bool((host and ("0" in host or "xn--" in host)) or lookalike_action_hosts)

    # Sensitive data over-collection & credential harvesting checks across all extracted fields
    field_blobs = " ".join(f"{f['name']} {f['label']} {f['type']}".lower() for f in fields)

    def _has_any(tokens: tuple[str, ...]) -> bool:
        return any(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", f"{f['name']} {f['label']}".lower()) for f in fields for t in tokens)

    # Financial + National ID over-collection
    fin_groups: list[str] = []
    if _has_any(("card_number", "cardnumber", "cc_number", "card number", "credit card", "debit card", "carte bancaire", "numéro de carte", "numero de carte")):
        fin_groups.append("Card number")
    if _has_any(("cvv", "cvc", "security code", "cryptogramme")):
        fin_groups.append("CVV")
    if _has_any(("pin", "card pin", "atm pin", "code pin", "code secret")):
        fin_groups.append("PIN")
    if _has_any(("cin", "national_id", "national id", "identity card", "carte d'identité", "passeport", "passport", "ssn")):
        fin_groups.append("National ID / CIN")
    if len(fin_groups) >= 2:
        _add_red_flag(
            "sensitive_data_overcollection",
            "Collecte excessive de données financières / d'identité",
            "Sensitive Data Over-Collection",
            "critical" if len(fin_groups) >= 3 else "high",
            38 if len(fin_groups) >= 3 else 30,
            ", ".join(fin_groups),
            f"Combinaison critique demandée dans un seul formulaire : {', '.join(fin_groups)}.",
            f"Critical financial and identity fields collected together in one form: {', '.join(fin_groups)}.",
        )

    # Credential harvesting bundle (password + email_password + security_answer + otp)
    cred_groups: list[str] = []
    has_email_pw = _has_any(("email_password", "email password", "mail_password", "mail password", "webmail password", "mot de passe email"))
    has_acct_pw = any(
        (f["type"] == "password" or any(k in f"{f['name']} {f['label']}".lower() for k in ("password", "mot de passe")))
        and not any(ek in f"{f['name']} {f['label']}".lower() for ek in ("email_password", "email password", "mail_password", "mail password"))
        for f in fields
    )
    if has_acct_pw:
        cred_groups.append("Password")
    if has_email_pw:
        cred_groups.append("Email Password")
    if _has_any(("security_answer", "security answer", "security_question", "security question", "secret question", "question secrète", "réponse secrète")):
        cred_groups.append("Security Answer")
    if _has_any(("otp", "2fa", "mfa", "one_time", "verification code", "code sms", "code de vérification")):
        cred_groups.append("OTP / 2FA Code")
    if len(cred_groups) >= 2:
        _add_red_flag(
            "credential_harvesting",
            "Récolte combinée d'identifiants et secrets (Credential Harvesting)",
            "Credential Harvesting Bundle",
            "critical" if len(cred_groups) >= 3 else "high",
            38 if len(cred_groups) >= 3 else 30,
            ", ".join(cred_groups),
            f"Ce formulaire cumule plusieurs secrets d'accès ({', '.join(cred_groups)}).",
            f"Form collects multiple authentication secrets together ({', '.join(cred_groups)}).",
        )

    # Hidden tracking / spoof fields & autocomplete=off
    if hidden_suspicious or autocomplete_off_inputs:
        hf_items: list[str] = []
        if hidden_suspicious:
            hf_items.append(f"hidden: {', '.join(dict.fromkeys(hidden_suspicious))}")
        if autocomplete_off_inputs:
            hf_items.append(f"autocomplete=off: {', '.join(dict.fromkeys(autocomplete_off_inputs[:5]))}")
        _add_red_flag(
            "hidden_fields",
            "Champs cachés suspects / suivi ou désactivation autocomplete",
            "Hidden Tracking / Spoof Fields & Autocomplete Off",
            "high",
            34 if hidden_suspicious else 25,
            " | ".join(hf_items),
            f"Attributs masqués ou de contournement détectés ({' ; '.join(hf_items)}).",
            f"Suspicious hidden inputs or disabled browser autofill detected ({'; '.join(hf_items)}).",
        )

    # Domain & transport mismatch (http:// action, lookalike host, href mismatch)
    if insecure_actions or lookalike_action_hosts or mismatched_links:
        dt_parts: list[str] = []
        if insecure_actions:
            dt_parts.append(f"HTTP action: {insecure_actions[0]}")
        if lookalike_action_hosts:
            dt_parts.append(f"Domain mismatch/lookalike: {', '.join(dict.fromkeys(lookalike_action_hosts))}")
        if mismatched_links:
            dt_parts.append(f"Mismatched anchor(s): {', '.join(mismatched_links[:2])}")
        sev = "critical" if (insecure_actions and (lookalike_action_hosts or mismatched_links)) or len(dt_parts) >= 2 else "high"
        _add_red_flag(
            "domain_transport_mismatch",
            "Anomalie de transport (HTTP) ou usurpation de domaine / lien",
            "Domain & Transport Mismatch",
            sev,
            36 if sev == "critical" else 28,
            " | ".join(dt_parts),
            f"Anomalie d'envoi ou de domaine ({' ; '.join(dt_parts)}).",
            f"Insecure transport, lookalike action domain, or deceptive link text ({'; '.join(dt_parts)}).",
        )

    # Script behavior (paste block, right-click block, submit action rewrite)
    if script_behaviors:
        uniq_sb = list(dict.fromkeys(script_behaviors))
        has_rewrite = any("rewrite" in b or "exfiltration" in b or "onsubmit" in b for b in uniq_sb)
        _add_red_flag(
            "script_behavior",
            "Comportement script suspect (blocage coller/clic droit ou réécriture d'action)",
            "Suspicious Script Behavior (Paste/Right-Click Block / Submit Rewrite)",
            "critical" if has_rewrite else "high",
            36 if has_rewrite else 30,
            ", ".join(uniq_sb[:6]),
            f"Scripts ou événements suspects sur le formulaire : {', '.join(uniq_sb[:6])}.",
            f"Suspicious DOM/JS behaviors detected: {', '.join(uniq_sb[:6])}.",
        )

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
            f"{len(policy_links)} lien(s) vers une politique de confidentialité détecté(s)."
            if policy_links
            else (
                "No privacy policy link detected in this snippet."
                if en
                else "Aucun lien vers une politique de confidentialité détecté."
            )
        ),
    }

    # FR-F11: Correlation with user's exposed attributes from I-16 findings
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

    for rf in red_flags:
        score_breakdown.append({"label": rf["label"], "points": rf["points"]})

    pts_red_flags = sum(rf["points"] for rf in red_flags)

    pts_unnecessary = len(unnecessary) * 18.0
    if pts_unnecessary:
        score_breakdown.append({"label": f"{len(unnecessary)} excessive / optional field(s)" if en else f"{len(unnecessary)} champ(s) excessif(s) / optionnel(s)", "points": int(pts_unnecessary)})

    pts_dp = sum(
        20.0
        for dp in dark_patterns
        if not (dp["pattern"] == "insecure_form_action" and any(rf["category"] == "domain_transport_mismatch" for rf in red_flags))
    )
    if pts_dp:
        score_breakdown.append({"label": f"{len(dark_patterns)} dark pattern(s)" if en else f"{len(dark_patterns)} piège(s) d'interface", "points": int(pts_dp)})

    pts_http = 0.0 if https_ok or any(rf["category"] == "domain_transport_mismatch" for rf in red_flags) else 30.0
    if pts_http:
        score_breakdown.append({"label": "Unencrypted HTTP connection" if en else "Connexion HTTP non chiffrée", "points": int(pts_http)})

    pts_scripts = min(15.0, len(set(third_party_scripts)) * 5.0)
    if pts_scripts:
        score_breakdown.append({"label": f"{len(set(third_party_scripts))} third-party script(s)" if en else f"{len(set(third_party_scripts))} script(s) tiers détecté(s)", "points": int(pts_scripts)})

    # Only add missing privacy policy weight when other issues exist, so clean isolated contact snippets stay 0/low.
    pts_policy = 8.0 if (not policy_links and html.strip() and (red_flags or unnecessary or dark_patterns)) else 0.0
    if pts_policy:
        score_breakdown.append({"label": "Missing privacy policy link" if en else "Aucun lien vers une politique de confidentialité", "points": int(pts_policy)})

    score = min(100.0, round(pts_red_flags + pts_unnecessary + pts_dp + pts_http + pts_scripts + pts_policy, 1))

    if score >= 85 or len(red_flags) >= 3:
        suspicion_status = "highly_suspicious"
        verdict_level = "high"
        verdict_title = (
            "Highly Suspicious Form — Combined Fraud Signals"
            if en
            else "Formulaire hautement suspect — Signaux de fraude cumulés"
        )
        verdict_summary = (
            "Multiple critical red flags detected across content, sensitive fields, hidden tracking, transport/domain, or scripts."
            if en
            else "Plusieurs signaux critiques détectés (ingénierie sociale, champs cachés, données sensibles, transport ou scripts)."
        )
    elif score >= 25 or len(red_flags) >= 1:
        suspicion_status = "suspicious"
        verdict_level = "high" if score >= 55 else "moderate"
        rf_names = ", ".join(dict.fromkeys(rf["category"].replace("_", " ") for rf in red_flags[:3]))
        verdict_title = (
            f"Suspicious Form ({rf_names})" if rf_names and en
            else f"Formulaire suspect ({rf_names})" if rf_names
            else ("Improvable Form — Moderate Caution" if en else "Formulaire suspect / perfectible — Prudence requise")
        )
        verdict_summary = (
            "Red flags or excessive data collection were detected in this form. Review the flagged signals carefully before submitting."
            if en
            else "Des signaux d'alerte ou une collecte excessive ont été relevés dans ce formulaire. Vérifiez les anomalies avant validation."
        )
    else:
        suspicion_status = "not_suspicious"
        verdict_level = "low"
        verdict_title = "Not Suspicious — Clean & Proportionate Form" if en else "Non suspect — Formulaire sobre et sûr"
        verdict_summary = (
            "Clean HTTPS form structure proportionate to its context with zero red flags."
            if en
            else "Formulaire HTTPS propre et proportionné sans aucun signal rouge détecté."
        )

    recs: list[str] = []
    rf_cats = {rf["category"] for rf in red_flags}
    if "social_engineering" in rf_cats:
        recs.append(
            "Do not act under urgency threats or generic warnings: verify independently via the organization's official website."
            if en
            else "N'agissez pas sous la pression de menaces d'urgence ou de formules génériques : vérifiez sur le site officiel."
        )
    if "sensitive_data_overcollection" in rf_cats:
        recs.append(
            "Never enter Card Number, CVV, PIN, and National ID together on an unverified form."
            if en
            else "Ne saisissez jamais Numéro de carte, CVV, PIN et CIN ensemble dans un formulaire non vérifié."
        )
    if "credential_harvesting" in rf_cats:
        recs.append(
            "Credential harvesting alert: legitimate sites never ask for your account password, email password, security answer, and OTP at once."
            if en
            else "Alerte récolte d'identifiants : aucun service légitime ne demande simultanément mot de passe, mot de passe e-mail, réponse secrète et OTP."
        )
    if "hidden_fields" in rf_cats:
        recs.append(
            "Hidden tracking/spoof inputs or disabled autofill (`autocomplete='off'`) detected: do not submit personal data."
            if en
            else "Champs cachés suspects ou blocage de saisie automatique (`autocomplete='off'`) détectés : n'envoyez rien."
        )
    if "domain_transport_mismatch" in rf_cats or not https_ok:
        recs.append(
            "Form submits over unencrypted HTTP or to an unrelated/lookalike domain: close this page immediately."
            if en
            else "Le formulaire soumet vers HTTP non chiffré ou vers un domaine tiers/sosie : fermez cette page."
        )
    if "script_behavior" in rf_cats:
        recs.append(
            "Malicious script behavior detected (paste/right-click blocking or form action rewriting on submit): abort submission."
            if en
            else "Comportement JavaScript suspect (blocage copier-coller/clic droit ou modification de l'action à l'envoi) : annulez la saisie."
        )
    if unnecessary:
        optional_unnec = [f["label"] or f["name"] for f in unnecessary if not f["required"] and f.get("type") != "checkbox"]
        req_unnec = [f["label"] or f["name"] for f in unnecessary if f["required"] and f.get("type") != "checkbox"]
        if optional_unnec:
            recs.append(
                f"Leave unnecessary optional fields blank: {', '.join(optional_unnec)}."
                if en
                else f"Laissez vides les champs facultatifs superflus : {', '.join(optional_unnec)}."
            )
        if req_unnec:
            recs.append(
                f"Excessive required fields ({', '.join(req_unnec)}): confirm if this service is strictly necessary."
                if en
                else f"Champs obligatoires excessifs ({', '.join(req_unnec)}) : vérifiez si ce service est vraiment indispensable."
            )
    if dark_patterns or any(f.get("type") == "checkbox" and not f.get("necessary", True) for f in fields):
        recs.append(
            "Uncheck marketing or partner boxes before submitting."
            if en
            else "Décochez les cases marketing ou partenaires avant de soumettre le formulaire."
        )
    if correlations and (red_flags or unnecessary):
        recs.append(
            "Some requested attributes already appear in known public exposures: limit sharing."
            if en
            else "Certaines informations demandées figurent déjà dans des expositions publiques connues : limitez leur diffusion."
        )
    if not policy_links and html.strip() and (red_flags or unnecessary or dark_patterns):
        recs.append(
            "No privacy policy link found: check how the site handles your data before submitting."
            if en
            else "Aucune politique de confidentialité liée : vérifiez comment le site gère vos données avant de valider."
        )
    if not recs:
        recs.append(
            "No red flags detected: clean HTTPS form proportionate to its context."
            if en
            else "Aucun signal rouge détecté : formulaire HTTPS propre et proportionné."
        )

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
        "red_flags": red_flags,
        "suspicion_status": suspicion_status,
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
    fields_override = body.fields_from_extension
    safe_lang = "en" if str(body.language).lower().startswith("en") else "fr"
    ocr_extracted = ""
    sec_headers: dict[str, str] = {}
    redirects = 0
    if body.image_base64 and body.image_base64.strip() and not html_to_parse.strip() and fields_override is None:
        try:
            ocr_extracted = await asyncio.to_thread(extract_text_from_image_base64, body.image_base64)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if ocr_extracted.strip():
            fields_override = _ocr_text_to_synthetic_fields(ocr_extracted)
    if body.url and not html_to_parse.strip() and fields_override is None:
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

    if not html_to_parse.strip() and fields_override is None:
        raise HTTPException(
            status_code=400,
            detail="Provide 'html', 'url', a readable form screenshot, or 'fields_from_extension'"
            if safe_lang == "en"
            else "Fournissez du HTML, une URL ou une capture d'écran lisible de formulaire.",
        )

    resolved_purpose = (body.purpose or "").strip()
    if not resolved_purpose or resolved_purpose.lower() == "auto":
        resolved_purpose = _infer_form_purpose(body.url, html_to_parse, ocr_extracted)

    result = analyze_form_structure(
        html=html_to_parse,
        url=body.url,
        purpose=resolved_purpose,
        language=safe_lang,
        fields_override=fields_override,
        visible_text_override=ocr_extracted,
        sec_headers=sec_headers,
        redirects_count=redirects,
    )

    visible_text = ocr_extracted[:600] if ocr_extracted else ""
    if html_to_parse.strip():
        visible_text = BeautifulSoup(html_to_parse, "html.parser").get_text(" ", strip=True)[:600]
    result = await asyncio.to_thread(evaluate_form_with_ai, result, visible_text, safe_lang)
    if ocr_extracted:
        result["extracted_text"] = ocr_extracted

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
