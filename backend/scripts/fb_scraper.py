
import base64
import argparse
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import urllib.request
import time
from collections import Counter
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import openpyxl
from openpyxl.styles import Font
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

if __package__:
    from .chrome_login import ChromeLoginError, open_chrome_for_login
else:
    from chrome_login import ChromeLoginError, open_chrome_for_login

sys.setrecursionlimit(20000)

# ----------------------------------------------------------------- SETTINGS
UAE = timezone(timedelta(hours=4))

START_DATE = None     # None = all posts. Example: datetime(2026, 7, 1, tzinfo=UAE)
END_DATE = None       # Example: datetime(2026, 9, 1, 23, 59, 59, tzinfo=UAE)

GET_ABOUT = True              # about tabs (raw text)
GET_POSTS = True
GET_ALBUMS = True
DOWNLOAD_PHOTOS = True        # Facebook image links expire after a few days: download now
HEADLESS = os.environ.get("SCRAPER_BROWSER_VISIBLE") == "0"

BASE_DIR = Path(__file__).resolve().parents[2]
PROFILE_DIR = BASE_DIR / "fb_chrome_profile"
COOKIE_FILE = BASE_DIR / "fb_cookies.json"      # your login session: keep private
OUTPUT_DIR = Path(os.environ.get("FB_SCRAPER_OUTPUT_DIR", BASE_DIR / "fb_output"))
PROGRESS_FILE = Path(os.environ["FB_SCRAPER_PROGRESS_FILE"]) if os.environ.get("FB_SCRAPER_PROGRESS_FILE") else None
DEBUG_PORT = 9222


def report_progress(phase, message, percentage):
    if not PROGRESS_FILE:
        return
    try:
        PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
        PROGRESS_FILE.write_text(json.dumps({"phase": phase, "message": message, "percentage": percentage}), encoding="utf-8")
    except OSError:
        pass

# --- pacing (slow on purpose) ---
MAX_ACCOUNTS_PER_RUN = 3
PAUSE_BETWEEN_ACCOUNTS = (120, 240)
PAUSE_BETWEEN_PAGES = (8, 16)
PAUSE_BETWEEN_ALBUMS = (20, 45)
SCROLL_PAUSE = (3.0, 7.0)
LONG_PAUSE_EVERY = (6, 10)
LONG_PAUSE = (12, 25)
MAX_POST_SCROLLS = 60
MAX_ALBUMS = 30
MAX_ALBUM_SCROLLS = 40
MAX_ALBUM_LIST_SCROLLS = 15
END_OF_FEED_CONFIRMATIONS = 4
PAUSE_BETWEEN_POSTS = (8, 16)     # interactions mode: pause between two posts
MAX_INTERACTION_POSTS = 40        # interactions mode: posts opened per run

FAST_MODE = True    # short pauses: much faster, but a higher risk of a Facebook block
if FAST_MODE:
    MAX_ACCOUNTS_PER_RUN = 2
    PAUSE_BETWEEN_ACCOUNTS = (30, 60)
    PAUSE_BETWEEN_PAGES = (2, 4)
    PAUSE_BETWEEN_ALBUMS = (3, 7)
    SCROLL_PAUSE = (1.5, 3.0)
    LONG_PAUSE_EVERY = (12, 20)
    LONG_PAUSE = (4, 8)
    PAUSE_BETWEEN_POSTS = (3, 6)

ABOUT_TABS = ["about", "about_work_and_education", "about_places",
              "about_contact_and_basic_info"]

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class Blocked(Exception):
    """Facebook is challenging / rate-limiting us -> stop everything."""


class ProfileAccess(Exception):
    def __init__(self, state, message):
        super().__init__(message)
        self.state = state


# ------------------------------------------------------------ BROWSER SETUP
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
]


def sleep(rng):
    time.sleep(random.uniform(*rng))


def find_chrome():
    for path in CHROME_PATHS:
        if Path(path).exists():
            return path
    return shutil.which("google-chrome") or shutil.which("chrome")


def start_chrome(headless=False):
    exe = find_chrome()
    if not exe:
        sys.exit("Google Chrome not found. Install it or add its path to CHROME_PATHS.")
    args = [exe, f"--remote-debugging-port={DEBUG_PORT}",
            f"--user-data-dir={PROFILE_DIR}",
            "--no-first-run", "--no-default-browser-check",
            "--window-size=1366,850"]
    if headless:
        args.append("--headless=new")
    proc = subprocess.Popen(args)
    for _ in range(30):
        try:
            socket.create_connection(("127.0.0.1", DEBUG_PORT), timeout=1).close()
            return proc
        except OSError:
            time.sleep(1)
    proc.terminate()
    sys.exit("Chrome started but the debugging port did not open. "
             "Close every Chrome window that uses fb_chrome_profile and retry.")


def do_login():
    try:
        with open_chrome_for_login(PROFILE_DIR, "https://www.facebook.com/login") as endpoint:
            input("Log in manually, wait until you see your feed, then press Enter here. Keep Chrome open. ")
            with sync_playwright() as playwright:
                browser = playwright.chromium.connect_over_cdp(endpoint, timeout=5_000)
                try:
                    cookies = browser.contexts[0].cookies(["https://www.facebook.com/"])
                    if not {"c_user", "xs"} <= {cookie["name"] for cookie in cookies if cookie.get("value")}:
                        raise SystemExit("Facebook sign-in is incomplete. Wait for your feed before pressing Enter.")
                    COOKIE_FILE.write_text(json.dumps(cookies), encoding="utf-8")
                finally:
                    with suppress(PlaywrightError):
                        browser.new_browser_cdp_session().send("Browser.close")
    except ChromeLoginError as error:
        raise SystemExit(str(error)) from error
    except PlaywrightError as error:
        raise SystemExit("Could not save Facebook sign-in. Keep Chrome open until the session is saved.") from error
    print("[+] Login session saved to", COOKIE_FILE)


def load_cookies():
    if not COOKIE_FILE.exists():
        sys.exit("[!] No saved session. Run: python fb_scraper.py --login")
    keep = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite")
    horizon = time.time() + 30 * 24 * 3600
    out = []
    for c in json.loads(COOKIE_FILE.read_text(encoding="utf-8")):
        c = {k: c[k] for k in keep if k in c}
        if not c.get("expires") or c["expires"] < time.time():
            c["expires"] = horizon
        out.append(c)
    return out


