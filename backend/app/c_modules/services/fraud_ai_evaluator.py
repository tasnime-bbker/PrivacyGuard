"""Multi-Channel Hybrid Fraud Analyzer & User Protection Engine.

Covers Email (.eml / .msg / HTML / raw / OCR screenshot), SMS / Messaging,
and URL / Form links with:
- Full MIME header & HTML anchor forensics (From display-name spoofing, Reply-To/Return-Path
  mismatch, SPF/DKIM/DMARC failures, hidden href mismatches, dangerous attachments).
- Real sender extraction & live DNS verification (MX / SPF / DMARC via dnspython) across raw
  emails and OCR screenshots (with resilience for minor OCR TLD artifacts like .i0 -> .io).
- Zero-click URL inspection & automatic link defanging (`hxxps://...[.]...`).
- Full EN / FR bilingual output (`language="fr" | "en"`) without false-positive
  "do not click" warnings on verified benign/transactional messages.
"""
from __future__ import annotations

import email
import re
import uuid
from email.policy import default as email_policy
from email.utils import parseaddr
from typing import Any
from urllib.parse import urlparse

import dns.resolver
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.c_modules.core.config import settings
from app.c_modules.services.ollama_helper import pick_installed_ollama_model

OFFICIAL_BRAND_DOMAINS: dict[str, list[str]] = {
    "poste.tn": ["poste tunisienne", "la poste", "rapidpost", "rapid-post"],
    "biat.com.tn": ["biat"],
    "stb.com.tn": ["stb"],
    "attijaribank.com.tn": ["attijari", "attijari bank"],
    "bna.tn": ["bna bank", "banque nationale agricole"],
    "amenbank.com.tn": ["amen bank"],
    "d17.tn": ["d17"],
    "flouci.com": ["flouci"],
    "cnss.tn": ["cnss", "cnrps"],
    "finances.gov.tn": ["impots", "impôts", "finances", "recette des finances", "amende radar"],
    "steg.com.tn": ["steg"],
    "sonede.com.tn": ["sonede"],
    "tunisietelecom.tn": ["tunisie telecom", "tunisie télécom"],
    "ooredoo.tn": ["ooredoo"],
    "orange.tn": ["orange tunisie"],
    "dhl.com": ["dhl"],
    "aramex.com": ["aramex"],
    "paypal.com": ["paypal"],
    "microsoft.com": ["microsoft", "office 365", "outlook", "onedrive"],
    "google.com": ["google", "gmail", "google drive"],
    "apple.com": ["apple", "icloud"],
    "meta.com": ["facebook", "instagram", "meta", "whatsapp"],
    "netflix.com": ["netflix"],
    "amazon.com": ["amazon"],
    "supabase.io": ["supabase", "supabase auth"],
    "supabase.com": ["supabase"],
    "github.com": ["github"],
    "linkedin.com": ["linkedin"],
    "stripe.com": ["stripe"],
    "vercel.com": ["vercel"],
    "cloudflare.com": ["cloudflare"],
    "openai.com": ["openai", "chatgpt"],
    "anthropic.com": ["anthropic", "claude"],
    "notion.so": ["notion"],
}

URL_SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "cutt.ly",
    "is.gd",
    "rb.gy",
    "ow.ly",
    "shorturl.at",
    "rebrand.ly",
    "tiny.cc",
    "lnkd.in",
    "v.gd",
}

SUSPICIOUS_TLDS = (
    ".xyz",
    ".top",
    ".tk",
    ".click",
    ".loan",
    ".buzz",
    ".cfd",
    ".icu",
    ".vip",
    ".shop",
    ".cc",
    ".gq",
    ".ml",
    ".ga",
    ".work",
    ".rest",
)

DANGEROUS_ATTACHMENT_EXTS = (
    ".exe",
    ".scr",
    ".bat",
    ".cmd",
    ".ps1",
    ".vbs",
    ".js",
    ".jse",
    ".wsf",
    ".hta",
    ".iso",
    ".img",
    ".lnk",
    ".html",
    ".htm",
    ".svg",
    ".xlsm",
    ".docm",
    ".pptm",
    ".zip",
    ".rar",
    ".7z",
)

BRAND_KEYWORDS = (
    "poste",
    "p0ste",
    "rapidpost",
    "biat",
    "b1at",
    "attijari",
    "stb",
    "bna",
    "amen",
    "d17",
    "flouci",
    "cnss",
    "steg",
    "sonede",
    "ooredoo",
    "tunisietelecom",
    "dhl",
    "aramex",
    "paypal",
    "paypa1",
    "micr0soft",
    "microsoft",
    "g00gle",
    "google",
    "icloud",
    "app1e",
    "facebook",
    "instagram",
    "whatsapp",
    "netflix",
    "supabase",
    "github",
)

