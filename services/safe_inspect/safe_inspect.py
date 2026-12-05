"""Typed, offline message inspection for the Member B pipeline."""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import unicodedata
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from typing import Literal, TypedDict
from urllib.parse import urlsplit

Kind = Literal["text", "eml", "msg", "image"]
LINKS = re.compile(r"https?://[^\s<>'\"`]+", re.IGNORECASE)
OFFICIAL_DOMAINS = {"google.com", "microsoft.com", "paypal.com", "apple.com", "facebook.com", "instagram.com", "linkedin.com"}


class LinkReport(TypedDict):
    url: str
    host: str
    flags: list[str]
    reputation: Literal["known_domain", "unknown"]


class MessageReport(TypedDict):
    sender_domain: str
    reply_domain: str
    sender_flags: list[str]
    reported_authentication: dict[str, str]
    authentication_verified: bool
    links: list[LinkReport]
    status: Literal["complete", "decoder_unavailable"]


def link_report(url: str) -> LinkReport:
    flags = []
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if parsed.username is not None:
            flags.append("credentials_in_url")
        if parsed.scheme == "http":
            flags.append("unencrypted_url")
    except ValueError:
        host = ""
        flags.append("invalid_host")
    scripts = {unicodedata.name(char, "").split(" ", 1)[0] for char in host if char.isalpha()}
    if "xn--" in host or len(scripts) > 1:
        flags.append("internationalized_or_mixed_script_host")
    official = any(host == domain or host.endswith("." + domain) for domain in OFFICIAL_DOMAINS)
    if not official and any(f"{domain}." in host or domain.split(".")[0] in host.replace("-", "") for domain in OFFICIAL_DOMAINS):
        flags.append("resembles_known_brand")
    return {"url": url, "host": host, "flags": flags, "reputation": "known_domain" if official else "unknown"}


def inspect_message(payload: bytes, kind: Kind, ocr: str = "") -> MessageReport:
    headers: dict[str, str] = {}
    status: Literal["complete", "decoder_unavailable"] = "complete"
    text = ""
    if kind == "eml":
        message = BytesParser(policy=policy.default).parsebytes(payload)
        headers = {field: str(message.get(field, "")) for field in ("From", "Reply-To", "Return-Path", "Authentication-Results")}
        text = "\n".join(part.get_content() for part in message.walk()
                         if part.get_content_type() in {"text/plain", "text/html"} and part.get_content_disposition() != "attachment")
    elif kind == "msg":
        try:
            import extract_msg
        except ImportError:
            status = "decoder_unavailable"
        else:
            with extract_msg.openMsg(payload, delayAttachments=True) as message:
                headers = {field: str(message.header.get(field, "")) for field in ("From", "Reply-To", "Return-Path", "Authentication-Results")}
                text = message.body or ""
    elif kind == "image":
        if not ocr:
            status = "decoder_unavailable"
        else:
            process = subprocess.run([ocr, "stdin", "stdout"], input=payload, capture_output=True, timeout=8, check=True)
            text = process.stdout.decode("utf-8", errors="replace")
    else:
        text = payload.decode("utf-8", errors="replace")
    domains = {field: parseaddr(headers.get(field, ""))[1].rpartition("@")[2].casefold()
               for field in ("From", "Reply-To", "Return-Path")}
    sender = domains["From"]
    flags = [f"{field.lower()}_domain_differs" for field in ("Reply-To", "Return-Path")
             if sender and domains[field] and domains[field] != sender]
    authentication = dict(re.findall(r"\b(spf|dkim|dmarc)\s*=\s*([a-z_]+)",
                                     headers.get("Authentication-Results", "").casefold()))
    # These are claims from the submitted message and have not been authenticated.
    urls = dict.fromkeys(url.rstrip(".,;!?)\"]") for url in LINKS.findall(text[:1_000_000]) if len(url) <= 2048)
    return {"sender_domain": sender, "reply_domain": domains["Reply-To"], "sender_flags": flags,
            "reported_authentication": authentication, "authentication_verified": False,
            "links": [link_report(url) for url in list(urls)[:60]], "status": status}


def inspect(message: dict[str, object]) -> dict[str, object]:
    """Inspect pasted text using the original service entry point."""
    text = message.get("text")
    if not isinstance(text, str):
        raise ValueError("Expected a text field.")
    return dict(inspect_message(text.encode(), "text"))


if __name__ == "__main__":
    try:
        request = json.load(sys.stdin)
        if request["kind"] not in {"text", "eml", "msg", "image"}:
            raise ValueError("Unsupported input.")
        result = inspect_message(base64.b64decode(request["content"], validate=True), request["kind"], request.get("ocr", ""))
        print(json.dumps(result))
    except Exception:
        sys.exit(1)