# ------------------------------------------------------------------ HELPERS
BLOCK_TEXTS = (
    "you’re temporarily blocked", "you're temporarily blocked", "try again later",
    "confirm your identity", "security check", "see more on facebook",
    "vous êtes temporairement bloqué", "réessayez plus tard",
    "confirmez votre identité", "voir plus sur facebook",
)


def looks_blocked(page):
    if any(k in page.url for k in ("checkpoint", "/login", "suspended", "disabled")):
        return True
    try:
        body = page.inner_text("body", timeout=4000).lower()
    except Exception:
        return False
    return any(s in body for s in BLOCK_TEXTS)


UA_OVERRIDE = None


def new_page(ctx):
    """New tab. In headless mode the browser says 'HeadlessChrome' in its user agent,
    which is an easy bot signal, so we replace it with the normal Chrome one."""
    page = ctx.new_page()
    if UA_OVERRIDE:
        try:
            ctx.new_cdp_session(page).send("Network.setUserAgentOverride",
                                           {"userAgent": UA_OVERRIDE})
        except Exception:
            pass
    return page


def human_scroll(page):
    page.mouse.move(random.randint(300, 1000), random.randint(250, 650),
                    steps=random.randint(5, 15))
    total = random.randint(1400, 2400)
    done = 0
    while done < total:
        step = random.randint(150, 400)
        page.mouse.wheel(0, step)
        done += step
        time.sleep(random.uniform(0.08, 0.35))
    if random.random() < 0.15:
        page.mouse.wheel(0, -random.randint(200, 600))
        time.sleep(random.uniform(0.5, 1.5))


def parse_chunks(text):
    """Facebook answers are often several JSON objects, one per line."""
    text = text.strip()
    if text.startswith("for (;;);"):
        text = text[len("for (;;);"):]
    try:
        yield json.loads(text)
        return
    except Exception:
        pass
    for line in text.splitlines():
        line = line.strip()
        if line:
            try:
                yield json.loads(line)
            except Exception:
                continue


def safe_name(s):
    return re.sub(r"[^\w.\-]+", "_", str(s))[:60].strip("_") or "x"


def account_info(a):
    a = a.strip()
    if a.startswith("http"):
        base = a.split("#")[0].rstrip("/")
    elif a.startswith("profile.php"):
        base = "https://www.facebook.com/" + a
    else:
        base = "https://www.facebook.com/" + a.strip("/")
    m = re.search(r"profile\.php\?id=(\d+)", base)
    username = f"id_{m.group(1)}" if m else base.rstrip("/").split("/")[-1].split("?")[0]
    return base, username


def tab_url(base, tab):
    if tab == "":
        return base
    if "profile.php" in base:
        return f"{base}&sk={tab}"
    return f"{base}/{tab}"


# ------------------------------------------------------- JSON DATA HELPERS
SKIP = {"attached_story", "feedback", "comments", "comment_list_renderer"}
IMG_KEYS = ("viewer_image", "photo_image", "image", "large_share_image",
            "thumbnailImage", "preferred_thumbnail")


def best_image(o):
    best, area = None, -1
    for k in IMG_KEYS:
        im = o.get(k)
        if isinstance(im, dict):
            im = im.get("image", im)
            uri = im.get("uri") if isinstance(im, dict) else None
            if uri:
                a = (im.get("width") or 0) * (im.get("height") or 0)
                if a > area:
                    best, area = uri, a
    return best


def deep_message(o):
    """First post text under o, ignoring comments and the shared (attached) post."""
    if isinstance(o, dict):
        m = o.get("message")
        if isinstance(m, dict) and isinstance(m.get("text"), str) and m["text"].strip():
            return m["text"]
        for k, v in o.items():
            if k in SKIP:
                continue
            r = deep_message(v)
            if r:
                return r
    elif isinstance(o, list):
        for it in o:
            r = deep_message(it)
            if r:
                return r
    return None


def find_val(o, key):
    if isinstance(o, dict):
        if key in o:
            return o[key]
        for k, v in o.items():
            if k == "attached_story":
                continue
            r = find_val(v, key)
            if r is not None:
                return r
    elif isinstance(o, list):
        for it in o:
            r = find_val(it, key)
            if r is not None:
                return r
    return None


def media_in(o, photos, videos):
    if isinstance(o, dict):
        t = o.get("__typename")
        if t == "Photo" and o.get("id"):
            uri = best_image(o)
            if uri:
                photos[str(o["id"])] = uri
        elif t == "Video" and o.get("id") and str(o["id"]) not in videos:
            videos.append(str(o["id"]))
        for k, v in o.items():
            if k != "attached_story":
                media_in(v, photos, videos)
    elif isinstance(o, list):
        for it in o:
            media_in(it, photos, videos)


def count_of(v):
    if isinstance(v, dict):
        v = v.get("count", v.get("total_count"))
    return v if isinstance(v, int) else None


def album_key(o_id, url):
    m = re.search(r"set=a\.(\d+)", url or "")
    if m:
        return m.group(1)
    return str(o_id)