FRAUD_TYPE_META: dict[str, dict[str, Any]] = {
    "bank_otp_fraud": {
        "label_fr": "Phishing bancaire / Vol de code OTP ou carte",
        "label_en": "Banking Phishing / OTP or Card Theft",
        "lesson_id": "lesson-phishing-02",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "delivery_scam": {
        "label_fr": "Arnaque colis / Frais de douane (Smishing)",
        "label_en": "Delivery / Customs Fee Scam (Smishing)",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "gov_tax_scam": {
        "label_fr": "Faux avis administratif / Fiscal / CNSS / Facture",
        "label_en": "Fake Government / Tax / Social Security Notice",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "ceo_bec_fraud": {
        "label_fr": "Fraude au président / Usurpation interne (BEC) & RIB",
        "label_en": "CEO / Business Email Compromise (BEC) & Wire Fraud",
        "lesson_id": "lesson-phishing-02",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "tech_account_takeover": {
        "label_fr": "Hameçonnage compte Cloud / Réseau social / Faux support",
        "label_en": "Cloud / Social Account Takeover & Fake Support",
        "lesson_id": "lesson-passwords-02",
        "recipients": ["rec-tuncert", "rec-meta", "rec-google"],
    },
    "marketplace_payment_scam": {
        "label_fr": "Arnaque paiement D17 / Flouci / QR Code ou Petite annonce",
        "label_en": "Payment / QR Code / Marketplace Scam (D17 / Flouci)",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "job_crypto_scam": {
        "label_fr": "Fausse offre d'emploi / Bourse / Gain ou Crypto-arnaque",
        "label_en": "Fake Job Offer / Prize / Crypto Advance-Fee Scam",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "sextortion_blackmail": {
        "label_fr": "Chantage / Extorsion / Menace en ligne",
        "label_en": "Online Blackmail / Extortion / Harassment",
        "lesson_id": "lesson-reports-01",
        "recipients": ["rec-inpdp", "rec-tuncert", "rec-meta"],
    },
    "generic_phishing": {
        "label_fr": "Tentative d'hameçonnage ou d'ingénierie sociale",
        "label_en": "Phishing or Social Engineering Attempt",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "benign": {
        "label_fr": "Aucun indicateur de fraude — Message sûr / authentifié",
        "label_en": "No Fraud Indicators — Verified / Safe Message",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert"],
    },
}

_URL_FLAG_LABELS = {
    "http_non_chiffre": ("HTTP non chiffré", "Unencrypted HTTP"),
    "lien_raccourci_opaque": ("Lien raccourci masquant la destination", "URL shortener hiding destination"),
    "adresse_ip_brute": ("Adresse IP directe au lieu d'un nom de domaine", "Raw IP address instead of domain name"),
    "tromperie_arobase_userinfo": ("Astuce '@' dans l'URL", "Deceptive '@' userinfo trick in URL"),
    "tld_a_risque": ("Extension de domaine à risque fréquent d'abus", "High-abuse TLD"),
    "homoglyphe_ou_punycode": ("Domaine punycode ou caractères sosies (homoglyphes)", "Punycode or lookalike homoglyph domain"),
    "typosquat_marque_dans_domaine": ("Usurpation de marque connue dans le domaine", "Brand lookalike / typosquatting in domain"),
    "chemin_collecte_sensible": ("Chemin sensible de connexion/paiement sur domaine non officiel", "Sensitive login/payment path on unofficial domain"),
}

_OCR_TLD_NORMALIZATIONS: tuple[tuple[str, str], ...] = (
    (".i0", ".io"),
    (".c0m", ".com"),
    (".0rg", ".org"),
    (".c0", ".co"),
)


def _L(fr: str, en: str, lang: str) -> str:
    return en if lang == "en" else fr


class _AiFraudAssessment(BaseModel):
    fraud_category: str = Field(default="generic_phishing")
    additional_risk_points: int = Field(default=0, ge=0, le=30)
    is_likely_fraud: bool = Field(default=False)
    reasoning: str = Field(default="")
    protective_tip: str = Field(default="")


def _mask_sensitive_for_ai(text: str) -> str:
    """Mask personal emails, phones, cards, and IDs before passing to local Ollama."""
    masked = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z0-9]{2,}\b", "<EMAIL>", text)
    masked = re.sub(r"(?:\+?216[\s.\-]?\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}|\b\d{8}\b)", "<PHONE>", masked)
    masked = re.sub(r"\b(?:\d[ \-]?){13,19}\b", "<CARD_OR_ID>", masked)
    return masked[:1400]


def _defang_url(url: str) -> str:
    """Neutralize a URL for display so it cannot be accidentally clicked or previewed."""
    clean = re.sub(r"^https://", "hxxps://", url, flags=re.IGNORECASE)
    clean = re.sub(r"^http://", "hxxp://", clean, flags=re.IGNORECASE)
    parts = clean.split("/", 3)
    if len(parts) >= 3:
        parts[2] = parts[2].replace(".", "[.]")
        return "/".join(parts)
    return clean.replace(".", "[.]")


def _host_matches_official(host: str, official_domain: str) -> bool:
    h = host.lower().strip(".")
    o = official_domain.lower().strip(".")
    return h == o or h.endswith(f".{o}")


def _is_domain_valid_for_brand_keyword(host: str, kw: str) -> bool:
    """Return True if host belongs to ANY official domain associated with keyword `kw`."""
    if not host:
        return False
    return any(
        _host_matches_official(host, dom)
        for dom, aliases in OFFICIAL_BRAND_DOMAINS.items()
        if kw in aliases
    )


def _root_domain(host: str) -> str:
    parts = [p for p in host.lower().strip(".").split(".") if p]
    if len(parts) >= 3 and parts[-1] == "tn" and parts[-2] in ("com", "gov", "nat", "org", "edu", "net"):
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host.lower().strip(".")


def _dns_query_records(qname: str, rtype: str) -> list[str]:
    try:
        resolver = dns.resolver.Resolver(configure=True)
        resolver.timeout = 1.5
        resolver.lifetime = 2.0
        answers = resolver.resolve(qname, rtype)
        return [str(rdata).strip() for rdata in answers]
    except Exception:
        return []


def _check_domain_dns_posture(domain: str) -> tuple[str, bool, bool, bool, bool]:
    """Return (resolved_domain, mx_valid, spf_present, dmarc_present, ocr_normalized)."""
    if not domain or "." not in domain:
        return domain, False, False, False, False

    candidates = [(domain.lower().strip("."), False)]
    for bad_tld, good_tld in _OCR_TLD_NORMALIZATIONS:
        if domain.lower().endswith(bad_tld):
            candidates.append((domain.lower()[: -len(bad_tld)] + good_tld, True))

    for cand, was_norm in candidates:
        root = _root_domain(cand)
        mx_hits = _dns_query_records(cand, "MX") or (_dns_query_records(root, "MX") if root != cand else [])
        txt_cand = _dns_query_records(cand, "TXT")
        txt_root = _dns_query_records(root, "TXT") if root != cand else []
        dmarc_hits = _dns_query_records(f"_dmarc.{root}", "TXT") or _dns_query_records(f"_dmarc.{cand}", "TXT")

        spf_present = any("v=spf1" in t.lower() for t in (*txt_cand, *txt_root))
        dmarc_present = any("v=dmarc1" in t.lower() for t in dmarc_hits)
        mx_valid = bool(mx_hits)
        if mx_valid or spf_present or dmarc_present:
            return cand, mx_valid, spf_present, dmarc_present, was_norm

    return candidates[-1][0] if len(candidates) > 1 else domain.lower(), False, False, False, len(candidates) > 1


def _extract_sender_from_text_or_headers(content: str, forensics: dict[str, Any] | None) -> tuple[str, str, str]:
    """Extract (display_name, email_address, domain) from headers OR screenshot/body text."""
    if forensics and forensics.get("from_email"):
        return (
            str(forensics.get("from_display") or ""),
            str(forensics.get("from_email") or "").lower(),
            str(forensics.get("from_domain") or "").lower(),
        )

    # Pattern 1: "Supabase Auth <noreply@mail.app.supabase.io>"
    m_angle = re.search(r"([A-Za-z0-9À-ÿ][A-Za-z0-9À-ÿ ._\-]{1,45})<\s*([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z0-9]{2,})\s*>", content)
    if m_angle:
        disp = m_angle.group(1).strip()
        addr = m_angle.group(2).strip().lower()
        return disp, addr, addr.split("@")[-1]

    # Pattern 2: "From: ..." or standalone sender email
    m_email = re.search(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z0-9]{2,})\b", content)
    if m_email:
        addr = m_email.group(1).strip().lower()
        return "", addr, addr.split("@")[-1]

    return "", "", ""


def _verify_sender_authenticity(
    content: str,
    forensics: dict[str, Any] | None,
    lang: str,
) -> dict[str, Any] | None:
    """Verify extracted sender email/domain using DNS MX/SPF/DMARC & official registries."""
    display, email_addr, raw_domain = _extract_sender_from_text_or_headers(content, forensics)
    if not email_addr or not raw_domain:
        return None

    resolved_dom, mx_valid, spf_present, dmarc_present, ocr_norm = _check_domain_dns_posture(raw_domain)
    matched_official = ""
    for official in OFFICIAL_BRAND_DOMAINS:
        if _host_matches_official(resolved_dom, official) or _host_matches_official(raw_domain, official):
            matched_official = official
            break

    is_official = bool(matched_official)
    disp_low = display.lower()
    display_spoofing = bool(forensics and forensics.get("display_name_spoofing"))
    if not display_spoofing and display and resolved_dom:
        for official, aliases in OFFICIAL_BRAND_DOMAINS.items():
            for a in aliases:
                if a in disp_low and not _is_domain_valid_for_brand_keyword(resolved_dom, a):
                    display_spoofing = True
                    break
            if display_spoofing:
                break

    header_auth_fail = bool(
        forensics and (forensics.get("spf") == "fail" or forensics.get("dmarc") == "fail" or forensics.get("dkim") == "fail")
    )

    if display_spoofing or header_auth_fail:
        status = "spoofed"
        summary_fr = f"Usurpation ou échec d'authentification détecté pour l'expéditeur « {email_addr} »."
        summary_en = f"Sender spoofing or authentication failure detected for '{email_addr}'."
    elif is_official and (mx_valid or spf_present or dmarc_present):
        status = "verified_official"
        checks = ", ".join(k for k, v in (("MX", mx_valid), ("SPF", spf_present), ("DMARC", dmarc_present)) if v)
        summary_fr = f"Expéditeur officiel vérifié ({resolved_dom}) — DNS authentifié ({checks})."
        summary_en = f"Verified official sender ({resolved_dom}) — DNS checks passed ({checks})."
    elif is_official:
        status = "verified_official"
        summary_fr = f"Domaine officiel reconnu ({resolved_dom})."
        summary_en = f"Recognized official domain ({resolved_dom})."
    elif mx_valid and (spf_present or dmarc_present):
        status = "authenticated_domain"
        checks = ", ".join(k for k, v in (("MX", mx_valid), ("SPF", spf_present), ("DMARC", dmarc_present)) if v)
        summary_fr = f"Domaine configuré avec enregistrements mail valides ({resolved_dom} : {checks})."
        summary_en = f"Domain has valid mail DNS configuration ({resolved_dom}: {checks})."
    else:
        status = "unverified"
        summary_fr = f"Expéditeur non vérifié ({resolved_dom}) : aucun enregistrement MX/SPF/DMARC valide trouvé."
        summary_en = f"Unverified sender domain ({resolved_dom}): no valid MX/SPF/DMARC records found."

    if ocr_norm:
        email_addr_display = email_addr.rsplit("@", 1)[0] + "@" + resolved_dom
    else:
        email_addr_display = email_addr

    return {
        "sender_email": email_addr_display,
        "sender_domain": resolved_dom,
        "display_name": display,
        "is_official_brand": is_official,
        "matched_official_domain": matched_official,
        "display_name_spoofing": display_spoofing,
        "mx_valid": mx_valid,
        "spf_present": spf_present,
        "dmarc_present": dmarc_present,
        "status": status,
        "summary": summary_en if lang == "en" else summary_fr,
    }


def _extract_email_forensics(content: str, input_kind: str, lang: str) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Parse raw .eml/.msg MIME headers, HTML anchors, and attachments safely."""
    looks_like_mime = input_kind in ("eml", "msg") or bool(
        re.search(r"^(?:From|Subject|Reply-To|Return-Path|Authentication-Results|MIME-Version):", content, re.M | re.I)
    )
    if not looks_like_mime:
        return None, content, []

    msg = email.message_from_string(content, policy=email_policy)
    from_hdr = str(msg.get("From", "") or "")
    reply_to_hdr = str(msg.get("Reply-To", "") or "")
    return_path_hdr = str(msg.get("Return-Path", "") or "")
    subject_hdr = str(msg.get("Subject", "") or "")
    auth_res = str(msg.get("Authentication-Results", "") or "").lower()

    from_display, from_email = parseaddr(from_hdr)
    _, reply_email = parseaddr(reply_to_hdr)
    _, return_email = parseaddr(return_path_hdr)

    from_domain = from_email.split("@")[-1].lower().strip() if "@" in from_email else ""
    reply_domain = reply_email.split("@")[-1].lower().strip() if "@" in reply_email else ""
    return_domain = return_email.split("@")[-1].lower().strip() if "@" in return_email else ""

    display_lower = from_display.lower()
    display_name_spoofing = False
    if from_display and from_domain:
        for official, aliases in OFFICIAL_BRAND_DOMAINS.items():
            for a in aliases:
                if a in display_lower and not _is_domain_valid_for_brand_keyword(from_domain, a):
                    display_name_spoofing = True
                    break
            if display_name_spoofing:
                break

    text_chunks: list[str] = [subject_hdr]
    html_links: list[str] = []
    mismatched_anchors: list[str] = []
    dangerous_attachments: list[str] = []

    def _scan_html(html_str: str) -> None:
        soup = BeautifulSoup(html_str, "html.parser")
        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            visible = a.get_text(" ", strip=True)
            if href.startswith(("http://", "https://")):
                html_links.append(href)
            if visible.startswith(("http://", "https://")) and href.startswith(("http://", "https://")):
                vh = (urlparse(visible).hostname or "").lower()
                hh = (urlparse(href).hostname or "").lower()
                if vh and hh and vh != hh:
                    mismatched_anchors.append(
                        _L(
                            f"Texte « {_defang_url(visible)} » pointe vers « {_defang_url(href)} »",
                            f"Visible text '{_defang_url(visible)}' points to '{_defang_url(href)}'",
                            lang,
                        )
                    )
        text_chunks.append(soup.get_text(" ", strip=True))

    if msg.is_multipart():
        for part in msg.walk():
            cdisp = str(part.get_content_disposition() or "").lower()
            filename = part.get_filename()
            if filename:
                low_fn = filename.lower()
                if low_fn.endswith(DANGEROUS_ATTACHMENT_EXTS) or (
                    len(re.findall(r"\.[a-z0-9]{2,4}", low_fn)) >= 2
                    and low_fn.endswith((".exe", ".js", ".html", ".zip", ".scr"))
                ):
                    dangerous_attachments.append(filename)
                continue
            if "attachment" in cdisp:
                continue
            ctype = part.get_content_type()
            try:
                payload_str = part.get_content() if hasattr(part, "get_content") else part.get_payload(decode=True).decode("utf-8", errors="ignore")
            except Exception:
                payload_str = str(part.get_payload() or "")
            if not isinstance(payload_str, str):
                continue
            if ctype == "text/html":
                _scan_html(payload_str)
            elif ctype == "text/plain":
                text_chunks.append(payload_str)
    else:
        try:
            body_str = msg.get_content() if hasattr(msg, "get_content") else str(msg.get_payload() or "")
        except Exception:
            body_str = content
        if "<a " in str(body_str).lower() or "<html" in str(body_str).lower():
            _scan_html(str(body_str))
        else:
            text_chunks.append(str(body_str))

    spf = "fail" if ("spf=fail" in auth_res or "spf=softfail" in auth_res) else ("pass" if "spf=pass" in auth_res else "unknown")
    dkim = "fail" if "dkim=fail" in auth_res else ("pass" if "dkim=pass" in auth_res else "unknown")
    dmarc = "fail" if "dmarc=fail" in auth_res else ("pass" if "dmarc=pass" in auth_res else "unknown")

    forensics = {
        "has_headers": bool(from_hdr or reply_to_hdr or return_path_hdr or auth_res or subject_hdr),
        "subject_header": subject_hdr,
        "from_header": from_hdr,
        "from_display": from_display,
        "from_email": from_email,
        "from_domain": from_domain,
        "display_name_spoofing": display_name_spoofing,
        "reply_to": reply_to_hdr,
        "reply_to_mismatch": bool(reply_domain and from_domain and reply_domain != from_domain),
        "return_path": return_path_hdr,
        "return_path_mismatch": bool(return_domain and from_domain and return_domain != from_domain),
        "spf": spf,
        "dkim": dkim,
        "dmarc": dmarc,
        "mismatched_anchors": mismatched_anchors[:5],
        "dangerous_attachments": dangerous_attachments[:5],
    }
    combined = "\n".join(c for c in text_chunks if c).strip() or content
    return forensics, combined, html_links


def _inspect_urls(text: str, extra_urls: list[str] | None, lang: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw_urls = re.findall(r"https?://[^\s<>\"')\]]+", text, flags=re.IGNORECASE)
    shortener_hits = re.findall(
        r"\b(?:bit\.ly|tinyurl\.com|t\.co|cutt\.ly|is\.gd|rb\.gy|rebrand\.ly)/[A-Za-z0-9_\-]+",
        text,
        flags=re.IGNORECASE,
    )
    all_urls: list[str] = []
    seen: set[str] = set()
    for u in [*raw_urls, *(extra_urls or []), *[f"https://{s}" for s in shortener_hits]]:
        cleaned = u.rstrip(".,;:!?")
        if cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            all_urls.append(cleaned)

    extracted: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []

    for u in all_urls[:12]:
        parsed = urlparse(u)
        host = (parsed.hostname or "").lower()
        path_q = f"{parsed.path or ''} {parsed.query or ''}".lower()
        flags: list[str] = []
        flag_labels: list[str] = []
        pts = 0

        def _flag(code: str, p: int) -> None:
            nonlocal pts
            flags.append(code)
            fr_l, en_l = _URL_FLAG_LABELS.get(code, (code, code))
            flag_labels.append(en_l if lang == "en" else fr_l)
            pts += p

        if parsed.scheme != "https":
            _flag("http_non_chiffre", 15)
        if host in URL_SHORTENERS:
            _flag("lien_raccourci_opaque", 20)
        if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", host):
            _flag("adresse_ip_brute", 30)
        if "@" in (parsed.netloc or ""):
            _flag("tromperie_arobase_userinfo", 30)
        if host.endswith(SUSPICIOUS_TLDS):
            _flag("tld_a_risque", 20)
        if "xn--" in host or re.search(r"[a-z]0[a-z]|[a-z]1[a-z]", host):
            _flag("homoglyphe_ou_punycode", 25)
        if parsed.port and parsed.port not in (80, 443):
            flags.append(f"port_{parsed.port}")
            flag_labels.append(_L(f"Port inhabituel ({parsed.port})", f"Unusual port ({parsed.port})", lang))
            pts += 15

        is_official = any(_host_matches_official(host, dom) for dom in OFFICIAL_BRAND_DOMAINS)
        if not is_official and any(kw in host for kw in BRAND_KEYWORDS):
            _flag("typosquat_marque_dans_domaine", 30)
        if not is_official and any(k in path_q for k in ("login", "verify", "verif", "otp", "kyc", "pay", "card", "rib", "secure", "d17")):
            _flag("chemin_collecte_sensible", 12)

        pts = min(45, pts)
        url_risk = "critical" if pts >= 35 else ("high" if pts >= 20 else ("moderate" if pts >= 10 else "low"))
        defanged = _defang_url(u)
        extracted.append({
            "defanged": defanged,
            "original_host": host,
            "scheme": parsed.scheme,
            "risk_level": url_risk,
            "flags": flag_labels,
        })
        if flags:
            signals.append({
                "type": "url",
                "detail": _L(f"Lien suspect ({defanged}) : {', '.join(flag_labels)}", f"Suspicious link ({defanged}): {', '.join(flag_labels)}", lang),
                "points": pts,
            })

    return extracted, signals


def _classify_fraud_family(lower: str, email_forensics: dict[str, Any] | None) -> str:
    if any(k in lower for k in ("webcam", "vidéo intime", "video intime", "enregistré", "sextorsion", "prouvé vos habitudes", "diffuser à vos contacts", "bitcoin", "btc", "rançon", "ransom")):
        return "sextortion_blackmail"
    if any(k in lower for k in ("d17", "flouci", "mandat", "tayara", "marketplace", "acheteur", "scanner ce qr", "recevoir le paiement", "confirmer la réception")):
        return "marketplace_payment_scam"
    if any(k in lower for k in ("virement urgent", "cartes cadeaux", "carte cadeau", "google play", "recharge", "nouveau rib", "ne m'appelez pas", "en réunion", "directeur", "pdg", "fournisseur", "wire transfer", "gift card")):
        return "ceo_bec_fraud"
    if any(k in lower for k in ("colis", "douane", "livraison", "rapidpost", "dhl", "aramex", "poste tunisienne", "relais", "parcel", "customs")):
        return "delivery_scam"
    if any(k in lower for k in ("cnss", "cnrps", "impôt", "impot", "fisc", "finances", "remboursement fiscal", "amende", "radar", "steg", "sonede", "tax refund")):
        return "gov_tax_scam"
    if any(k in lower for k in ("otp", "3d secure", "carte bancaire", "cb", "iban", "rib", "biat", "stb", "attijari", "bna", "amen bank", "compte bloqué", "compte suspendu", "card suspended")) and not any(k in lower for k in ("facebook", "instagram", "icloud", "boîte mail", "stockage")):
        return "bank_otp_fraud"
    if any(k in lower for k in ("facebook", "instagram", "whatsapp", "icloud", "microsoft", "gmail", "droits d'auteur", "copyright", "boîte de réception", "stockage plein", "quota", "supprimé définitivement")):
        return "tech_account_takeover"
    if any(k in lower for k in ("tâche rémunérée", "salaire par jour", "emploi à distance", "bourse d'étude", "crypto", "gain garanti", "félicitations vous avez gagné", "loterie", "trading", "you won", "guaranteed profit")):
        return "job_crypto_scam"
    if email_forensics and (email_forensics.get("dangerous_attachments") or email_forensics.get("mismatched_anchors")):
        return "generic_phishing"
    return "generic_phishing"


def _build_protection_guidance(
    fraud_type: str,
    has_urls: bool,
    has_attachments: bool,
    sender_trust: dict[str, Any] | None,
    lang: str,
) -> tuple[list[str], dict[str, list[str]]]:
    actions_fr: dict[str, list[str]] = {
        "bank_otp_fraud": [
            "Ne communiquez jamais de code OTP / SMS ni les 16 chiffres ou CVV de votre carte.",
            "Fermez le message et appelez uniquement le numéro inscrit au dos de votre carte bancaire.",
            "Ouvrez l'application officielle de votre banque en la saisissant vous-même (jamais via un lien reçu).",
        ],
        "delivery_scam": [
            "Ne payez aucun frais de douane ou de relivraison de quelques dinars via un lien SMS/email.",
            "Vérifiez votre suivi directement sur le site officiel (poste.tn, dhl.com, aramex.com) avec votre numéro de colis.",
        ],
        "gov_tax_scam": [
            "Les administrations (CNSS, Finances, STEG, SONEDE) ne réclament jamais un RIB ou paiement par SMS raccourci sous 24h.",
            "Consultez votre dossier uniquement sur le portail officiel `.gov.tn` ou `.nat.tn`.",
        ],
        "ceo_bec_fraud": [
            "Effectuez un contre-appel vocal sur le numéro habituel déjà enregistré avant tout virement, changement de RIB ou achat de cartes cadeaux.",
            "Signalez immédiatement l'usurpation au service informatique / sécurité de votre organisation.",
        ],
        "tech_account_takeover": [
            "Ne saisissez pas vos identifiants : vérifiez les alertes directement dans les Paramètres > Sécurité de votre application officielle.",
            "Activez la double authentification par application (TOTP) ou clé d'accès (Passkey).",
        ],
        "marketplace_payment_scam": [
            "On ne vous demande jamais de saisir votre code PIN/OTP ni de scanner un QR code pour RECEVOIR de l'argent (D17 / Flouci).",
            "Refusez toute validation via lien externe envoyé par messagerie.",
        ],
        "job_crypto_scam": [
            "Ne versez aucun « frais de dossier », dépôt crypto ou avance avant d'être payé.",
            "Vérifiez l'existence légale de l'organisme recruteur avant de transmettre copie de CIN ou RIB.",
        ],
        "sextortion_blackmail": [
            "Ne payez aucune rançon (payer entraîne presque toujours de nouvelles demandes).",
            "Conservez les captures et l'identifiant du compte maître chanteur sans effacer les preuves avant signalement.",
            "Passez vos profils sociaux en mode privé et signalez le contenu à l'INPDP / plateforme / TunCERT.",
        ],
        "generic_phishing": [
            "Ne cliquez sur aucun lien et n'ouvrez aucune pièce jointe issue de ce message.",
            "Vérifiez manuellement l'expéditeur via le site ou le numéro officiel connu.",
        ],
    }
    actions_en: dict[str, list[str]] = {
        "bank_otp_fraud": [
            "Never share any OTP / SMS verification code, 16-digit card number, or CVV.",
            "Close this message and call only the phone number printed on the back of your bank card.",
            "Open your official banking app or website directly instead of using links in messages.",
        ],
        "delivery_scam": [
            "Do not pay small customs or redelivery fees through links sent via SMS or email.",
            "Check parcel tracking directly on the official carrier site (poste.tn, dhl.com, aramex.com).",
        ],
        "gov_tax_scam": [
            "Government agencies never demand bank card details or urgent payments via shortened links within 24 hours.",
            "Review your account directly on official government portals (`.gov.tn` / `.gov`).",
        ],
        "ceo_bec_fraud": [
            "Verify via an out-of-band phone call to a previously known number before wiring funds, changing IBAN/RIB, or buying gift cards.",
            "Report this impersonation attempt immediately to your IT / security team.",
        ],
        "tech_account_takeover": [
            "Do not enter credentials on this page: check account alerts directly inside Settings > Security of the official app.",
            "Enable app-based 2FA (TOTP) or a Passkey on your account.",
        ],
        "marketplace_payment_scam": [
            "You never need to enter a PIN/OTP code or scan a QR code just to RECEIVE money.",
            "Reject any external link asking you to confirm incoming payments.",
        ],
        "job_crypto_scam": [
            "Never pay upfront 'processing fees', crypto deposits, or registration charges for a job or prize.",
            "Verify the company's legal registration before sending any ID document or bank details.",
        ],
        "sextortion_blackmail": [
            "Do not pay any ransom (paying almost always triggers further demands).",
            "Preserve screenshots, headers, and sender identifiers as evidence without deleting them.",
            "Lock down social profile privacy and report the account to authorities (INPDP / TunCERT / platform).",
        ],
        "generic_phishing": [
            "Do not click any link or open any attachment from this suspicious message.",
            "Verify the request independently using the organization's known official website or phone number.",
        ],
    }

    if fraud_type == "benign":
        verified = bool(sender_trust and sender_trust.get("status") in ("verified_official", "authenticated_domain"))
        dom = sender_trust.get("sender_domain") if sender_trust else ""
        if verified:
            recs = (
                [
                    f"Verified legitimate sender ({dom}): if you initiated this request (signup, login, or confirmation), it is safe to proceed and click the confirmation action.",
                    "Confirm quickly in your browser bar that the destination URL belongs to the official domain after clicking.",
                ]
                if lang == "en"
                else [
                    f"Expéditeur légitime vérifié ({dom}) : si vous êtes bien à l'origine de cette demande (inscription, connexion ou confirmation), vous pouvez poursuivre et cliquer sereinement.",
                    "Vérifiez simplement dans la barre d'adresse du navigateur que la destination appartient bien au domaine officiel.",
                ]
            )
        else:
            recs = (
                [
                    "No phishing, spoofing, or malware indicators were found in this content.",
                    "If you initiated this action, you may proceed normally; otherwise simply ignore or delete the message.",
                ]
                if lang == "en"
                else [
                    "Aucun indice de hameçonnage, d'usurpation ou de malveillance n'a été détecté dans ce contenu.",
                    "Si vous êtes à l'origine de cette action, vous pouvez continuer normalement ; sinon ignorez simplement le message.",
                ]
            )
    else:
        src = actions_en if lang == "en" else actions_fr
        recs = list(src.get(fraud_type, src["generic_phishing"]))
        if has_urls:
            recs.append(
                _L(
                    "Les liens suspects ont été neutralisés (`hxxp`) pour éviter tout clic accidentel.",
                    "Suspicious URLs have been displayed in defanged form (`hxxp`) to prevent accidental clicks.",
                    lang,
                )
            )
        if has_attachments:
            recs.append(
                _L(
                    "Pièce jointe potentiellement dangereuse détectée : ne la téléchargez et ne l'ouvrez en aucun cas.",
                    "Potentially dangerous attachment detected: do not download or open it under any circumstances.",
                    lang,
                )
            )

    playbooks_fr: dict[str, list[str]] = {
        "clicked_link": [
            "1. Fermez immédiatement l'onglet suspect et videz les cookies/cache si vous n'avez rien saisi.",
            "2. Ne validez aucune demande de permission (notifications, téléchargement APK/EXE, extension).",
            "3. Lancez une analyse antivirus / anti-malware locale par précaution.",
        ],
        "entered_credentials": [
            "1. Changez immédiatement le mot de passe du compte concerné (et de tout autre compte réutilisant ce mot de passe).",
            "2. Déconnectez toutes les sessions actives depuis les paramètres de sécurité du compte.",
            "3. Activez l'authentification à deux facteurs (TOTP ou Passkey) et vérifiez les règles de transfert d'e-mails.",
        ],
        "shared_otp_or_card": [
            "1. Faites IMMÉDIATEMENT opposition sur votre carte / compte (banque, D17, Flouci) via le numéro officiel.",
            "2. Surveillez vos relevés et contestez tout débit non autorisé par écrit.",
            "3. Conservez le message frauduleux et déposez un signalement assisté ci-dessous (TunCERT / autorité).",
        ],
        "opened_attachment": [
            "1. Déconnectez l'appareil du réseau (Wi-Fi / 4G) pour limiter toute exfiltration ou propagation.",
            "2. Lancez une analyse complète avec Windows Defender / votre antivirus avant de reconnecter.",
            "3. Changez vos mots de passe sensibles depuis un autre appareil sain.",
        ],
    }
    playbooks_en: dict[str, list[str]] = {
        "clicked_link": [
            "1. Close the suspicious tab immediately and clear browser cookies/cache if you entered nothing.",
            "2. Deny any browser prompts for notifications, extensions, or APK/EXE downloads.",
            "3. Run a local antivirus / anti-malware scan as a precaution.",
        ],
        "entered_credentials": [
            "1. Change the password on the affected account immediately (and any other account reusing it).",
            "2. Sign out all active sessions in your account's security settings.",
            "3. Enable app-based 2FA (TOTP or Passkey) and check email forwarding rules.",
        ],
        "shared_otp_or_card": [
            "1. Freeze or cancel your card / wallet immediately using your bank's official helpline.",
            "2. Monitor statements and dispute any unauthorized transactions in writing.",
            "3. Preserve the fraudulent message and file an assisted incident report below.",
        ],
        "opened_attachment": [
            "1. Disconnect the device from Wi-Fi / mobile data to prevent exfiltration or spreading.",
            "2. Run a full Windows Defender / antivirus scan before reconnecting.",
            "3. Rotate sensitive passwords from another clean, trusted device.",
        ],
    }
    return recs, (playbooks_en if lang == "en" else playbooks_fr)


def _run_ollama_fraud_enrichment(
    masked_text: str,
    channel: str,
    signals: list[dict[str, Any]],
    sender_trust: dict[str, Any] | None,
    lang: str,
) -> _AiFraudAssessment | None:
    model_name = pick_installed_ollama_model()
    if not model_name:
        return None
    try:
        from app.llm_gateway.passerelle import interroger_modele_valide

        trust_note = sender_trust.get("summary", "") if sender_trust else "No verified sender extracted"
        if lang == "en":
            system_prompt = (
                "You are a cybersecurity anti-fraud analyst. Evaluate whether the masked message "
                "(email, SMS, chat, or URL) is a scam/phishing or a legitimate transactional message. "
                "Keep in mind sender verification results: if the sender is an authenticated official domain "
                "and there are no deceptive links or extortion/OTP traps, return category 'benign' and additional_risk_points=0. "
                "Return JSON: fraud_category from [bank_otp_fraud, delivery_scam, gov_tax_scam, ceo_bec_fraud, "
                "tech_account_takeover, marketplace_payment_scam, job_crypto_scam, sextortion_blackmail, generic_phishing, benign], "
                "additional_risk_points (0 to 30), is_likely_fraud (bool), reasoning (1 short sentence in English), "
                "protective_tip (1 concise actionable tip in English)."
            )
            user_prompt = (
                f"Channel: {channel}\n"
                f"Sender check: {trust_note}\n"
                f"Technical signals found: {[s['detail'] for s in signals[:5]]}\n"
                f"Masked content:\n{masked_text}"
            )
        else:
            system_prompt = (
                "Tu es un analyste anti-fraude et protection citoyenne (Tunisie / RGPD / cybersécurité). "
                "Évalue si le message masqué est une fraude ou un message légitime. Si l'expéditeur officiel "
                "est vérifié via DNS et qu'il n'y a ni piège ni lien malveillant, retourne 'benign' et additional_risk_points=0. "
                "Retourne : fraud_category parmi [bank_otp_fraud, delivery_scam, gov_tax_scam, ceo_bec_fraud, "
                "tech_account_takeover, marketplace_payment_scam, job_crypto_scam, sextortion_blackmail, generic_phishing, benign], "
                "additional_risk_points (0 à 30), is_likely_fraud (bool), reasoning (1 courte phrase en français), "
                "protective_tip (1 conseil concret de protection en français)."
            )
            user_prompt = (
                f"Canal: {channel}\n"
                f"Vérification expéditeur: {trust_note}\n"
                f"Signaux techniques déjà détectés: {[s['detail'] for s in signals[:5]]}\n"
                f"Contenu masqué:\n{masked_text}"
            )
        return interroger_modele_valide(
            user_prompt,
            _AiFraudAssessment,
            systeme=system_prompt,
            modele=model_name,
            hote=settings.ollama_base_url,
            delai_s=20.0,
        )
    except Exception:
        return None


def analyze_fraud_hybrid(
    content: str,
    input_kind: str = "text",
    use_ai: bool = True,
    language: str = "fr",
) -> dict[str, Any]:
    """Perform multi-channel forensic fraud detection, sender DNS verification & localized protection."""
    lang = "en" if str(language).lower().startswith("en") else "fr"
    email_forensics, parsed_text, html_links = _extract_email_forensics(content, input_kind, lang)
    analysis_text = parsed_text or content
    lower = analysis_text.lower()

    # Determine effective channel
    channel_detected = input_kind
    if input_kind in ("email", "eml", "msg") or (email_forensics and email_forensics.get("has_headers")):
        channel_detected = "email"
    elif input_kind in ("sms", "messaging", "sms_msg"):
        channel_detected = "sms"
    elif input_kind == "url":
        channel_detected = "url"
    elif input_kind in ("text", "screenshot"):
        if any(k in lower for k in ("@mail.", "@", "boîte de réception", "inbox", "à moi", "subject:", "from:")):
            channel_detected = "email"
        elif any(k in lower for k in ("whatsapp", "wa.me/", "telegram", "t.me/", "messenger")):
            channel_detected = "messaging"
        elif analysis_text.strip().startswith(("http://", "https://")) and len(analysis_text.split()) <= 2:
            channel_detected = "url"
        else:
            channel_detected = "sms"

    sender_trust = _verify_sender_authenticity(content, email_forensics, lang)

    signals: list[dict[str, Any]] = []
    suspicious_parts: list[dict[str, str]] = []
    attack_map: dict[str, dict[str, str]] = {}
    score = 0.0

    def _add_attack(key: str, label_fr: str, label_en: str, severity: str = "high") -> None:
        order = {"critical": 3, "high": 2, "moderate": 1}
        existing = attack_map.get(key)
        if not existing or order.get(severity, 0) > order.get(existing["severity"], 0):
            attack_map[key] = {
                "key": key,
                "label": label_en if lang == "en" else label_fr,
                "severity": severity,
            }

    def _add_part(
        zone: str,
        zone_fr: str,
        zone_en: str,
        excerpt: str,
        reason_fr: str,
        reason_en: str,
        attack_type: str,
        severity: str = "high",
    ) -> None:
        if not excerpt.strip():
            return
        suspicious_parts.append({
            "zone": zone,
            "zone_label": zone_en if lang == "en" else zone_fr,
            "excerpt": excerpt.strip()[:220],
            "reason": reason_en if lang == "en" else reason_fr,
            "attack_type": attack_type,
            "severity": severity,
        })

    # 1. URLs forensics
    extracted_urls, url_signals = _inspect_urls(analysis_text, html_links, lang)
    for us in url_signals:
        score += us["points"]
        signals.append(us)
    for u in extracted_urls:
        if u["flags"]:
            _add_attack("phishing", "Phishing / Lien trompeur", "Phishing / Deceptive Link", "critical" if u["risk_level"] == "critical" else "high")
            _add_part(
                "link",
                "Lien suspect",
                "Suspicious Link",
                u["defanged"],
                f"Signaux URL : {', '.join(u['flags'])}",
                f"URL flags: {', '.join(u['flags'])}",
                "phishing",
                "critical" if u["risk_level"] == "critical" else "high",
            )

    # 2. Email header, subject & HTML forensics
    if email_forensics:
        subj = (email_forensics.get("subject_header") or "").strip()
        subj_low = subj.lower()
        if subj and any(w in subj_low for w in ("urgent", "suspendu", "bloqué", "otp", "facture", "amende", "virement", "action requise", "24h", "48h")):
            _add_attack("phishing", "Phishing / Hameçonnage", "Phishing / Spoofed Alert", "high")
            _add_part(
                "subject",
                "Objet de l'e-mail",
                "Email Subject",
                subj,
                "L'objet utilise un prétexte d'urgence ou d'alerte critique pour pousser à l'action.",
                "Subject uses artificial urgency or critical alert framing to rush you into acting.",
                "phishing",
                "high",
            )
        if email_forensics.get("display_name_spoofing"):
            score += 30
            d_fr = f"Usurpation du nom d'affichage ({email_forensics['from_display']}) avec un autre domaine ({email_forensics['from_domain']})"
            d_en = f"Display-name spoofing ({email_forensics['from_display']}) sent from mismatched domain ({email_forensics['from_domain']})"
            signals.append({"type": "header", "detail": _L(d_fr, d_en, lang), "points": 30})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "critical")
            _add_part("sender", "Adresse émetteur (From)", "Sender Address (From)", email_forensics.get("from_header", ""), d_fr, d_en, "usurpation", "critical")
        if email_forensics.get("reply_to_mismatch"):
            score += 20
            d_fr = f"Adresse Reply-To différente de l'expéditeur ({email_forensics['reply_to']})"
            d_en = f"Reply-To domain differs from sender ({email_forensics['reply_to']})"
            signals.append({"type": "header", "detail": _L(d_fr, d_en, lang), "points": 20})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "high")
            _add_part("sender", "Adresse de réponse (Reply-To)", "Reply-To Address", email_forensics.get("reply_to", ""), d_fr, d_en, "usurpation", "high")
        if email_forensics.get("return_path_mismatch"):
            score += 12
            d_fr = f"Return-Path différent du domaine expéditeur ({email_forensics['return_path']})"
            d_en = f"Return-Path domain differs from sender ({email_forensics['return_path']})"
            signals.append({"type": "header", "detail": _L(d_fr, d_en, lang), "points": 12})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "moderate")
            _add_part("sender", "En-tête Return-Path", "Return-Path Header", email_forensics.get("return_path", ""), d_fr, d_en, "usurpation", "moderate")
        if email_forensics.get("spf") == "fail" or email_forensics.get("dmarc") == "fail" or email_forensics.get("dkim") == "fail":
            score += 25
            d_fr = f"Échec d'authentification email (SPF={email_forensics['spf']}, DKIM={email_forensics['dkim']}, DMARC={email_forensics['dmarc']})"
            d_en = f"Email authentication failure (SPF={email_forensics['spf']}, DKIM={email_forensics['dkim']}, DMARC={email_forensics['dmarc']})"
            signals.append({"type": "header", "detail": _L(d_fr, d_en, lang), "points": 25})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "critical")
            _add_part(
                "sender",
                "Authentification expéditeur (SPF/DKIM/DMARC)",
                "Sender Authentication (SPF/DKIM/DMARC)",
                f"SPF={email_forensics['spf']} | DKIM={email_forensics['dkim']} | DMARC={email_forensics['dmarc']}",
                d_fr,
                d_en,
                "usurpation",
                "critical",
            )
        for mismatch in email_forensics.get("mismatched_anchors", []):
            score += 25
            signals.append({"type": "html", "detail": _L(f"Lien HTML trompeur détecté : {mismatch}", f"Deceptive HTML anchor detected: {mismatch}", lang), "points": 25})
            _add_attack("phishing", "Phishing / Lien trompeur", "Phishing / Deceptive Link", "critical")
            _add_part(
                "link",
                "Lien HTML masqué dans le corps",
                "Masked HTML Link in Body",
                mismatch,
                "Le lien affiché ne correspond pas à la destination réelle.",
                "Displayed anchor text does not match the actual target URL.",
                "phishing",
                "critical",
            )
        for att in email_forensics.get("dangerous_attachments", []):
            score += 30
            signals.append({"type": "attachment", "detail": _L(f"Pièce jointe potentiellement malveillante ({att})", f"Potentially malicious attachment ({att})", lang), "points": 30})
            _add_attack("malware", "Pièce jointe ou exécutable à risque", "Risky Attachment or Executable", "critical")
            _add_part(
                "attachment",
                "Pièce jointe",
                "Attachment",
                att,
                "Extension potentiellement exécutable ou piégée.",
                "Potentially executable or malicious file extension.",
                "malware",
                "critical",
            )

    # 2b. Sender DNS reputation check (works even for screenshot OCR & pasted email text)
    if sender_trust:
        if sender_trust["status"] == "spoofed" and not email_forensics:
            score += 30
            signals.append({"type": "sender", "detail": sender_trust["summary"], "points": 30})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "critical")
            _add_part(
                "sender",
                "Expéditeur détecté",
                "Detected Sender",
                f"{sender_trust['display_name']} <{sender_trust['sender_email']}>".strip(),
                sender_trust["summary"],
                sender_trust["summary"],
                "usurpation",
                "critical",
            )
        elif sender_trust["status"] == "unverified":
            score += 12
            signals.append({"type": "sender", "detail": sender_trust["summary"], "points": 12})
            _add_part(
                "sender",
                "Domaine expéditeur",
                "Sender Domain",
                sender_trust["sender_email"],
                "Domaine sans enregistrements MX/SPF/DMARC vérifiables.",
                "Domain lacks verifiable MX/SPF/DMARC DNS records.",
                "usurpation",
                "moderate",
            )

    # 3. Phone / SMS numbers check
    raw_phones = re.findall(r"(?:\+\d{1,3}[\s.\-]?)?(?:\d[\s.\-]?){8,13}", analysis_text)
    phone_numbers: list[dict[str, Any]] = []
    seen_phones: set[str] = set()
    for p in raw_phones:
        norm = re.sub(r"[\s.\-]", "", p)
        if len(norm) < 8 or norm in seen_phones:
            continue
        seen_phones.add(norm)
        pflags: list[str] = []
        if norm.startswith(("+", "00")) and not norm.startswith(("+216", "00216")):
            pflags.append("foreign_country_code")
        if pflags and any(a in lower for aliases in OFFICIAL_BRAND_DOMAINS.values() for a in aliases):
            score += 18
            signals.append({
                "type": "phone",
                "detail": _L(
                    f"Numéro étranger ({p.strip()}) associé à une marque ou organisme local",
                    f"Foreign phone number ({p.strip()}) associated with a local brand or authority",
                    lang,
                ),
                "points": 18,
            })
        phone_numbers.append({"number": p.strip(), "flags": pflags})

    def _find_excerpt(keywords: tuple[str, ...]) -> str:
        for line in re.split(r"[\n.!?]+", analysis_text):
            clean_line = line.strip()
            if clean_line and any(kw in clean_line.lower() for kw in keywords):
                return clean_line[:220]
        return ""

    # 4. Linguistic & social engineering patterns
    urgency_kws = ("urgent", "24h", "48h", "suspendu", "bloqué", "immédiat", "dernier rappel", "désactivé", "عاجل", "suspended", "immediately", "final notice")
    if any(w in lower for w in urgency_kws):
        score += 18
        signals.append({
            "type": "linguistic",
            "detail": _L(
                "Pression d'urgence artificielle détectée (24h / suspension / blocage)",
                "Artificial urgency pressure detected (24h / suspension / lockout)",
                lang,
            ),
            "points": 18,
        })
        _add_attack("phishing", "Phishing / Pression psychologique", "Phishing / Urgency Pressure", "moderate")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt(urgency_kws),
            "Incitation à agir dans l'urgence sous menace de blocage.",
            "Pushes immediate action under threat of suspension or lockout.",
            "phishing",
            "moderate",
        )

    is_verified_official_sender = bool(sender_trust and sender_trust["status"] == "verified_official")
    cred_kws = ("otp", "mot de passe", "carte bancaire", "cvv", "iban", "rib", "pin", "payer", "frais", "wire transfer")
    if any(w in lower for w in cred_kws) or (not is_verified_official_sender and any(w in lower for w in ("password", "tnd"))):
        score += 24
        signals.append({
            "type": "linguistic",
            "detail": _L(
                "Sollicitation sensible : code OTP, identifiant, carte bancaire ou paiement",
                "Sensitive request: OTP code, password, bank card, or upfront payment",
                lang,
            ),
            "points": 24,
        })
        _add_attack("fraude_financiere", "Fraude financière / Vol d'identifiants", "Financial Fraud / Credential Harvesting", "high")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt((*cred_kws, "password", "tnd")),
            "Demande directe de code OTP, carte bancaire, RIB ou paiement.",
            "Direct request for OTP code, card details, bank transfer, or payment.",
            "fraude_financiere",
            "high",
        )

    bec_kws = ("cartes cadeaux", "carte cadeau", "ne m'appelez pas", "en réunion", "confidentiel", "nouveau rib", "gift card", "do not call me")
    if any(w in lower for w in bec_kws):
        score += 28
        signals.append({
            "type": "social_engineering",
            "detail": _L(
                "Schéma d'usurpation interne / fraude au président (urgence + contournement d'appel)",
                "Executive / internal impersonation scheme (confidential urgency + avoiding calls)",
                lang,
            ),
            "points": 28,
        })
        _add_attack("usurpation", "Usurpation d'identité (Fraude au président)", "Identity Impersonation (BEC)", "critical")
        _add_attack("fraude_financiere", "Fraude financière / Virement", "Financial Fraud / Wire Transfer", "critical")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt(bec_kws),
            "Demande confidentielle avec contournement de vérification vocale.",
            "Confidential payment request avoiding voice verification.",
            "usurpation",
            "critical",
        )

    d17_kws = ("d17", "flouci", "scanner ce qr", "qr code", "recevoir le paiement")
    if any(w in lower for w in d17_kws) and any(w in lower for w in ("valider", "confirmer", "code", "lien", "qr")):
        score += 26
        signals.append({
            "type": "payment_trap",
            "detail": _L(
                "Piège de paiement inversé (QR code ou validation pour soi-disant recevoir de l'argent)",
                "Reverse payment trap (QR scan or approval claiming you will receive money)",
                lang,
            ),
            "points": 26,
        })
        _add_attack("fraude_financiere", "Fraude financière / Paiement D17-Flouci", "Financial Fraud / Wallet Payment Trap", "critical")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt(d17_kws),
            "Tentative de soutirer un débit ou code PIN/OTP sous prétexte de paiement entrant.",
            "Attempt to steal money or PIN/OTP under pretext of incoming payment.",
            "fraude_financiere",
            "critical",
        )

    harass_kws = ("webcam", "enregistré", "diffuser à vos contacts", "publier vos photos", "bitcoin", "btc", "rançon", "sextorsion", "harcèlement", "harcelement", "menace", "humilier", "chantage", "blackmail")
    if any(w in lower for w in harass_kws):
        score += 40
        signals.append({
            "type": "extortion",
            "detail": _L(
                "Harcèlement, menace ou tentative d'extorsion / chantage",
                "Harassment, blackmail, or extortion attempt",
                lang,
            ),
            "points": 40,
        })
        _add_attack("harcelement", "Harcèlement / Chantage / Extorsion", "Harassment / Blackmail / Extortion", "critical")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt(harass_kws),
            "Formulation de chantage, intimidation, sextorsion ou menace de diffusion.",
            "Extortion, intimidation, sextortion, or blackmail language.",
            "harcelement",
            "critical",
        )

    adv_kws = ("tâche rémunérée", "salaire par jour", "vous avez gagné", "crypto", "profit garanti", "investissement miracle", "frais de dossier", "you won", "guaranteed profit")
    if any(w in lower for w in adv_kws):
        score += 24
        signals.append({
            "type": "advance_fee",
            "detail": _L(
                "Promesse de gain rapide, faux emploi ou demande d'avance de frais",
                "Unrealistic prize/profit claim, fake job, or advance-fee demand",
                lang,
            ),
            "points": 24,
        })
        _add_attack("fraude_financiere", "Arnaque au gain / Faux emploi", "Prize / Fake Job Scam", "high")
        _add_part(
            "body",
            "Corps du message",
            "Message Body",
            _find_excerpt(adv_kws),
            "Promesse financière irréaliste ou demande de frais préalables.",
            "Unrealistic financial promise or upfront fee demand.",
            "fraude_financiere",
            "high",
        )

    # 5. Smart brand impersonation check (never flag authenticated official senders)
    from_dom = (sender_trust or {}).get("sender_domain") or (email_forensics or {}).get("from_domain", "")
    has_non_official_url = any(
        u["original_host"] and not any(_host_matches_official(u["original_host"], dom) for dom in OFFICIAL_BRAND_DOMAINS)
        for u in extracted_urls
    )
    flagged_brand = False
    for official, aliases in OFFICIAL_BRAND_DOMAINS.items():
        if flagged_brand:
            break
        for a in aliases:
            if a in lower:
                dom_mismatch = bool(from_dom and not _is_domain_valid_for_brand_keyword(from_dom, a))
                url_mismatch = bool(extracted_urls and not any(_is_domain_valid_for_brand_keyword(u["original_host"], a) for u in extracted_urls))
                suspicious_context = bool(signals and (has_non_official_url or (not extracted_urls and not is_verified_official_sender)))
                if dom_mismatch or url_mismatch or suspicious_context:
                    score += 25
                    d_fr = f"Usurpation potentielle de marque ou organisme officiel ({official})"
                    d_en = f"Potential brand or official entity impersonation ({official})"
                    signals.append({"type": "sender", "detail": _L(d_fr, d_en, lang), "points": 25})
                    _add_attack("usurpation", "Usurpation d'identité ou de marque", "Brand or Identity Impersonation", "high")
                    _add_part("body", "Identité mentionnée", "Mentioned Identity", _find_excerpt(tuple(aliases)) or official, d_fr, d_en, "usurpation", "high")
                    flagged_brand = True
                    break

    fraud_type = _classify_fraud_family(lower, email_forensics) if signals else "benign"

    # 6. Local Ollama AI hybrid enrichment (strictly masked, skips false alarm if official verified sender & clean signals)
    analysis_engine = "deterministic_forensics"
    model_name = pick_installed_ollama_model() if use_ai else None
    should_skip_ai_escalation = is_verified_official_sender and not signals
    if model_name and use_ai and not should_skip_ai_escalation:
        masked = _mask_sensitive_for_ai(analysis_text)
        ai_res = _run_ollama_fraud_enrichment(masked, channel_detected, signals, sender_trust, lang)
        if ai_res:
            analysis_engine = f"hybrid_ai ({model_name})"
            if ai_res.is_likely_fraud and ai_res.additional_risk_points > 0:
                pts = min(25, ai_res.additional_risk_points)
                score += pts
                if ai_res.reasoning.strip():
                    signals.append({
                        "type": "ai_context",
                        "detail": _L(f"Analyse contextuelle : {ai_res.reasoning.strip()}", f"Contextual analysis: {ai_res.reasoning.strip()}", lang),
                        "points": pts,
                    })
                if fraud_type in ("benign", "generic_phishing") and ai_res.fraud_category in FRAUD_TYPE_META:
                    fraud_type = ai_res.fraud_category

    risk_score = min(100.0, round(score, 1))
    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "moderate"
    else:
        risk_level = "low"
        if risk_score < 15:
            fraud_type = "benign"

    meta = FRAUD_TYPE_META.get(fraud_type, FRAUD_TYPE_META["generic_phishing"])
    has_attachments = bool((email_forensics or {}).get("dangerous_attachments"))
    recs, playbooks = _build_protection_guidance(fraud_type, bool(extracted_urls), has_attachments, sender_trust, lang)

    from app.c_modules.routers.reports import VERIFIED_RECIPIENTS

    rec_lookup = {r["id"]: r for r in VERIFIED_RECIPIENTS}
    recommended_recipients = [
        {
            "id": rid,
            "name": rec_lookup[rid]["name"],
            "kind": rec_lookup[rid]["kind"],
            "email": rec_lookup[rid]["email"],
            "portal_url": rec_lookup[rid]["portal_url"],
        }
        for rid in meta["recipients"]
        if rid in rec_lookup
    ]

    confidence = 0.94 if (signals and len(signals) >= 2) or is_verified_official_sender else (0.86 if signals else 0.78)
    fraud_label = meta["label_en"] if lang == "en" else meta["label_fr"]

    default_explanation = (
        sender_trust["summary"]
        if sender_trust and risk_level == "low"
        else _L(
            "Aucun signal technique ou sémantique de fraude détecté.",
            "No technical or semantic fraud indicators were detected.",
            lang,
        )
    )

    return {
        "id": str(uuid.uuid4()),
        "stub": False,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "fraud_type": fraud_type,
        "fraud_type_label": fraud_label,
        "channel_detected": channel_detected,
        "analysis_engine": analysis_engine,
        "sender_trust": sender_trust,
        "signals": signals,
        "suspicious_parts": suspicious_parts,
        "attack_types": list(attack_map.values()),
        "explanation": [s["detail"] for s in signals] or [default_explanation],
        "recommendations": recs,
        "already_clicked_steps": playbooks["shared_otp_or_card"] if fraud_type in ("bank_otp_fraud", "marketplace_payment_scam") else playbooks["entered_credentials"],
        "emergency_playbooks": playbooks,
        "extracted_urls": extracted_urls,
        "phone_numbers": phone_numbers,
        "email_forensics": email_forensics,
        "recommended_recipients": recommended_recipients,
        "tutor_lesson_id": meta["lesson_id"],
        "confidence": confidence,
        "limits": _L(
            "Analyse effectuée sans visiter aucun lien ni exécuter de pièce jointe ; vérification DNS MX/SPF/DMARC effectuée sur le domaine émetteur.",
            "Analyzed safely without opening links or executing attachments; sender domain verified via DNS MX/SPF/DMARC lookup.",
            lang,
        ),
        "browser_links_opened": False,
    }
