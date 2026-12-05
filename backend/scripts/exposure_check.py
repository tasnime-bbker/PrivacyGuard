
import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from dotenv import load_dotenv
from openpyxl.styles import Font

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

# ----------------------------------------------------------------- SETTINGS
PROVIDER = "serper"                               # "serper" or "brave"
API_KEY = os.environ.get("SEARCH_API_KEY", "")    # or paste your key here

COUNTRY = "tn"
LANGUAGE = "en"
COUNTRY_CODE = "216"             # used to build phone number variants
MAX_PHONE_VARIANTS = 3

CACHE_DIR = BASE_DIR / "gs_cache"
OUTPUT_FILE = BASE_DIR / "exposure_report.xlsx"
CACHE_DIR.mkdir(exist_ok=True)

FIELDS = ["person", "searched", "searched_type", "category", "domain", "exact_match",
          "title", "link", "snippet"]

# ------------------------------------------------------------- CLASSIFYING
CATEGORIES = {
    "people-search / data broker": (
        "spokeo", "whitepages", "truepeoplesearch", "pipl", "radaris", "fastpeoplesearch",
        "beenverified", "mylife", "thatsthem", "intelius", "peekyou", "zabasearch",
        "411.com", "anywho", "peoplefinders", "ussearch", "instantcheckmate", "nuwber",
        "clustrmaps", "cyberbackgroundchecks", "sync.me", "truecaller", "numlookup"),
    "paste / leak site": ("pastebin", "paste.ee", "ghostbin", "controlc", "rentry.co",
                          "justpaste.it", "doxbin", "breachforums", "leak"),
    "social network": ("facebook.", "instagram.", "linkedin.", "twitter.", "x.com", "tiktok.",
                       "youtube.", "snapchat.", "pinterest.", "reddit.", "t.me", "telegram.",
                       "threads.net"),
    "classifieds / marketplace": ("tayara.tn", "olx.", "dubizzle", "dubicars", "yallamotor",
                                  "autoscout", "ebay.", "avito", "marketplace"),
    "code / public repo": ("github.", "gitlab.", "bitbucket.", "stackoverflow.", "gist."),
}


def category_of(domain):
    for cat, keys in CATEGORIES.items():
        if any(k in domain for k in keys):
            return cat
    return "other website"


def digits(s):
    return re.sub(r"\D", "", s or "")


# ------------------------------------------------------------------ QUERIES
def phone_variants(p):
    d = digits(p)
    nat = d[len(COUNTRY_CODE):] if d.startswith(COUNTRY_CODE) else d
    out = [p.strip(), f"+{COUNTRY_CODE}{nat}"]
    if len(nat) == 8:
        out.append(f"{nat[:2]} {nat[2:5]} {nat[5:]}")
    out.append(nat)
    seen, res = set(), []
    for v in out:
        if v and v not in seen:
            seen.add(v)
            res.append(v)
    return res[:MAX_PHONE_VARIANTS]


def build_queries(person):
    qs = []
    for n in person.get("names", []):
        city = person.get("city", "").strip()
        qs.append((f'"{n}" {city}'.strip(), "name", n))
    for e in person.get("emails", []):
        qs.append((f'"{e}"', "email", e))
    if PROVIDER == "brave":
        for p in person.get("phones", []):
            for v in phone_variants(p):
                qs.append((f'"{v}"', "phone", p))
    return qs


# ------------------------------------------------------------------ FETCHING
class ApiError(Exception):
    pass


def http_json(req):
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    except Exception as e:
        raise ApiError(str(e))


def fetch_serper(q):
    body = json.dumps({"q": q, "gl": COUNTRY, "hl": LANGUAGE, "num": 10}).encode()
    req = urllib.request.Request(
        "https://google.serper.dev/search", data=body, method="POST",
        headers={"X-API-KEY": API_KEY, "Content-Type": "application/json"})
    data = http_json(req)
    return [{"title": r.get("title", ""), "link": r.get("link", ""),
             "snippet": r.get("snippet", "")} for r in data.get("organic", [])]


def fetch_brave(q):
    params = urllib.parse.urlencode({"q": q, "count": 20, "country": COUNTRY.upper(),
                                     "search_lang": LANGUAGE})
    req = urllib.request.Request(
        f"https://api.search.brave.com/res/v1/web/search?{params}",
        headers={"X-Subscription-Token": API_KEY, "Accept": "application/json"})
    data = http_json(req)
    return [{"title": r.get("title", ""), "link": r.get("url", ""),
             "snippet": re.sub(r"<[^>]+>", "", r.get("description", ""))}
            for r in (data.get("web") or {}).get("results", [])]


