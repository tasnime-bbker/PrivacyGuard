from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

_AGE = r"(?<!\w)(?P<n>\d{1,3})\s?(?P<u>an\(s\)|ans?|mo|y|w|d|h|m)(?![\w(])"
_LIKES = r"(?:\s*·\s*(?P<likes>\d+)\s+likes?)?"
_UNIT = {
    "y": ("years", 365), "an(s)": ("years", 365), "an": ("years", 365), "ans": ("years", 365),
    "mo": ("months", 30), "w": ("weeks", 7), "d": ("days", 1), "h": ("hours", 0), "m": ("minutes", 0),
}
_NOISE = [
    r"Facebook\s*·\s*Log in\.?", r"No photo description available\.?",
    r"Profile photo of [^.]*\.", r"Recent posts\.?", r"Related Pages\.?",
]
_TRUE = {"VRAI", "TRUE", "YES", "1"}
_THANKS = re.compile(r"(thank you|thanks|merci)\s*$", re.I)
_EMPTY = {"comment_text": "", "age": "", "age_days": "", "likes": "", "truncated": ""}


def _truthy(value: Any) -> bool:
    return value is True or str(value).strip().upper() in _TRUE


def _page(url: str, title: str) -> str:
    parsed = urlparse(url)
    parts = [unquote(p) for p in parsed.path.split("/") if p]
    if not parts:
        return title
    if parts[0] == "groups" and len(parts) > 1:
        return f"group: {parts[1]}"
    if parts[0] in {"photo.php", "photo"}:
        fbid = parse_qs(parsed.query).get("id", [""])[0]
        return f"{title[:60]} (page id {fbid})" if fbid else title[:60]
    return parts[0]


_FACEBOOK_LABEL = re.compile(r"^facebook(?:\s*(?:[|:\u00b7\u2022]|\s-\s)\s*(.*))?$", re.I)
_FACEBOOK_SUFFIX = re.compile(r"\s*(?:[|\u00b7\u2022]|\s-\s)\s*facebook\s*$", re.I)
_LABEL_DIVIDER = re.compile(r"\s+(?:[|\u00b7\u2022]|\u2013|\u2014|-)\s+")
_GROUP_BREADCRUMB = re.compile(r"[\u25b7\u25b8\u25ba\u203a\u00bb]\s*([^|\u00b7\u2022\u2026]{1,120})\s*[|\u00b7\u2022]")


def facebook_group_or_page_name(url: str, title: str, snippet: str, source: Any = None) -> str | None:
    """Use the Google source label or a name visible in the result."""
    if isinstance(source, dict):
        source = source.get("name")
    if isinstance(source, str) and (label := " ".join(source.split())):
        match = _FACEBOOK_LABEL.fullmatch(label)
        if match:
            if match[1]:
                return match[1]
        elif not label.casefold().startswith(("http://", "https://", "facebook.com", "www.facebook.com")):
            return label

    parts = [unquote(part) for part in urlparse(url).path.split("/") if part]
    if not parts:
        return None
    stripped_title = _FACEBOOK_SUFFIX.sub("", title).strip()
    if parts[0] == "groups" and len(parts) >= 2:
        if match := _GROUP_BREADCRUMB.search(snippet):
            return match[1].strip()
        if len(parts) == 2 and stripped_title and stripped_title.casefold() != "facebook":
            return stripped_title

    if stripped_title != title and (segments := _LABEL_DIVIDER.split(stripped_title)) and len(segments) > 1:
        return segments[-1]

    if parts[0] in {"groups", "pages", "p"} and len(parts) >= 2:
        handle = re.sub(r"-[0-9]+$", "", parts[1])
    elif len(parts) >= 3 and parts[1] in {"posts", "photos", "videos", "reels", "permalink"}:
        handle = parts[0]
    else:
        return None
    return re.sub(r"[._-]+", " ", handle).strip() if any(char.isalpha() for char in handle) else None


def _age(n: str, unit: str) -> tuple[str, int]:
    label, days = _UNIT[unit.lower()]
    value = int(n)
    return f"{value} {label[:-1] if value == 1 else label}", value * days


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" .\u200e")


def clean_previews(previews: list[dict[str, Any]], full_name: str) -> list[dict[str, Any]]:
    """One row per mention of the account owner, normalised.
    Rows without a usable preview get type 'no_preview'."""
    tokens = full_name.split()
    name_re = re.compile(r"\s+".join(map(re.escape, tokens)) + r"(?=[.,\s]|$)", re.I)
    surname = tokens[-1].casefold() if tokens else ""
    out: list[dict[str, Any]] = []

    for item in previews:
        url = item.get("url", "")
        title = item.get("title", "") or ""
        raw = (item.get("snippet") or "").strip()
        page_name = item.get("group_or_page_name") or facebook_group_or_page_name(url, title, raw, item.get("source"))
        base = {"group_or_page_name": page_name, "page": _page(url, title), "url": url, "title": title}

        name_found = _truthy(item.get("name_in_preview", True))
        if raw and _truthy(item.get("tag_in_preview")) and not name_found:
            out.append({**base, **_EMPTY, "type": "tagged", "priority": "review", "raw_snippet": raw})
            continue
        if not raw or not name_found:
            out.append({**base, "type": "no_preview", "priority": "low", **_EMPTY, "raw_snippet": raw})
            continue

        text = re.sub(r"Sticker,[^.]*\.", "[sticker].", raw)
        for pattern in _NOISE:
            text = re.sub(pattern, " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text)

        rows = []
        for match in name_re.finditer(text):
            before, rest = text[:match.start()], text[match.end():]
            if _THANKS.search(before):
                rows.append({"type": "reply_to_him", **_EMPTY})
                continue
            if rest.startswith(",") or before.rstrip().endswith(","):
                rows.append({"type": "group_list", **_EMPTY})
                continue
            if not rest.startswith("."):
                continue
            aged = re.match(rf"\.\s*(?P<text>.*?)\s*{_AGE}{_LIKES}", rest, re.S)
            if aged:
                label, days = _age(aged.group("n"), aged.group("u"))
                rows.append({"type": "comment", "comment_text": _clean_text(aged.group("text")), "age": label,
                             "age_days": days, "likes": aged.group("likes") or "", "truncated": ""})
            else:  # Google cut the snippet before the age marker
                tail = re.split(r"\s\.\.\.\s|…|https?://", rest.lstrip(". "))[0]
                tail = re.sub(r"\s\d+$", "", tail)[:200]
                rows.append({"type": "comment", "comment_text": _clean_text(tail), "age": "", "age_days": "",
                             "likes": "", "truncated": "yes"})

        if not rows:
            kind = "name_in_title" if surname and surname in title.casefold() else "unmatched"
            rows = [{"type": kind, **_EMPTY}]

        for row in rows:
            row["priority"] = "normal" if row["type"] == "comment" else "review"
            out.append({**base, **row, "raw_snippet": raw})
    return out