# ---------------------------------------------------------------- COLLECTOR
class Collector:
    """Receives every GraphQL answer / embedded JSON of ONE page and
    sorts what it sees into stories, users, albums and photos."""

    def __init__(self, *, timeline=False):
        self.stories, self.users, self.albums, self.photos = {}, {}, {}, {}
        self.types, self.names = Counter(), Counter()
        self.blocked = False
        self.timeline = timeline

    def feed_text(self, text, *, stories=True, embedded=False):
        for obj in parse_chunks(text):
            self.walk(obj, stories=stories, embedded=embedded)

    def walk(self, o, *, stories, embedded):
        if isinstance(o, dict):
            t = o.get("__typename")
            if isinstance(t, str):
                self.types[t] += 1
            if stories and o.get("post_id"):
                self.add_story(o)
            if t == "User" and o.get("id"):
                self.add_user(o)
            elif t == "Album" and o.get("id"):
                self.add_album(o)
            elif t == "Photo" and o.get("id"):
                self.add_photo(o)
            for k, v in o.items():
                if k != "attached_story":
                    profile_feed = embedded and k in {"timeline_list_feed_units", "profile_timeline_feed_units"}
                    self.walk(v, stories=stories or profile_feed, embedded=embedded)
        elif isinstance(o, list):
            for it in o:
                self.walk(it, stories=stories, embedded=embedded)

    def add_story(self, o):
        pid = str(o["post_id"])
        d = self.stories.setdefault(pid, {"post_id": pid, "photos": {}, "videos": []})
        ts = o.get("creation_time")
        if isinstance(ts, int) and ts > 1_000_000_000:
            d["ts"] = ts
        if isinstance(o.get("id"), str) and not d.get("node_id"):
            d["node_id"] = o["id"]
        url = o.get("permalink_url") or o.get("wwwURL")
        if url and not d.get("url"):
            d["url"] = url
        txt = deep_message(o)
        if txt and not d.get("text"):
            d["text"] = txt
        att = o.get("attached_story")
        if isinstance(att, dict) and not d.get("shared_text"):
            d["shared_text"] = deep_message(att) or ""
        actors = o.get("actors")
        if isinstance(actors, list) and actors and isinstance(actors[0], dict):
            actor = actors[0]
            if not d.get("author"):
                d["author"] = actor.get("name")
            keys = fb_keys(actor.get("url") or "", profile_only=True)
            if actor.get("id"):
                keys.add(str(actor["id"]))
            d.setdefault("author_keys", set()).update(keys)
        media_in(o, d["photos"], d["videos"])
        for key, field in (("reaction_count", "reactions"), ("share_count", "shares")):
            c = count_of(find_val(o, key))
            if c is not None and d.get(field) is None:
                d[field] = c
        ci = find_val(o, "comment_rendering_instance")
        c = count_of(ci.get("comments")) if isinstance(ci, dict) else None
        if c is None:
            c = count_of(find_val(o, "comment_count"))
        if c is not None and d.get("comments") is None:
            d["comments"] = c

    def add_user(self, o):
        u = self.users.setdefault(str(o["id"]), {})
        for k, v in o.items():
            if isinstance(v, (str, int, float, bool)) and k not in u and len(str(v)) < 300:
                u[k] = v
        for k in ("profile_picture", "profilePicLarge", "profilePicMedium", "cover_photo"):
            v = o.get(k)
            if isinstance(v, dict) and k not in u:
                uri = find_val(v, "uri")
                if uri:
                    u[k] = uri

    def add_album(self, o):
        title = o.get("title")
        title = title.get("text") if isinstance(title, dict) else (title or o.get("name"))
        key = album_key(o["id"], o.get("url"))
        a = self.albums.setdefault(key, {"id": key})
        if title and not a.get("title"):
            a["title"] = title
        if o.get("url") and not a.get("url"):
            a["url"] = o["url"]

    def add_photo(self, o):
        uri = best_image(o)
        pid = str(o["id"])
        p = self.photos.setdefault(pid, {"id": pid})
        if uri and (not p.get("uri")):
            p["uri"] = uri
        cap = o.get("accessibility_caption")
        if cap and not p.get("caption"):
            p["caption"] = cap
        if o.get("url") and not p.get("url"):
            p["url"] = o["url"]
        if isinstance(o.get("creation_time"), int) and not p.get("ts"):
            p["ts"] = o["creation_time"]


# --------------------------------------------------------------- PAGE LOGIC
def attach(page, col):
    def on_response(resp):
        u = resp.url
        if "facebook.com" not in u:
            return
        if resp.status in (401, 403, 429):
            col.blocked = True
            return
        if "graphql" not in u:
            return
        try:
            name = resp.request.headers.get("x-fb-friendly-name", "?")
            text = resp.text()
        except Exception:
            return
        col.names[name] += 1
        col.feed_text(text, stories=not col.timeline or name.startswith("ProfileCometTimelineFeed"))
    page.on("response", on_response)


def feed_html(page, col):
    try:
        scripts = page.eval_on_selector_all(
            'script[type="application/json"]', "els => els.map(e => e.textContent)")
    except Exception:
        return
    for s in scripts:
        if s and "__typename" in s:
            col.feed_text(s, stories=not col.timeline, embedded=col.timeline)


def open_page(page, col, url, *, profile=False, album=False):
    response = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if response and response.status in (401, 403, 429):
        page.close()
        raise Blocked(f"got HTTP {response.status} from Facebook")
    if not looks_blocked(page):
        try:
            page.wait_for_function("""() => {
                const content = document.querySelector('[role="main"], main');
                return content && content.getAttribute("aria-busy") !== "true" && content.innerText.trim().length > 0;
            }""", timeout=10000)
        except PlaywrightTimeoutError:
            pass
        if not col.blocked and not looks_blocked(page):
            keys = verified_profile_keys(page, url) if profile else set()
            if album:
                target, arrived = urlparse(url), urlparse(page.url)
                host = arrived.hostname or ""
                if not ((host == "facebook.com" or host.endswith(".facebook.com"))
                        and arrived.path.rstrip("/") == target.path.rstrip("/")
                        and parse_qs(arrived.query).get("set") == parse_qs(target.query).get("set")):
                    raise ProfileAccess("profile_unavailable", "This Facebook album is unavailable.")
            feed_html(page, col)
            return keys
    page.close()
    raise Blocked(f"login wall / block at {page.url} - run --login again or wait 24-48h")


def main_text(page, limit):
    for sel in ('[role="main"]', "body"):
        try:
            return page.inner_text(sel, timeout=6000)[:limit]
        except Exception:
            continue
    return ""


def profile_access_notice(text):
    for line in text.splitlines():
        line = " ".join(line.casefold().replace("’", "'").split()).strip(". !")
        if line in {"this profile is locked", "this profile has been locked", "this profile is locked on facebook",
                    "ce profil est verrouillé", "هذا الملف الشخصي مقفل"} or re.fullmatch(
                        r".+ (?:locked (?:their|his|her) profile|a verrouillé son profil)", line
                    ):
            return "profile_locked", "This Facebook profile is locked."
        if line in {"this profile is private", "ce profil est privé", "هذا الملف الشخصي خاص"} or re.fullmatch(
            r"only friends can see what .+ shares on (?:their|his|her) profile", line
        ):
            return "profile_private", "This Facebook profile is private."
        if line in {"this content isn't available right now", "this page isn't available right now",
                    "ce contenu n'est pas disponible actuellement", "cette page n'est pas disponible actuellement",
                    "ce contenu n'est pas disponible pour le moment"}:
            return "profile_unavailable", "This Facebook profile is unavailable."
    return None