def fetch(q):
    key = hashlib.sha256(f"ex|{PROVIDER}|{COUNTRY}|{LANGUAGE}|{q}".encode()).hexdigest()
    f = CACHE_DIR / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    res = fetch_serper(q) if PROVIDER == "serper" else fetch_brave(q)
    f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


# --------------------------------------------------------------------- RUN
def exact_match(kind, value, r):
    text = f"{r['title']} {r['snippet']}"
    if kind == "email":
        return value.lower() in text.lower()
    if kind == "phone":
        return digits(value)[-8:] in digits(text)
    return value.lower() in text.lower()


def check_person(person):
    rows, seen = [], set()
    for q, kind, value in build_queries(person):
        print(f"    {q}")
        for r in fetch(q):
            if not r["link"] or (r["link"], value) in seen:
                continue
            seen.add((r["link"], value))
            domain = urllib.parse.urlparse(r["link"]).netloc.replace("www.", "")
            rows.append({
                "person": person["label"], "searched": value, "searched_type": kind,
                "category": category_of(domain), "domain": domain,
                "exact_match": "yes" if exact_match(kind, value, r) else "no",
                "title": r["title"], "link": r["link"], "snippet": r["snippet"]})
    return rows


def save_xlsx(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "findings"
    ws.append(FIELDS)
    order = {"yes": 0, "no": 1}
    for r in sorted(rows, key=lambda r: (r["person"], order[r["exact_match"]], r["category"])):
        ws.append([r[f] for f in FIELDS])
    ws2 = wb.create_sheet("summary")
    ws2.append(["person", "category", "results", "with exact match"])
    agg = defaultdict(lambda: [0, 0])
    for r in rows:
        a = agg[(r["person"], r["category"])]
        a[0] += 1
        a[1] += r["exact_match"] == "yes"
    for (p, c), (n, e) in sorted(agg.items()):
        ws2.append([p, c, n, e])
    for w in wb.worksheets:
        for c in w[1]:
            c.font = Font(name="Arial", bold=True)
    for col, width in {"B": 30, "C": 14, "D": 30, "G": 50, "H": 50, "I": 70}.items():
        ws.column_dimensions[col].width = width
    wb.save(OUTPUT_FILE)


def main():
    parser = argparse.ArgumentParser(description="Check your own name or contact details for public exposure.")
    parser.add_argument("--name", action="append", type=str.strip, default=[], help="Name to check")
    parser.add_argument("--email", action="append", type=str.strip, default=[], help="Email address to check")
    parser.add_argument("--phone", action="append", type=str.strip, default=[], help="Phone number to check with Brave")
    parser.add_argument("--city", default="", help="Optional city to add to name searches")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    args = parser.parse_args()
    person = {
        "label": "me",
        "names": [name for name in args.name if name],
        "emails": [email for email in args.email if email],
        "phones": [phone for phone in args.phone if phone],
        "city": args.city,
    }
    if not (person["names"] or person["emails"] or (PROVIDER == "brave" and person["phones"])):
        parser.error("provide a --name or --email (Brave also accepts --phone)")

    if not API_KEY:
        sys.exit("[!] No API key. Set SEARCH_API_KEY or paste it into API_KEY at the top.")
    if PROVIDER not in ("serper", "brave"):
        sys.exit('[!] PROVIDER must be "serper" or "brave".')
    print("Use it only for yourself and for family members who know about it.")
    if not args.yes and input("Type YES to continue: ").strip() != "YES":
        sys.exit("Cancelled.")

    try:
        rows = check_person(person)
    except ApiError as e:
        sys.exit(f"[!] API error: {e}")

    save_xlsx(rows)
    exact = [r for r in rows if r["exact_match"] == "yes"]
    print(f"\n[+] {len(rows)} results, {len(exact)} show an exact match -> {OUTPUT_FILE}")
    for cat, n in Counter(r["category"] for r in exact).most_common():
        print(f"    {n} x {cat}")
    if any(r["category"] == "people-search / data broker" for r in exact):
        print("\n[i] Data-broker pages found: most have an opt-out form. Google also has a "
              "'Results about you' tool in your Google Account to ask for removal of results "
              "that show your contact details.")


if __name__ == "__main__":
    main()
