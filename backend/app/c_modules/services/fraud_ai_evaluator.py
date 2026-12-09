"""Multi-Channel Hybrid Fraud Analyzer & User Protection Engine.

Covers Email (.eml / .msg / HTML / raw), SMS (smishing), Messaging (WhatsApp/Telegram/Social),
URL / QR links, Phone/Vishing pretexts, and Screenshot transcriptions with:
- Full MIME header & HTML anchor forensics (From display-name spoofing, Reply-To/Return-Path
  mismatch, SPF/DKIM/DMARC failures, hidden href mismatches, dangerous attachments).
- Zero-click URL inspection & automatic link defanging (hxxps://...[.]...).
- Fraud-type classification across 9 major threat families + tailored protection & recovery playbooks.
- Optional local Ollama (`qwen2.5:1.5b`) enrichment on PII-masked text to catch subtle/novel
  social-engineering scams without ever sending unmasked personal data outside the host.
"""
from __future__ import annotations

import email
import re
import uuid
from email.policy import default as email_policy
from email.utils import parseaddr
from typing import Any
from urllib.parse import urlparse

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
)

FRAUD_TYPE_META: dict[str, dict[str, Any]] = {
    "bank_otp_fraud": {
        "label": "Phishing bancaire / Vol de code OTP ou carte",
        "lesson_id": "lesson-phishing-02",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "delivery_scam": {
        "label": "Arnaque colis / Frais de douane (Smishing)",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "gov_tax_scam": {
        "label": "Faux avis administratif / Fiscal / CNSS / Facture",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "ceo_bec_fraud": {
        "label": "Fraude au président / Usurpation interne (BEC) & RIB",
        "lesson_id": "lesson-phishing-02",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "tech_account_takeover": {
        "label": "Hameçonnage compte Cloud / Réseau social / Faux support",
        "lesson_id": "lesson-passwords-02",
        "recipients": ["rec-tuncert", "rec-meta", "rec-google"],
    },
    "marketplace_payment_scam": {
        "label": "Arnaque paiement D17 / Flouci / QR Code ou Petite annonce",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "job_crypto_scam": {
        "label": "Fausse offre d'emploi / Bourse / Gain ou Crypto-arnaque",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "sextortion_blackmail": {
        "label": "Chantage / Extorsion / Menace en ligne",
        "lesson_id": "lesson-reports-01",
        "recipients": ["rec-inpdp", "rec-tuncert", "rec-meta"],
    },
    "generic_phishing": {
        "label": "Tentative d'hameçonnage ou d'ingénierie sociale",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert", "rec-inpdp"],
    },
    "benign": {
        "label": "Aucun indice fort de fraude détecté",
        "lesson_id": "lesson-phishing-01",
        "recipients": ["rec-tuncert"],
    },
}


class _AiFraudAssessment(BaseModel):
    fraud_category: str = Field(default="generic_phishing")
    additional_risk_points: int = Field(default=0, ge=0, le=30)
    is_likely_fraud: bool = Field(default=False)
    reasoning: str = Field(default="")
    protective_tip: str = Field(default="")


def _mask_sensitive_for_ai(text: str) -> str:
    """Mask personal emails, phones, cards, and IDs before passing to local Ollama."""
    masked = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "<EMAIL>", text)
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


def _extract_email_forensics(content: str, input_kind: str) -> tuple[dict[str, Any] | None, str, list[str]]:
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
            if any(a in display_lower for a in aliases) and not _host_matches_official(from_domain, official):
                display_name_spoofing = True
                break

    text_chunks: list[str] = [subject_hdr]
    html_links: list[str] = []
    mismatched_anchors: list[str] = []
    dangerous_attachments: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            cdisp = str(part.get_content_disposition() or "").lower()
            filename = part.get_filename()
            if filename:
                low_fn = filename.lower()
                if low_fn.endswith(DANGEROUS_ATTACHMENT_EXTS) or len(re.findall(r"\.[a-z0-9]{2,4}", low_fn)) >= 2 and low_fn.endswith((".exe", ".js", ".html", ".zip", ".scr")):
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
                soup = BeautifulSoup(payload_str, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = str(a["href"]).strip()
                    visible = a.get_text(" ", strip=True)
                    if href.startswith(("http://", "https://")):
                        html_links.append(href)
                    if visible.startswith(("http://", "https://")) and href.startswith(("http://", "https://")):
                        vh = (urlparse(visible).hostname or "").lower()
                        hh = (urlparse(href).hostname or "").lower()
                        if vh and hh and vh != hh:
                            mismatched_anchors.append(f"Texte « {_defang_url(visible)} » pointe vers « {_defang_url(href)} »")
                text_chunks.append(soup.get_text(" ", strip=True))
            elif ctype == "text/plain":
                text_chunks.append(payload_str)
    else:
        try:
            body_str = msg.get_content() if hasattr(msg, "get_content") else str(msg.get_payload() or "")
        except Exception:
            body_str = content
        if "<a " in str(body_str).lower() or "<html" in str(body_str).lower():
            soup = BeautifulSoup(str(body_str), "html.parser")
            for a in soup.find_all("a", href=True):
                href = str(a["href"]).strip()
                visible = a.get_text(" ", strip=True)
                if href.startswith(("http://", "https://")):
                    html_links.append(href)
                if visible.startswith(("http://", "https://")) and href.startswith(("http://", "https://")):
                    vh = (urlparse(visible).hostname or "").lower()
                    hh = (urlparse(href).hostname or "").lower()
                    if vh and hh and vh != hh:
                        mismatched_anchors.append(f"Texte « {_defang_url(visible)} » pointe vers « {_defang_url(href)} »")
            text_chunks.append(soup.get_text(" ", strip=True))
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


def _inspect_urls(text: str, extra_urls: list[str] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
        pts = 0

        if parsed.scheme != "https":
            flags.append("http_non_chiffre")
            pts += 15
        if host in URL_SHORTENERS:
            flags.append("lien_raccourci_opaque")
            pts += 20
        if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", host):
            flags.append("adresse_ip_brute")
            pts += 30
        if "@" in (parsed.netloc or ""):
            flags.append("tromperie_arobase_userinfo")
            pts += 30
        if host.endswith(SUSPICIOUS_TLDS):
            flags.append("tld_a_risque")
            pts += 20
        if "xn--" in host or re.search(r"[a-z]0[a-z]|[a-z]1[a-z]", host):
            flags.append("homoglyphe_ou_punycode")
            pts += 25
        if parsed.port and parsed.port not in (80, 443):
            flags.append(f"port_inhabituel_{parsed.port}")
            pts += 15

        is_official = any(_host_matches_official(host, dom) for dom in OFFICIAL_BRAND_DOMAINS)
        if not is_official and any(kw in host for kw in BRAND_KEYWORDS):
            flags.append("typosquat_marque_dans_domaine")
            pts += 30
        if not is_official and any(k in path_q for k in ("login", "verify", "verif", "otp", "kyc", "pay", "card", "rib", "secure", "d17")):
            flags.append("chemin_collecte_sensible")
            pts += 12

        pts = min(45, pts)
        url_risk = "critical" if pts >= 35 else ("high" if pts >= 20 else ("moderate" if pts >= 10 else "low"))
        defanged = _defang_url(u)
        extracted.append({
            "defanged": defanged,
            "original_host": host,
            "scheme": parsed.scheme,
            "risk_level": url_risk,
            "flags": flags,
        })
        if flags:
            signals.append({
                "type": "url",
                "detail": f"Lien suspect ({defanged}) : {', '.join(flags)}",
                "points": pts,
            })

    return extracted, signals


def _classify_fraud_family(lower: str, email_forensics: dict[str, Any] | None) -> str:
    if any(k in lower for k in ("webcam", "vidéo intime", "video intime", "enregistré", "sextorsion", "prouvé vos habitudes", "diffuser à vos contacts", "bitcoin", "btc", "rançon", "ransom")):
        return "sextortion_blackmail"
    if any(k in lower for k in ("d17", "flouci", "mandat", "tayara", "marketplace", "acheteur", "scanner ce qr", "recevoir le paiement", "confirmer la réception")):
        return "marketplace_payment_scam"
    if any(k in lower for k in ("virement urgent", "cartes cadeaux", "carte cadeau", "google play", "recharge", "nouveau rib", "ne m'appelez pas", "en réunion", "directeur", "pdg", "fournisseur")):
        return "ceo_bec_fraud"
    if any(k in lower for k in ("colis", "douane", "livraison", "rapidpost", "dhl", "aramex", "poste tunisienne", "relais")):
        return "delivery_scam"
    if any(k in lower for k in ("cnss", "cnrps", "impôt", "impot", "fisc", "finances", "remboursement fiscal", "amende", "radar", "steg", "sonede")):
        return "gov_tax_scam"
    if any(k in lower for k in ("otp", "3d secure", "carte bancaire", "cb", "iban", "rib", "biat", "stb", "attijari", "bna", "amen bank", "compte bloqué", "compte suspendu")) and not any(k in lower for k in ("facebook", "instagram", "icloud", "boîte mail", "stockage")):
        return "bank_otp_fraud"
    if any(k in lower for k in ("facebook", "instagram", "whatsapp", "icloud", "microsoft", "gmail", "droits d'auteur", "copyright", "boîte de réception", "stockage plein", "quota", "supprimé définitivement")):
        return "tech_account_takeover"
    if any(k in lower for k in ("tâche rémunérée", "salaire par jour", "emploi à distance", "bourse d'étude", "crypto", "gain garanti", "félicitations vous avez gagné", "loterie", "trading")):
        return "job_crypto_scam"
    if email_forensics and (email_forensics.get("dangerous_attachments") or email_forensics.get("mismatched_anchors")):
        return "generic_phishing"
    return "generic_phishing"


def _build_protection_guidance(fraud_type: str, has_urls: bool, has_attachments: bool) -> tuple[list[str], dict[str, list[str]]]:
    actions_by_type: dict[str, list[str]] = {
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
            "Les administrations tunisiennes (CNSS, Finances, STEG, SONEDE) ne réclament jamais un RIB ou paiement par SMS raccourci sous 24h.",
            "Consultez votre dossier sur le portail officiel `.gov.tn` ou `.nat.tn` ou en agence.",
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
            "Refusez toute validation via lien externe envoyé par WhatsApp ou Messenger.",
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
        "benign": [
            "Aucun signal critique majeur détecté ici, mais restez attentif à l'adresse exacte de l'expéditeur.",
            "En cas de doute sur une opération sensible, confirmez toujours via un second canal officiel.",
        ],
    }
    recs = list(actions_by_type.get(fraud_type, actions_by_type["generic_phishing"]))
    if has_urls and fraud_type != "benign":
        recs.append("Neutralisation appliquée : les liens détectés ont été affichés sans lien cliquable (`hxxp`) pour éviter tout clic accidentel.")
    if has_attachments:
        recs.append("Pièce jointe potentiellement dangereuse détectée : ne la téléchargez et ne l'ouvrez en aucun cas.")

    playbooks: dict[str, list[str]] = {
        "clicked_link": [
            "1. Fermez immédiatement l'onglet suspect et videz les cookies/cache si vous n'avez rien saisi.",
            "2. Ne validez aucune demande de permission (notifications, téléchargement APK/EXE, extension).",
            "3. Lancez une analyse antivirus / anti-malware locale par précaution.",
        ],
        "entered_credentials": [
            "1. Changez immédiatement le mot de passe du compte concerné (et de tout autre compte utilisant le même mot de passe).",
            "2. Déconnectez toutes les sessions actives depuis les paramètres de sécurité du compte.",
            "3. Activez l'authentification à deux facteurs (TOTP ou Passkey) et vérifiez les règles de transfert d'e-mails.",
        ],
        "shared_otp_or_card": [
            "1. Faites IMMEDIATEMENT opposition sur votre carte / compte (banque, D17, Flouci) via le numéro officiel.",
            "2. Surveillez vos relevés et contestez tout débit non autorisé par écrit.",
            "3. Conservez le message frauduleux et déposez un signalement assisté ci-dessous (TunCERT / autorité).",
        ],
        "opened_attachment": [
            "1. Déconnectez l'appareil du réseau (Wi-Fi / 4G) pour limiter toute exfiltration ou propagation.",
            "2. Lancez une analyse complète avec Windows Defender / votre antivirus avant de reconnecter.",
            "3. Changez vos mots de passe sensibles depuis un autre appareil sain.",
        ],
    }
    return recs, playbooks


def _run_ollama_fraud_enrichment(masked_text: str, channel: str, signals: list[dict[str, Any]]) -> _AiFraudAssessment | None:
    model_name = pick_installed_ollama_model()
    if not model_name:
        return None
    try:
        from app.llm_gateway.passerelle import interroger_modele_valide

        system_prompt = (
            "Tu es un analyste anti-fraude et protection citoyenne (Tunisie / RGPD / cybersécurité). "
            "Analyse le message masqué (email, SMS, WhatsApp, appel, URL) et évalue s'il s'agit d'une fraude "
            "subtile (arnaque sentimentale, faux emploi, D17/Flouci, BEC, sextorsion, support technique, phishing). "
            "Retourne : fraud_category parmi [bank_otp_fraud, delivery_scam, gov_tax_scam, ceo_bec_fraud, "
            "tech_account_takeover, marketplace_payment_scam, job_crypto_scam, sextortion_blackmail, generic_phishing, benign], "
            "additional_risk_points (0 à 30), is_likely_fraud (bool), reasoning (1 courte phrase en français), "
            "protective_tip (1 conseil concret de protection en français)."
        )
        existing = [s["detail"] for s in signals[:5]]
        user_prompt = (
            f"Canal: {channel}\n"
            f"Signaux techniques déjà détectés: {existing}\n"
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


def analyze_fraud_hybrid(content: str, input_kind: str = "text", use_ai: bool = True) -> dict[str, Any]:
    """Perform multi-channel forensic fraud detection + optional local Ollama enrichment."""
    email_forensics, parsed_text, html_links = _extract_email_forensics(content, input_kind)
    analysis_text = parsed_text or content
    lower = analysis_text.lower()

    # Determine effective channel
    channel_detected = input_kind
    if email_forensics and email_forensics.get("has_headers"):
        channel_detected = "email"
    elif input_kind == "text":
        if any(k in lower for k in ("whatsapp", "wa.me/", "telegram", "t.me/", "messenger")):
            channel_detected = "messaging"
        elif analysis_text.strip().startswith(("http://", "https://")) and len(analysis_text.split()) <= 2:
            channel_detected = "url"
        elif any(k in lower for k in ("appel", "téléphoné", "conseiller au", "rappelez")):
            channel_detected = "phone"
        else:
            channel_detected = "sms"

    signals: list[dict[str, Any]] = []
    suspicious_parts: list[dict[str, str]] = []
    attack_map: dict[str, dict[str, str]] = {}
    score = 0.0

    def _add_attack(key: str, label: str, severity: str = "high") -> None:
        order = {"critical": 3, "high": 2, "moderate": 1}
        existing = attack_map.get(key)
        if not existing or order.get(severity, 0) > order.get(existing["severity"], 0):
            attack_map[key] = {"key": key, "label": label, "severity": severity}

    def _add_part(zone: str, zone_label: str, excerpt: str, reason: str, attack_type: str, severity: str = "high") -> None:
        if not excerpt.strip():
            return
        suspicious_parts.append({
            "zone": zone,
            "zone_label": zone_label,
            "excerpt": excerpt.strip()[:220],
            "reason": reason,
            "attack_type": attack_type,
            "severity": severity,
        })

    # 1. URLs forensics
    extracted_urls, url_signals = _inspect_urls(analysis_text, html_links)
    for us in url_signals:
        score += us["points"]
        signals.append(us)
    for u in extracted_urls:
        if u["flags"]:
            _add_attack("phishing", "Phishing / Lien trompeur", "critical" if u["risk_level"] == "critical" else "high")
            _add_part(
                "link",
                "Lien suspect",
                u["defanged"],
                f"Signaux URL : {', '.join(u['flags'])}",
                "phishing",
                "critical" if u["risk_level"] == "critical" else "high",
            )

    # 2. Email header, subject & HTML forensics
    if email_forensics:
        subj = (email_forensics.get("subject_header") or "").strip()
        subj_low = subj.lower()
        if subj and any(w in subj_low for w in ("urgent", "suspendu", "bloqué", "otp", "facture", "amende", "virement", "action requise", "24h", "48h")):
            _add_attack("phishing", "Phishing / Hameçonnage", "high")
            _add_part(
                "subject",
                "Objet de l'e-mail",
                subj,
                "L'objet utilise un prétexte d'urgence ou d'alerte critique pour pousser à l'action.",
                "phishing",
                "high",
            )
        if email_forensics.get("display_name_spoofing"):
            score += 30
            detail = f"Usurpation du nom d'affichage ({email_forensics['from_display']}) avec un autre domaine ({email_forensics['from_domain']})"
            signals.append({"type": "header", "detail": detail, "points": 30})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "critical")
            _add_part("sender", "Adresse émetteur (From)", email_forensics.get("from_header", ""), detail, "usurpation", "critical")
        if email_forensics.get("reply_to_mismatch"):
            score += 20
            detail = f"Adresse Reply-To différente de l'expéditeur ({email_forensics['reply_to']})"
            signals.append({"type": "header", "detail": detail, "points": 20})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "high")
            _add_part("sender", "Adresse de réponse (Reply-To)", email_forensics.get("reply_to", ""), detail, "usurpation", "high")
        if email_forensics.get("return_path_mismatch"):
            score += 12
            detail = f"Return-Path différent du domaine expéditeur ({email_forensics['return_path']})"
            signals.append({"type": "header", "detail": detail, "points": 12})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "moderate")
            _add_part("sender", "En-tête Return-Path", email_forensics.get("return_path", ""), detail, "usurpation", "moderate")
        if email_forensics.get("spf") == "fail" or email_forensics.get("dmarc") == "fail" or email_forensics.get("dkim") == "fail":
            score += 25
            detail = f"Échec d'authentification email (SPF={email_forensics['spf']}, DKIM={email_forensics['dkim']}, DMARC={email_forensics['dmarc']})"
            signals.append({"type": "header", "detail": detail, "points": 25})
            _add_attack("usurpation", "Usurpation d'identité ou de marque", "critical")
            _add_part(
                "sender",
                "Authentification expéditeur (SPF/DKIM/DMARC)",
                f"SPF={email_forensics['spf']} | DKIM={email_forensics['dkim']} | DMARC={email_forensics['dmarc']}",
                detail,
                "usurpation",
                "critical",
            )
        for mismatch in email_forensics.get("mismatched_anchors", []):
            score += 25
            signals.append({"type": "html", "detail": f"Lien HTML trompeur détecté : {mismatch}", "points": 25})
            _add_attack("phishing", "Phishing / Lien trompeur", "critical")
            _add_part("link", "Lien HTML masqué dans le corps", mismatch, "Le lien affiché ne correspond pas à la destination réelle.", "phishing", "critical")
        for att in email_forensics.get("dangerous_attachments", []):
            score += 30
            signals.append({"type": "attachment", "detail": f"Pièce jointe potentiellement malveillante ({att})", "points": 30})
            _add_attack("malware", "Pièce jointe ou exécutable à risque", "critical")
            _add_part("attachment", "Pièce jointe", att, "Extension potentiellement exécutable ou piégée.", "malware", "critical")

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
            pflags.append("indicatif_etranger")
        if pflags and any(a in lower for aliases in OFFICIAL_BRAND_DOMAINS.values() for a in aliases):
            score += 18
            signals.append({
                "type": "phone",
                "detail": f"Numéro étranger ({p.strip()}) associé à une marque ou organisme local",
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
    urgency_kws = ("urgent", "24h", "48h", "suspendu", "bloqué", "immédiat", "dernier rappel", "désactivé", "عاجل")
    if any(w in lower for w in urgency_kws):
        score += 18
        signals.append({"type": "linguistic", "detail": "Pression d'urgence artificielle détectée (24h / suspension / blocage)", "points": 18})
        _add_attack("phishing", "Phishing / Pression psychologique", "moderate")
        _add_part("body", "Corps du message", _find_excerpt(urgency_kws), "Incitation à agir dans l'urgence sous menace de blocage.", "phishing", "moderate")

    cred_kws = ("otp", "mot de passe", "password", "carte", "cvv", "iban", "rib", "pin", "tnd", "payer", "frais")
    if any(w in lower for w in cred_kws):
        score += 24
        signals.append({"type": "linguistic", "detail": "Sollicitation sensible : code OTP, identifiant, carte bancaire ou paiement", "points": 24})
        _add_attack("fraude_financiere", "Fraude financière / Vol d'identifiants", "high")
        _add_part("body", "Corps du message", _find_excerpt(cred_kws), "Demande directe de code OTP, carte bancaire, RIB ou paiement.", "fraude_financiere", "high")

    bec_kws = ("cartes cadeaux", "carte cadeau", "ne m'appelez pas", "en réunion", "confidentiel", "nouveau rib")
    if any(w in lower for w in bec_kws):
        score += 28
        signals.append({"type": "social_engineering", "detail": "Schéma d'usurpation interne / fraude au président (urgence + contournement d'appel)", "points": 28})
        _add_attack("usurpation", "Usurpation d'identité (Fraude au président)", "critical")
        _add_attack("fraude_financiere", "Fraude financière / Virement", "critical")
        _add_part("body", "Corps du message", _find_excerpt(bec_kws), "Demande confidentielle avec contournement de vérification vocale.", "usurpation", "critical")

    d17_kws = ("d17", "flouci", "scanner ce qr", "qr code", "recevoir le paiement")
    if any(w in lower for w in d17_kws) and any(w in lower for w in ("valider", "confirmer", "code", "lien", "qr")):
        score += 26
        signals.append({"type": "payment_trap", "detail": "Piège de paiement inversé (QR code ou validation pour soi-disant recevoir de l'argent)", "points": 26})
        _add_attack("fraude_financiere", "Fraude financière / Paiement D17-Flouci", "critical")
        _add_part("body", "Corps du message", _find_excerpt(d17_kws), "Tentative de soutirer un débit ou code PIN/OTP sous prétexte de paiement entrant.", "fraude_financiere", "critical")

    harass_kws = ("webcam", "enregistré", "diffuser à vos contacts", "publier vos photos", "bitcoin", "btc", "rançon", "sextorsion", "harcèlement", "harcelement", "menace", "humilier", "chantage")
    if any(w in lower for w in harass_kws):
        score += 40
        signals.append({"type": "extortion", "detail": "Harcèlement, menace ou tentative d'extorsion / chantage", "points": 40})
        _add_attack("harcelement", "Harcèlement / Chantage / Extorsion", "critical")
        _add_part("body", "Corps du message", _find_excerpt(harass_kws), "Formulation de chantage, intimidation, sextorsion ou menace de diffusion.", "harcelement", "critical")

    adv_kws = ("tâche rémunérée", "salaire par jour", "vous avez gagné", "crypto", "profit garanti", "investissement miracle", "frais de dossier")
    if any(w in lower for w in adv_kws):
        score += 24
        signals.append({"type": "advance_fee", "detail": "Promesse de gain rapide, faux emploi ou demande d'avance de frais", "points": 24})
        _add_attack("fraude_financiere", "Arnaque au gain / Faux emploi", "high")
        _add_part("body", "Corps du message", _find_excerpt(adv_kws), "Promesse financière irréaliste ou demande de frais préalables.", "fraude_financiere", "high")

    # 5. Smart brand impersonation check (avoiding false positives on authentic links/headers)
    from_dom = (email_forensics or {}).get("from_domain", "")
    has_non_official_url = any(
        u["original_host"] and not any(_host_matches_official(u["original_host"], dom) for dom in OFFICIAL_BRAND_DOMAINS)
        for u in extracted_urls
    )
    for official, aliases in OFFICIAL_BRAND_DOMAINS.items():
        if any(a in lower for a in aliases):
            dom_mismatch = bool(from_dom and not _host_matches_official(from_dom, official))
            url_mismatch = bool(extracted_urls and not any(_host_matches_official(u["original_host"], official) for u in extracted_urls))
            suspicious_context = bool(signals and (has_non_official_url or not extracted_urls))
            if dom_mismatch or url_mismatch or suspicious_context:
                score += 25
                detail = f"Usurpation potentielle de marque ou organisme officiel ({official})"
                signals.append({"type": "sender", "detail": detail, "points": 25})
                _add_attack("usurpation", "Usurpation d'identité ou de marque", "high")
                _add_part("body", "Identité mentionnée", _find_excerpt(tuple(aliases)) or official, detail, "usurpation", "high")
                break

    fraud_type = _classify_fraud_family(lower, email_forensics) if signals else "benign"

    # 6. Local Ollama AI hybrid enrichment (strictly masked, optional)
    analysis_engine = "deterministic_forensics"
    model_name = pick_installed_ollama_model() if use_ai else None
    if model_name and use_ai:
        masked = _mask_sensitive_for_ai(analysis_text)
        ai_res = _run_ollama_fraud_enrichment(masked, channel_detected, signals)
        if ai_res:
            analysis_engine = f"hybrid_ai ({model_name})"
            if ai_res.is_likely_fraud and ai_res.additional_risk_points > 0:
                pts = min(25, ai_res.additional_risk_points)
                score += pts
                if ai_res.reasoning.strip():
                    signals.append({
                        "type": "ai_context",
                        "detail": f"Analyse IA contextuelle : {ai_res.reasoning.strip()}",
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
    recs, playbooks = _build_protection_guidance(fraud_type, bool(extracted_urls), has_attachments)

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

    confidence = 0.93 if len(signals) >= 3 else (0.86 if len(signals) >= 1 else 0.72)

    return {
        "id": str(uuid.uuid4()),
        "stub": False,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "fraud_type": fraud_type,
        "fraud_type_label": meta["label"],
        "channel_detected": channel_detected,
        "analysis_engine": analysis_engine,
        "signals": signals,
        "suspicious_parts": suspicious_parts,
        "attack_types": list(attack_map.values()),
        "explanation": [s["detail"] for s in signals]
        or ["Aucun signal technique ou sémantique de fraude détecté ; gardez toutefois les réflexes de prudence."],
        "recommendations": recs,
        "already_clicked_steps": playbooks["shared_otp_or_card"] if fraud_type in ("bank_otp_fraud", "marketplace_payment_scam") else playbooks["entered_credentials"],
        "emergency_playbooks": playbooks,
        "extracted_urls": extracted_urls,
        "phone_numbers": phone_numbers,
        "email_forensics": email_forensics,
        "recommended_recipients": recommended_recipients,
        "tutor_lesson_id": meta["lesson_id"],
        "confidence": confidence,
        "limits": (
            "Analyse effectuée hors-ligne sans visiter aucun lien ni exécuter de pièce jointe. "
            "En cas de doute persistant, contactez le service officiel par son canal vérifié."
        ),
        "browser_links_opened": False,
    }