def verified_profile_keys(page, expected_url):
    expected = fb_keys(expected_url, profile_only=True)
    current = fb_keys(page.url, profile_only=True)
    if not expected or not current:
        raise ProfileAccess("profile_unavailable", "This Facebook profile is unavailable.")
    metadata = page.locator('meta[property="og:url"], meta[property="al:android:url"], meta[property="al:ios:url"]')
    canonical = set()
    for value in metadata.evaluate_all("tags => tags.map(tag => tag.content)"):
        deep_link = re.fullmatch(r"fb://profile/(\d+)(?:[?#].*)?", value)
        canonical.update({deep_link[1]} if deep_link else fb_keys(value, profile_only=True))
    if not (expected & (current | canonical)):
        raise ProfileAccess("profile_unavailable", "This Facebook profile is unavailable.")
    return expected | current | canonical


def profile_story(story, keys):
    author_keys = story.get("author_keys") or set()
    if author_keys:
        return bool(author_keys & keys)
    return bool(fb_keys(story.get("url") or "") & keys or decode_uid(story.get("node_id")) in keys)


def scroll_loop(page, col, count_fn, max_scrolls, stop_fn=None, on_count=None):
    stall = 0
    last = count_fn()
    next_long = random.randint(*LONG_PAUSE_EVERY)
    for i in range(1, max_scrolls + 1):
        if col.blocked:
            page.close()
            raise Blocked("got HTTP 401/403/429 from Facebook")
        if stop_fn and stop_fn():
            return f"stop condition reached after {i - 1} scrolls"
        human_scroll(page)
        sleep(SCROLL_PAUSE)
        if i >= next_long:
            sleep(LONG_PAUSE)
            next_long = i + random.randint(*LONG_PAUSE_EVERY)
            if looks_blocked(page):
                page.close()
                raise Blocked("block / login wall detected while scrolling")
        n = count_fn()
        if on_count and n != last:
            on_count(n)
        stall = stall + 1 if n == last else 0
        last = n
        if stall >= END_OF_FEED_CONFIRMATIONS:
            sleep((6, 12))
            if count_fn() == last:
                return "end of feed"
            stall = 0
        if i % 10 == 0:
            print(f"    ... {i} scrolls, {last} items")
    return f"hit {max_scrolls}-scroll cap"


def decode_uid(node_id):
    """Story ids are base64 of 'S:_I<profile id>:<post>:<post>'."""
    try:
        raw = base64.b64decode(node_id + "=" * (-len(node_id) % 4)).decode()
        m = re.search(r"_I(\d+):", raw)
        return m.group(1) if m else None
    except Exception:
        return None


# ------------------------------------------------------------------ PHASES
def run_timeline(ctx, base, debug):
    report_progress("timeline", "Opening your confirmed Facebook profile", 15)
    col = Collector(timeline=True)
    page = new_page(ctx)
    attach(page, col)
    print(f"[+] Opening profile {base}")
    try:
        keys = open_page(page, col, base, profile=True)
        intro_text = page.evaluate(r"""() => {
            const main = document.querySelector('[role="main"], main');
            if (!main) return '';
            const posts = '[role="feed"], [role="article"], [data-pagelet^="FeedUnit"]';
            const text = (node) => {
                if (node.matches(posts)) return '';
                if (!node.querySelector(posts)) return node.innerText || '';
                return Array.from(node.children, text).join('\n');
            };
            return text(main).slice(0, 3000);
        }""")
        if notice := profile_access_notice(intro_text):
            raise ProfileAccess(*notice)

        def timed_stories():
            if not (keys & fb_keys(page.url, profile_only=True)):
                raise ProfileAccess("profile_unavailable", "This Facebook profile is unavailable.")
            keys.update(str(user_id) for user_id, user in col.users.items()
                        if keys & fb_keys(user.get("url") or "", profile_only=True))
            return [story for story in col.stories.values() if story.get("ts") and profile_story(story, keys)]

        reason = "skipped"
        if GET_POSTS:
            report_progress("timeline", "Reading your Facebook timeline", 20)

            def stop():
                return START_DATE and sum(datetime.fromtimestamp(s["ts"], tz=UAE) < START_DATE for s in timed_stories()) >= 3

            reason = scroll_loop(page, col, lambda: len(timed_stories()), MAX_POST_SCROLLS, stop,
                                 lambda count: report_progress("timeline", f"Reading your Facebook timeline ({count} posts found)", 25))
        col.stories = {story["post_id"]: story for story in timed_stories()}
    finally:
        if not page.is_closed():
            page.close()
    print(f"    [i] posts: {reason}")
    debug.append({"phase": "timeline", "stop": reason, "stories": len(col.stories),
                  "names": col.names.most_common(15), "types": col.types.most_common(40)})
    return col, intro_text, keys


def run_about(ctx, base):
    texts = {}
    for index, tab in enumerate(ABOUT_TABS):
        report_progress("profile_details", f"Reading profile details tab {index + 1} of {len(ABOUT_TABS)}", 35 + index * 3)
        col = Collector()
        page = new_page(ctx)
        attach(page, col)
        try:
            open_page(page, col, tab_url(base, tab), profile=True)
        except Blocked:
            raise
        except Exception as e:
            print(f"    [!] about tab {tab}: {e}")
            try:
                page.close()
            except Exception:
                pass
            continue
        texts[tab] = main_text(page, 8000)
        page.close()
        sleep(PAUSE_BETWEEN_PAGES)
    return texts


def merge_dom_albums(page, col):
    try:
        links = page.eval_on_selector_all(
            'a[href*="set=a."]', "els => els.map(e => ({href: e.href, text: e.innerText}))")
    except Exception:
        return
    for l in links:
        m = re.search(r"set=a\.(\d+)", l["href"])
        if not m:
            continue
        a = col.albums.setdefault(m.group(1), {"id": m.group(1)})
        a.setdefault("url", l["href"])
        lines = [x.strip() for x in (l["text"] or "").split("\n") if x.strip()]
        if lines and not a.get("title"):
            a["title"] = lines[0]
        if len(lines) > 1 and not a.get("card_text"):
            a["card_text"] = " | ".join(lines)


def merge_dom_photos(page, col, album_id):
    try:
        items = page.eval_on_selector_all(
            'a[href*="fbid="]',
            "els => els.map(e => ({href: e.href, src: (e.querySelector('img') || {}).src || ''}))")
    except Exception:
        return
    for it in items:
        m = re.search(r"fbid=(\d+)", it["href"])
        if not m or f"set=a.{album_id}" not in it["href"] or not it["src"]:
            continue
        p = col.photos.setdefault(m.group(1), {"id": m.group(1)})
        p.setdefault("uri", it["src"])
        p.setdefault("url", it["href"])


def download(ctx, uri, dest, *, downloaded=None, pause=None):
    if dest.is_file():
        if downloaded is not None:
            downloaded[uri] = dest
        return True

    cached = downloaded.get(uri) if downloaded is not None else None
    if cached and cached.is_file():
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cached, dest)
            return True
        except OSError:
            pass

    response = None
    try:
        response = ctx.request.get(uri, timeout=30000)
        if response.ok:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(response.body())
            if downloaded is not None:
                downloaded[uri] = dest
            return True
    except Exception:
        pass
    finally:
        if response is not None:
            response.dispose()
        if pause is not None:
            sleep(pause)
    return False


def ext_of(uri):
    path = uri.split("?")[0].lower()
    for e in (".png", ".webp", ".gif"):
        if path.endswith(e):
            return e
    return ".jpg"


def run_albums(ctx, base, out_dir, debug, downloaded):
    report_progress("albums", "Looking through your Facebook photo albums", 65)
    col = Collector()
    page = new_page(ctx)
    attach(page, col)
    try:
        open_page(page, col, tab_url(base, "photos_albums"), profile=True)
    except ProfileAccess:
        page.close()
        return [], []
    merge_dom_albums(page, col)

    def n_albums():
        merge_dom_albums(page, col)
        return len(col.albums)

    reason = scroll_loop(page, col, n_albums, MAX_ALBUM_LIST_SCROLLS)
    albums = list(col.albums.values())
    print(f"    [i] {len(albums)} albums found ({reason})")
    debug.append({"phase": "albums_list", "stop": reason, "albums": len(albums),
                  "names": col.names.most_common(15), "types": col.types.most_common(40)})
    page.close()

    all_photos = []
    for n, a in enumerate(albums[:MAX_ALBUMS], 1):
        total = min(len(albums), MAX_ALBUMS)
        report_progress("album_photos", f"Reading Facebook album {n} of {total}", 68 + 22 * (n - 1) // total)
        aid = a["id"]
        url = (f"https://www.facebook.com/media/set/?set=a.{aid}&type=3"
               if aid.isdigit() else a.get("url"))
        if not url:
            continue
        print(f"[+] Album {n}/{min(len(albums), MAX_ALBUMS)}: {a.get('title') or aid}")
        acol = Collector()
        page = new_page(ctx)
        attach(page, acol)
        try:
            open_page(page, acol, url, album=True)
        except ProfileAccess:
            page.close()
            continue
        merge_dom_photos(page, acol, aid)
        reason = scroll_loop(
            page, acol,
            lambda: (merge_dom_photos(page, acol, aid), len(acol.photos))[1],
            MAX_ALBUM_SCROLLS)
        page.close()
        photos = [p for p in acol.photos.values() if p.get("uri")]
        print(f"    [i] {len(photos)} photos ({reason})")
        debug.append({"phase": f"album_{aid}", "stop": reason, "photos": len(photos),
                      "names": acol.names.most_common(10), "types": acol.types.most_common(25)})

        folder = out_dir / "photos" / f"{safe_name(aid)}_{safe_name(a.get('title') or '')}"
        for p in photos:
            p["album_id"] = aid
            p["album_title"] = a.get("title") or ""
            p["local"] = ""
            if DOWNLOAD_PHOTOS:
                dest = folder / f"{safe_name(p['id'])}{ext_of(p['uri'])}"
                if download(ctx, p["uri"], dest, downloaded=downloaded, pause=(0.6, 1.8)):
                    p["local"] = str(dest.relative_to(out_dir))
            all_photos.append(p)
        a["photo_count"] = len(photos)
        if n < min(len(albums), MAX_ALBUMS):
            sleep(PAUSE_BETWEEN_ALBUMS)
    return albums, all_photos


# ------------------------------------------------------------------- OUTPUT
POST_FIELDS = ["post_id", "date", "author", "text", "shared_text", "url",
               "reactions", "comments", "shares", "photo_urls", "video_ids", "local_photos"]
ALBUM_FIELDS = ["id", "title", "url", "card_text", "photo_count"]
PHOTO_FIELDS = ["id", "album_id", "album_title", "url", "uri", "caption", "local"]


def build_profile(account, base, col, intro_text, keys, about):
    pid, user = next(((user_id, user) for user_id, user in col.users.items()
                      if user_id in keys or fb_keys(user.get("url") or "", profile_only=True) & keys), ("", None))
    profile = {"account": account, "input_url": base, "profile_id": pid}
    if user:
        for k in ("name", "url", "short_name", "gender", "is_verified",
                  "profile_picture", "profilePicLarge", "cover_photo"):
            if user.get(k) not in (None, ""):
                profile[k] = user[k]
    if not profile.get("name"):
        authors = Counter(x.get("author") for x in col.stories.values() if x.get("author"))
        if authors:
            profile["name"] = authors.most_common(1)[0][0]
    lines = [l.strip() for l in intro_text.split("\n") if l.strip()]
    profile["friends_followers"] = " | ".join(
        l for l in lines if re.search(r"(?i)\b(friends?|amis?|followers?|abonn)", l) and len(l) < 80)[:300]
    profile["header_text"] = intro_text[:1500]
    for tab, txt in about.items():
        profile[tab] = txt
    return profile


def save_xlsx(out_dir, account, profile, posts, albums, photos):
    tables = (("posts", POST_FIELDS, posts), ("albums", ALBUM_FIELDS, albums), ("photos", PHOTO_FIELDS, photos))
    json_outputs = {"profile": profile, **{name: rows for name, _, rows in tables}}
    for name, data in json_outputs.items():
        path = out_dir / f"{name}.json"
        temporary = path.with_suffix(".json.tmp")
        try:
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "profile"
    ws.append(["field", "value"])
    for k, v in profile.items():
        ws.append([k, v if isinstance(v, (int, float)) else str(v)[:32000]])
    for sheet, fields, rows in tables:
        w = wb.create_sheet(sheet)
        w.append(fields)
        for r in rows:
            values = [r.get(field, "") for field in fields]
            if sheet == "posts":
                values = ["" if value is None else value for value in values]
            w.append([value if isinstance(value, (int, float)) else str(value) for value in values])
    for w in wb.worksheets:
        for c in w[1]:
            c.font = Font(name="Arial", bold=True)
    path = out_dir / f"{safe_name(account)}.xlsx"
    wb.save(path)
    print(f"    -> saved {path}")


def scrape_account(ctx, account):
    base, username = account_info(account)
    out_dir = OUTPUT_DIR / safe_name(username)
    out_dir.mkdir(parents=True, exist_ok=True)
    debug = []
    downloaded = {}

    report_progress("profile", "Collecting the confirmed profile", 12)
    col, intro_text, keys = run_timeline(ctx, base, debug)

    about = {}
    if GET_ABOUT:
        sleep(PAUSE_BETWEEN_PAGES)
        about = run_about(ctx, base)
    profile = build_profile(account, base, col, intro_text, keys, about)

    # profile + cover picture: Facebook links expire after a few days, so keep the files (profile/ folder)
    if DOWNLOAD_PHOTOS:
        report_progress("profile_photos", "Saving your Facebook profile and cover photos", 50)
        saved = 0
        for key, filename in (("profile_picture", "profile_picture"), ("profilePicLarge", "profile_picture_large"),
                              ("cover_photo", "cover_photo")):
            uri = profile.get(key)
            if not uri:
                continue
            dest = out_dir / "profile" / f"{filename}{ext_of(uri)}"
            if download(ctx, uri, dest, downloaded=downloaded):
                profile[f"{key}_local"] = str(dest.relative_to(out_dir))
                saved += 1
        print(f"    [i] {saved} profile/cover picture(s) saved" if saved else "    [i] no profile/cover picture link was exposed by Facebook")

    # posts
    report_progress("saving_posts", "Preparing Facebook posts and saving their photos", 56)
    posts = []
    for s in col.stories.values():
        if not s.get("ts"):
            continue
        dt = datetime.fromtimestamp(s["ts"], tz=timezone.utc).astimezone(UAE)
        if START_DATE and dt < START_DATE:
            continue
        if END_DATE and dt > END_DATE:
            continue
        local = []
        if DOWNLOAD_PHOTOS:
            for i, (pid, uri) in enumerate(s["photos"].items(), 1):
                dest = out_dir / "post_photos" / f"{s['post_id']}_{i}{ext_of(uri)}"
                if download(ctx, uri, dest, downloaded=downloaded, pause=(0.4, 1.2)):
                    local.append(str(dest.relative_to(out_dir)))
        posts.append({
            "post_id": s["post_id"], "date": dt.strftime("%Y-%m-%d %H:%M:%S"),
            "author": s.get("author", ""), "text": (s.get("text") or "").replace("\n", " ").strip(),
            "shared_text": (s.get("shared_text") or "").replace("\n", " ").strip(),
            "url": s.get("url", ""), "reactions": s.get("reactions"),
            "comments": s.get("comments"), "shares": s.get("shares"),
            "photo_urls": " | ".join(s["photos"].values()),
            "video_ids": " | ".join(s["videos"]), "local_photos": " | ".join(local),
        })
    posts.sort(key=lambda r: r["date"], reverse=True)
    print(f"    [i] {len(posts)} posts kept (of {len(col.stories)} stories seen)")

    albums, photos = [], []
    if GET_ALBUMS:
        sleep(PAUSE_BETWEEN_PAGES)
        albums, photos = run_albums(ctx, base, out_dir, debug, downloaded)

    (out_dir / f"_debug_{safe_name(username)}.json").write_text(
        json.dumps(debug, ensure_ascii=False, indent=1), encoding="utf-8")

    if not posts and not albums and not profile.get("name"):
        print("    [!] nothing collected - NOT saving (so the account is retried). "
              f"Send me {out_dir / ('_debug_' + safe_name(username) + '.json')}")
        return False
    report_progress("building_workbook", "Putting Facebook results into the workbook", 95)
    save_xlsx(out_dir, username, profile, posts, albums, photos)
    report_progress("complete", "Facebook profile collection and workbook complete", 100)
    return True


# ------------------------------------------------- INTERACTIONS (comments on other people's posts)
# Input: post URLs supplied in the standalone scraper's interactions file.
# For each post we read the page and keep ONLY comments whose author link is the confirmed account.
# Nothing is kept for any other commenter.
_FB_RESERVED = {
    "photo", "photo.php", "watch", "groups", "pages", "share", "sharer", "sharer.php", "events", "story.php",
    "permalink.php", "reel", "reels", "stories", "hashtag", "people", "marketplace", "login", "plugins",
    "l.php", "public", "media", "video.php", "gaming", "help", "policies", "privacy", "search",
    "feed", "home", "me", "friends", "notifications", "messages", "saved", "bookmarks", "photos_albums",
}


def fb_keys(url, *, profile_only=False):
    """Identifiers that say whose account a facebook.com URL is (handle and/or numeric id)."""
    if not profile_only and url and ":" not in url:
        url = "https://www.facebook.com/" + url.lstrip("/")
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
    except (ValueError, AttributeError):
        return set()
    if parsed.scheme not in {"https", "http"} or parsed.username or not (host == "facebook.com" or host.endswith(".facebook.com")):
        return set()
    parts = [unquote(x).casefold() for x in parsed.path.split("/") if x]
    if not parts:
        return set()
    if profile_only and len(parts) > 1 and parts[-1] in {*ABOUT_TABS, "photos_albums", "photos"}:
        parts.pop()
    first = parts[0]
    if (first == "profile.php" and len(parts) == 1) or (not profile_only and first in {"story.php", "permalink.php"}):
        ident = parse_qs(parsed.query).get("id", [""])[0]
        return {ident} if ident.isascii() and ident.isdecimal() else set()
    if first == "people" and len(parts) == 3 and parts[-1].isascii() and parts[-1].isdecimal():
        return {parts[-1]}
    if first == "p" and len(parts) == 2:
        slug = parts[1]
        m = re.search(r"(\d{6,})$", slug)
        return {slug, m.group(1)} if m else {slug}
    if first in _FB_RESERVED or first in ABOUT_TABS or not re.fullmatch(r"[a-z0-9._-]+", first) or first.endswith(".php"):
        return set()
    return {first} if not profile_only or len(parts) == 1 else set()


INTERACTION_JS = r"""(args) => {
  const keys = new Set(args.keys);
  const reserved = new Set(args.reserved);
  const keyOf = (href) => {
    try {
      const u = new URL(href, location.href);
      if (!/(^|\.)facebook\.com$/i.test(u.hostname)) return [];
      const parts = u.pathname.split("/").filter(Boolean).map(decodeURIComponent);
      if (!parts.length) return [];
      const first = parts[0].toLowerCase();
      if (first === "profile.php") { const id = u.searchParams.get("id"); return id ? [id] : []; }
      if (first === "p" && parts.length > 1) { const slug = parts[1].toLowerCase(); const m = slug.match(/(\d{6,})$/); return m ? [slug, m[1]] : [slug]; }
      return reserved.has(first) ? [] : [first];
    } catch (e) { return []; }
  };
  const commentLabel = /^(comment|reply|commentaire|r[ée]ponse|تعليق|رد)/i;
  const articles = Array.from(document.querySelectorAll('[role="article"]'));
  const nested = (a) => !!a.parentElement && !!a.parentElement.closest('[role="article"]');
  const isComment = (a) => nested(a) || commentLabel.test(a.getAttribute("aria-label") || "");
  const post = articles.find((a) => !isComment(a)) || document.querySelector('[role="main"]') || document.body;
  const own = (root, a) => (a.closest('[role="article"]') || document.body) === root;
  const textWithout = (root) => {
    let t = root.innerText || "";
    root.querySelectorAll('[role="article"]').forEach((n) => { if (n !== root) t = t.replace(n.innerText || "", ""); });
    return t.trim();
  };
  const imgs = (root, minWidth) => Array.from(root.querySelectorAll("img"))
    .filter((i) => (root === document.body || (i.closest('[role="article"]') || document.body) === root || root === post))
    .filter((i) => /^https:/i.test(i.src || "") && (i.naturalWidth || i.width || 0) >= minWidth && !/emoji|static\.xx|rsrc\.php/i.test(i.src))
    .map((i) => i.src).filter((v, idx, arr) => arr.indexOf(v) === idx).slice(0, 10);

  const postAuthor = Array.from(post.querySelectorAll("a[href]")).find((a) => keyOf(a.href).length && (a.innerText || "").trim());
  const comments = [];
  for (const art of articles) {
    if (!isComment(art)) continue;
    const links = Array.from(art.querySelectorAll("a[href]")).filter((a) => own(art, a));
    const author = links.find((a) => keyOf(a.href).length && (a.innerText || "").trim());
    if (!author || !keyOf(author.href).some((k) => keys.has(k))) continue;   // only the confirmed account
    const stamp = links.find((a) => /comment_id=|reply_comment_id=/.test(a.href));
    comments.push({
      author: (author.innerText || "").trim(),
      raw: textWithout(art).slice(0, 4000),
      url: stamp ? stamp.href : "",
      time: stamp ? (stamp.innerText || "").trim() : "",
      images: Array.from(art.querySelectorAll("img")).filter((i) => (i.closest('[role="article"]') || document.body) === art)
        .filter((i) => /^https:/i.test(i.src || "") && (i.naturalWidth || i.width || 0) >= 120 && !/emoji|static\.xx|rsrc\.php/i.test(i.src))
        .map((i) => i.src).slice(0, 5),
    });
  }
  return {
    finalUrl: location.href,
    postAuthor: postAuthor ? (postAuthor.innerText || "").trim() : "",
    postAuthorUrl: postAuthor ? postAuthor.href : "",
    postByChosen: !!postAuthor && keyOf(postAuthor.href).some((k) => keys.has(k)),
    postText: textWithout(post).slice(0, 6000),
    postImages: imgs(post, 200),
    comments,
  };
}"""

_ACTION_WORDS = {"like", "reply", "share", "edited", "author", "top fan", "j'aime", "j’aime", "répondre", "partager",
                 "modifié", "أعجبني", "رد", "مشاركة", "تم التعديل", "see translation", "voir la traduction"}
_TIME_RE = re.compile(r"^\d+\s*(s|sec|m|min|h|hr|hrs|d|j|w|sem|y|an|ans|mo|mos|mois)\.?$", re.I)


def clean_comment(raw, author):
    lines = [l.strip() for l in raw.split("\n") if l.strip()]
    if lines and lines[0].strip().lower() == (author or "").strip().lower():
        lines = lines[1:]
    kept = [l for l in lines if l.lower() not in _ACTION_WORDS and not _TIME_RE.match(l) and l != "·"]
    return " ".join(kept).strip()


def expand_comments(page):
    """Best effort: choose 'All comments' and open 'view more comments / replies' (English, French, Arabic)."""
    try:
        sort = page.locator('div[role="button"], span[role="button"]').filter(
            has_text=re.compile(r"^(most relevant|top comments|pertinents|les plus pertinents|الأكثر ملاءمة)", re.I)).first
        if sort.count():
            sort.click(timeout=2500)
            time.sleep(random.uniform(0.8, 1.6))
            page.locator('[role="menuitem"], div[role="menuitemradio"]').filter(
                has_text=re.compile(r"all comments|tous les commentaires|كل التعليقات", re.I)).first.click(timeout=2500)
            time.sleep(random.uniform(1.5, 3.0))
    except Exception:
        pass
    pattern = re.compile(r"(view|see|show|afficher|voir)\b.*(comment|repl|r[ée]pons)|more comments|plus de commentaires|عرض.*(تعليق|رد)", re.I)
    clicks = 0
    for _ in range(8):
        try:
            buttons = page.locator('div[role="button"], span[role="button"]').filter(has_text=pattern)
            n = buttons.count()
        except Exception:
            break
        progressed = False
        for i in range(min(n, 6)):
            try:
                buttons.nth(i).click(timeout=2500)
                clicks += 1
                progressed = True
                time.sleep(random.uniform(1.2, 2.5))
            except Exception:
                pass
        if not progressed:
            break
        human_scroll(page)
    return clicks


def save_interactions(out_dir, rows):
    (out_dir / "interactions.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["source_url", "status", "post_author", "post_author_url", "post_text", "post_images_local",
              "comment_text", "comment_time", "comment_url", "comment_images_local", "post_images", "comment_images", "comment_raw"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "interactions"
    ws.append(fields)
    for r in rows:
        ws.append([("\n".join(r.get(f)) if isinstance(r.get(f), list) else str(r.get(f, "") or ""))[:32000] for f in fields])
    wb.save(out_dir / "interactions.xlsx")


def run_interactions(ctx, urls, by, out_dir):
    keys = fb_keys(by)
    if not keys:
        print("[!] interactions: cannot tell which account the posts must belong to; skipped")
        return []
    urls = list(dict.fromkeys(urls))[:MAX_INTERACTION_POSTS]
    out_dir.mkdir(parents=True, exist_ok=True)
    photos_dir = out_dir / "interaction_photos"
    rows = []
    for n, url in enumerate(urls, 1):
        report_progress("interactions", f"Reading post {n} of {len(urls)} for comments by the confirmed profile",
                        91 + round(8 * n / max(1, len(urls))))
        print(f"    [{n}/{len(urls)}] {url}")
        row = {"source_url": url, "status": "unavailable"}
        col = Collector()
        page = new_page(ctx)
        attach(page, col)
        try:
            open_page(page, col, url)
            human_scroll(page)
            sleep(SCROLL_PAUSE)
            expand_comments(page)
            data = page.evaluate(INTERACTION_JS, {"keys": sorted(keys), "reserved": sorted(_FB_RESERVED)})
            post_local = []
            if DOWNLOAD_PHOTOS:
                for k, uri in enumerate(data["postImages"], 1):
                    dest = photos_dir / f"{n:03d}_post_{k}{ext_of(uri)}"
                    if download(ctx, uri, dest):
                        post_local.append(str(dest.relative_to(out_dir)))
            base = {"source_url": url, "final_url": data["finalUrl"], "post_author": data["postAuthor"],
                    "post_author_url": data["postAuthorUrl"], "post_text": data["postText"],
                    "post_images": data["postImages"], "post_images_local": post_local}
            if data["comments"]:
                for c, comment in enumerate(data["comments"], 1):
                    local = []
                    if DOWNLOAD_PHOTOS:
                        for k, uri in enumerate(comment["images"], 1):
                            dest = photos_dir / f"{n:03d}_comment_{c}_{k}{ext_of(uri)}"
                            if download(ctx, uri, dest):
                                local.append(str(dest.relative_to(out_dir)))
                    rows.append({**base, "status": "comment_by_chosen", "comment_author": comment["author"],
                                 "comment_text": clean_comment(comment["raw"], comment["author"]),
                                 "comment_raw": comment["raw"], "comment_time": comment["time"],
                                 "comment_url": comment["url"], "comment_images": comment["images"],
                                 "comment_images_local": local})
            else:
                rows.append({**base, "status": "post_by_chosen" if data["postByChosen"] else "no_comment_by_chosen_found"})
        except Blocked:
            rows.append({**row, "status": "stopped_facebook_block"})
            save_interactions(out_dir, rows)
            raise
        except Exception as e:
            rows.append({**row, "error": str(e)[:200]})
        finally:
            try:
                page.close()
            except Exception:
                pass
        save_interactions(out_dir, rows)   # keep partial results if the run is interrupted
        if n < len(urls):
            sleep(PAUSE_BETWEEN_POSTS)
    hits = sum(1 for r in rows if r["status"] == "comment_by_chosen")
    print(f"[+] interactions: {hits} comment(s) by the confirmed account in {len(urls)} post(s)")
    return rows


def main(accounts, interactions=None, by=None):
    todo = []
    for a in accounts:
        _, username = account_info(a)
        if not (OUTPUT_DIR / safe_name(username) / f"{safe_name(username)}.xlsx").exists():
            todo.append(a)
    print(f"[+] {len(todo)} accounts left, max {MAX_ACCOUNTS_PER_RUN} this run")
    report_progress("launching_browser", "Launching visible Facebook Chrome profile", 5)
    random.shuffle(todo)

    proc = start_chrome(headless=HEADLESS)
    done_now = 0
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
        report_progress("connected", "Connected to the Facebook browser session", 10)
        ctx = browser.contexts[0]
        ctx.add_cookies(load_cookies())
        global UA_OVERRIDE
        if HEADLESS:
            try:
                info = json.load(urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version"))
                UA_OVERRIDE = info["User-Agent"].replace("HeadlessChrome", "Chrome")
            except Exception:
                UA_OVERRIDE = None
        blocked_now = False
        try:
            for account in todo[:MAX_ACCOUNTS_PER_RUN]:
                try:
                    scrape_account(ctx, account)
                    done_now += 1
                except ProfileAccess as e:
                    report_progress(e.state, str(e), 100)
                    print(f"[!] {e}")
                    done_now += 1
                except Blocked as e:
                    report_progress("platform_blocked", "Facebook stopped the profile scan at a login wall or access restriction.", 100)
                    print(f"\n[!] STOPPED: {e}\n    Do NOT retry now. Open Facebook manually, "
                          f"resolve any prompt, and wait 24-48h before running again.")
                    blocked_now = True
                    break
                except Exception as e:
                    print(f"[!] Error on {account}: {e}")
                if done_now < min(len(todo), MAX_ACCOUNTS_PER_RUN) and not interactions:
                    pause = random.uniform(*PAUSE_BETWEEN_ACCOUNTS)
                    print(f"    waiting {pause:.0f}s...\n")
                    time.sleep(pause)
            # comments by the confirmed account on other people's posts (same browser session)
            target = by or (accounts[0] if accounts else None)
            if interactions and target and not blocked_now:
                sleep(PAUSE_BETWEEN_PAGES)
                try:
                    run_interactions(ctx, interactions, target, OUTPUT_DIR / safe_name(account_info(target)[1]))
                except Blocked as e:
                    print(f"\n[!] STOPPED while reading posts: {e}")
                except Exception as e:
                    print(f"[!] Error while reading posts: {e}")
        finally:
            try:
                browser.close()
            except Exception:
                pass
            proc.terminate()
    left = [a for a in accounts
            if not (OUTPUT_DIR / safe_name(account_info(a)[1]) / f"{safe_name(account_info(a)[1])}.xlsx").exists()]
    print(f"[+] Done. Remaining accounts: {left if left else 'none'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--login", action="store_true")
    parser.add_argument("--account", help="Scrape only this manually confirmed account")
    parser.add_argument("--interactions-file", help="JSON list of Facebook post URLs: keep only the comments written by --by")
    parser.add_argument("--by", help="Confirmed account whose comments are wanted (defaults to --account)")
    args = parser.parse_args()
    if args.login:
        do_login()
    else:
        if not args.account or not args.account.strip():
            parser.error("--account is required unless you use --login")
        posts = json.loads(Path(args.interactions_file).read_text(encoding="utf-8")) if args.interactions_file else None
        main([args.account.strip()], posts, args.by)
