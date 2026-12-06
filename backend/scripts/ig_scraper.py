"""Collect a confirmed Instagram profile using a manually saved browser session."""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
COOKIES = ROOT / "ig_cookies.json"
LOGIN_PROFILE = ROOT / "ig_chrome_profile"
ORIGIN = "https://www.instagram.com"
RESERVED = {"accounts", "challenge", "direct", "explore", "p", "reel", "reels", "stories", "tv",
            "api", "web", "developer", "about", "legal", "privacy", "terms"}
FORMATS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
           "image/avif": ".avif", "image/gif": ".gif"}
MAX_IMAGE_BYTES = 25 * 1024 * 1024


class ProfileUnavailable(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


def instagram_host(host):
    return host == "instagram.com" or host.endswith(".instagram.com")


def account_name(value):
    if "://" not in value:
        value = f"{ORIGIN}/{value.lstrip('@')}/"
    url = urlparse(value)
    username = unquote(url.path.strip("/")).casefold()
    if (url.scheme != "https" or not instagram_host(url.hostname or "") or url.username
            or username in RESERVED or not re.fullmatch(r"[a-z0-9._]{1,30}", username)):
        raise ValueError("Enter a valid Instagram profile URL.")
    return username


def write_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def report(phase, message, percentage):
    if path := os.environ.get("IG_SCRAPER_PROGRESS_FILE"):
        try:
            write_json(Path(path), {"phase": phase, "message": message, "percentage": percentage})
        except OSError:
            pass


def launch(playwright, *, headless):
    try:
        return playwright.chromium.launch(channel="chrome", headless=headless)
    except BrowserError as error:
        if "not found" not in str(error).lower() and "doesn't exist" not in str(error).lower():
            raise
        return playwright.chromium.launch(headless=headless)


def authenticated(cookies):
    return any(
        isinstance(cookie, dict) and cookie.get("name") == "sessionid" and cookie.get("value")
        and instagram_host(cookie.get("domain", "").lstrip("."))
        for cookie in cookies
    )


def find_chrome():
    paths = [
        Path(directory) / "Google/Chrome/Application/chrome.exe"
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
        if (directory := os.environ.get(key))
    ]
    paths.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    return next((str(path) for path in paths if path.is_file()), None) or shutil.which("google-chrome") or shutil.which("chrome")


def chrome_debug_endpoint(data_directory):
    port, path, *_ = (data_directory / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()
    if not port.isascii() or not port.isdecimal() or not 0 < int(port) <= 65535:
        raise ValueError("Invalid Chrome debugging port.")
    if not re.fullmatch(r"/devtools/browser/[0-9a-f-]+", path, re.I):
        raise ValueError("Invalid Chrome debugging address.")
    return f"ws://127.0.0.1:{port}{path}"


def start_login_chrome(profile):
    chrome = find_chrome()
    if not chrome:
        raise SystemExit("Google Chrome could not be found.")
    profile.mkdir(parents=True, exist_ok=True)
    try:
        previous_endpoint = chrome_debug_endpoint(profile)
    except (OSError, ValueError):
        previous_endpoint = None
    process = subprocess.Popen([
        chrome, f"--user-data-dir={profile}", "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
        f"{ORIGIN}/accounts/login/",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and process.poll() is None:
            try:
                endpoint = chrome_debug_endpoint(profile)
                if endpoint != previous_endpoint:
                    return process, endpoint
            except (OSError, ValueError):
                pass
            time.sleep(0.2)
        raise SystemExit("The Instagram sign-in window could not connect. Close any previous Instagram setup window and retry.")
    except BaseException:
        if process.poll() is None:
            process.terminate()
        raise


def instagram_cookies(browser):
    matches = []
    for context in browser.contexts:
        for page in context.pages:
            url = urlparse(page.url)
            if url.scheme == "https" and instagram_host(url.hostname or "") and url.path in {"", "/"}:
                matches.append((context, page))
                break
    if not matches:
        raise ValueError("Open the Instagram home page in the Chrome profile you want to connect.")
    if len(matches) > 1:
        raise ValueError("Instagram is open in multiple Chrome profiles. Leave its home page open in the profile you want to connect.")

    context, page = matches[0]
    debugger = context.new_cdp_session(page)
    try:
        response = debugger.send("Network.getCookies", {"urls": [ORIGIN + "/"]})
    finally:
        debugger.detach()
    fields = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite")
    return [
        {key: cookie[key] for key in fields if key in cookie}
        for cookie in response["cookies"]
        if instagram_host(cookie.get("domain", "").lstrip(".")) and not cookie.get("partitionKey")
    ]


def login():
    process, endpoint = start_login_chrome(LOGIN_PROFILE)
    try:
        with sync_playwright() as playwright:
            browser = None
            while True:
                input("Sign in in the Chrome window. When you see your Instagram home page, leave Chrome open and press Enter here. ")
                try:
                    if browser is None:
                        browser = playwright.chromium.connect_over_cdp(endpoint, timeout=5_000)
                    cookies = instagram_cookies(browser)
                except BrowserError as error:
                    raise SystemExit("Could not connect to the Instagram sign-in window. Keep it open until the session is saved.") from error
                except ValueError:
                    print("Instagram sign-in is still pending.")
                    continue
                if not authenticated(cookies):
                    print("Instagram sign-in is still pending.")
                    continue
                write_json(COOKIES, cookies)
                try:
                    browser.new_browser_cdp_session().send("Browser.close")
                except BrowserError:
                    pass
                break
        print("Instagram sign-in saved locally.")
    finally:
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()


def image_url(value):
    if not isinstance(value, str):
        return None
    try:
        url = urlparse(value)
        host = url.hostname or ""
        port = url.port
    except ValueError:
        return None
    return value if url.scheme == "https" and not url.username and port in (None, 443) and any(
        host == domain or host.endswith("." + domain) for domain in ("cdninstagram.com", "fbcdn.net")
    ) else None


def best_image(node):
    versions = node.get("image_versions2") or {}
    candidates = versions.get("candidates", []) if isinstance(versions, dict) else []
    candidates = [row for row in candidates if isinstance(row, dict) and image_url(row.get("url"))]
    if candidates:
        return max(candidates, key=lambda row: row.get("width", 0) if isinstance(row.get("width"), int) else 0)["url"]
    return next((url for key in ("display_url", "thumbnail_src") if (url := image_url(node.get(key)))), None)


def edges(value):
    return (node for row in (value or {}).get("edges", []) if isinstance(row, dict)
            and isinstance(node := row.get("node"), dict)) if isinstance(value, dict) else iter(())


def count(node, key, connection=None):
    value = node.get(key)
    if not isinstance(value, int) and connection:
        related = node.get(connection)
        value = related.get("count") if isinstance(related, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def post_code(url):
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    match = re.fullmatch(r"/(?:p|reel|tv)/([A-Za-z0-9_-]{1,64})/?", parsed.path)
    return match[1] if match and parsed.scheme == "https" and not parsed.username and instagram_host(parsed.hostname or "") else None


class InstagramProfile:
    def __init__(self, username):
        self.username = username
        self.profile = {"username": username, "url": f"{ORIGIN}/{username}/"}
        self.posts = {}
        self.grid = {}
        self.owned = set()
        self.foreign = set()
        self.status = None

    def read_profile(self, user):
        avatar = user.get("hd_profile_pic_url_info")
        avatar_url = image_url(avatar.get("url")) if isinstance(avatar, dict) else None
        fields = {
            "profile_id": user.get("pk") or user.get("id"),
            "name": user.get("full_name"),
            "bio": user.get("biography"),
            "category": user.get("category_name") or user.get("category"),
            "external_url": user.get("external_url"),
            "private": user.get("is_private"),
            "verified": user.get("is_verified"),
            "followers": count(user, "follower_count", "edge_followed_by"),
            "following": count(user, "following_count", "edge_follow"),
            "post_count": count(user, "media_count", "edge_owner_to_timeline_media"),
            "profile_picture": avatar_url or image_url(user.get("profile_pic_url_hd")) or image_url(user.get("profile_pic_url")),
        }
        links = [item.get("url") for item in (user.get("bio_links") or []) if isinstance(item, dict) and item.get("url")]
        if links:
            fields["bio_links"] = links
        self.profile.update({key: value for key, value in fields.items() if value not in (None, "")})

    def ingest(self, data, own_timeline=False):
        if isinstance(data, list):
            for value in data:
                self.ingest(value, own_timeline)
            return
        if not isinstance(data, dict):
            return
        username = data.get("username")
        own_user = isinstance(username, str) and username.casefold() == self.username
        if own_user:
            self.read_profile(data)
        code = data.get("code") or data.get("shortcode")
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", code) and any(
            key in data for key in ("taken_at", "taken_at_timestamp", "caption", "edge_media_to_caption",
                                    "image_versions2", "display_url", "carousel_media", "media_type")
        ):
            owner = data.get("user") or data.get("owner")
            owner = owner if isinstance(owner, dict) else {}
            owner_name = str(owner.get("username") or "").casefold()
            owner_id = str(owner.get("pk") or owner.get("id") or "")
            own_id = str(self.profile.get("profile_id") or "")
            if (owner_name and owner_name != self.username) or (owner_id and own_id and owner_id != own_id):
                if code not in self.owned:
                    self.foreign.add(code)
                return
            if own_timeline or owner_name == self.username or bool(owner_id and owner_id == own_id):
                self.owned.add(code)
            self.read_post(code, data)
            return
        for key, value in data.items():
            timeline = own_user and key in {"edge_owner_to_timeline_media", "edge_felix_video_timeline"}
            self.ingest(value, own_timeline or timeline)

    def read_post(self, code, node):
        caption = node.get("caption")
        if isinstance(caption, dict):
            caption = caption.get("text")
        if not isinstance(caption, str):
            caption = next((value.get("text") for value in edges(node.get("edge_media_to_caption"))), None)
        if caption is None and ("caption" in node or "edge_media_to_caption" in node):
            caption = ""
        stamp = node.get("taken_at") or node.get("taken_at_timestamp")
        try:
            date = datetime.fromtimestamp(int(stamp), timezone.utc).isoformat() if stamp else None
        except (ValueError, TypeError, OSError, OverflowError):
            date = None
        children = node.get("carousel_media") or list(edges(node.get("edge_sidecar_to_children")))
        images = [url for item in (children or [node]) if isinstance(item, dict) and (url := best_image(item))]
        kind = "Reel" if node.get("product_type") == "clips" else "Carousel" if children else (
            "Video" if node.get("is_video") or node.get("media_type") == 2 else None
        )
        location = node.get("location")
        fields = {
            "caption": caption, "date": date, "kind": kind,
            "likes": count(node, "like_count", "edge_liked_by"),
            "comments": count(node, "comment_count", "edge_media_to_comment"),
            "views": count(node, "play_count", "edge_video_view_count"),
            "location": location.get("name") if isinstance(location, dict) else None,
            "accessibility_text": node.get("accessibility_caption"),
        }
        post = self.posts.setdefault(code, {"code": code})
        post.update({key: value for key, value in fields.items() if value is not None and (value != "" or key not in post)})
        if len(images) >= len(post.get("image_urls", [])) and images:
            post["image_urls"] = images

    def collect_response(self, response):
        url = urlparse(response.url)
        if not instagram_host(url.hostname or "") or not ("/graphql/" in url.path or url.path.startswith("/api/v1/")):
            return
        if response.status in {401, 403, 429} and ("/graphql/" in url.path or url.path.startswith(
            ("/api/v1/feed/", "/api/v1/users/", "/api/v1/media/", "/api/v1/clips/")
        )):
            self.status = "login_required" if response.status == 401 else "unavailable"
            return
        if "json" in response.headers.get("content-type", ""):
            try:
                self.ingest(response.json())
            except (ValueError, BrowserError):
                pass

    def grid_snapshot(self, page):
        snapshot = page.evaluate("""() => {
          const main = document.querySelector('main, [role="main"]');
          const meta = (name) => document.querySelector('meta[property="' + name + '"]')?.content;
          return {
            title: meta('og:title'),
            description: meta('og:description'),
            picture: meta('og:image'),
            posts: Array.from(main?.querySelectorAll('a[href]') ?? [], link => {
              const image = link.querySelector('img');
              return { url: link.href, image: image?.currentSrc || image?.src, alt: image?.alt };
            }),
            reels: Array.from(main?.querySelectorAll('a[href]') ?? [], link => link.pathname)
              .some(path => /^\\/[^/]+\\/reels\\/?$/.test(path)),
          };
        }""")
        if snapshot.get("description"):
            self.profile.setdefault("summary", snapshot["description"])
        if snapshot.get("title"):
            name = re.match(r"^(.+?) \(@[a-z0-9._]+\)", snapshot["title"], re.I)
            if name:
                self.profile.setdefault("name", name[1])
        if picture := image_url(snapshot.get("picture")):
            self.profile.setdefault("profile_picture", picture)
        for anchor in snapshot["posts"]:
            code = post_code(anchor["url"])
            if code and (code not in self.grid or not self.grid[code].get("image")):
                self.grid[code] = anchor
        return snapshot["reels"]

    def records(self):
        records = []
        for code in dict.fromkeys([*self.grid, *(code for code in self.posts if code in self.owned)]):
            if code in self.foreign and code not in self.owned:
                continue
            post = dict(self.posts.get(code, {"code": code}))
            anchor = self.grid.get(code, {})
            reel = post.get("kind") == "Reel" or urlparse(anchor.get("url", "")).path.startswith("/reel/")
            post["kind"] = post.get("kind") or ("Reel" if reel else "Post")
            post["url"] = f"{ORIGIN}/{'reel' if reel else 'p'}/{code}/"
            if not post.get("image_urls") and (image := image_url(anchor.get("image"))):
                post["image_urls"] = [image]
            if "accessibility_text" not in post and anchor.get("alt"):
                post["accessibility_text"] = anchor["alt"]
            records.append(post)
        return sorted(records, key=lambda post: post.get("date") or "", reverse=True)


def check_page(page, collector, expected_path):
    url = urlparse(page.url)
    path = url.path.rstrip("/")
    expected = expected_path.rstrip("/")
    if path.casefold().startswith("/accounts/login"):
        raise ProfileUnavailable("login_required")
    if collector.status:
        raise ProfileUnavailable(collector.status)
    same_path = path == expected if post_code(ORIGIN + expected_path) else path.casefold() == expected.casefold()
    if not instagram_host(url.hostname or "") or not same_path:
        raise ProfileUnavailable("unavailable")
    try:
        text = page.locator("main, [role=main]").first.inner_text(timeout=2500).casefold()
    except BrowserTimeout:
        return
    lines = {line.strip().rstrip(".") for line in text.splitlines()}
    if lines & {"this account is private", "ce compte est privé"}:
        raise ProfileUnavailable("private")
    if lines & {"please wait a few minutes", "try again later", "sorry, this page isn't available", "confirm you're human"}:
        raise ProfileUnavailable("unavailable")


def visit(page, collector, path):
    response = page.goto(ORIGIN + path, wait_until="domcontentloaded", timeout=40_000)
    if response and response.status == 401:
        raise ProfileUnavailable("login_required")
    if response and response.status in {404, 410} and post_code(ORIGIN + path):
        return False
    if response and response.status >= 400:
        raise ProfileUnavailable("unavailable")
    try:
        page.locator("main, [role=main]").first.wait_for(timeout=6_000)
    except BrowserTimeout:
        pass
    check_page(page, collector, path)
    scripts = page.eval_on_selector_all('script[type="application/json"]', "tags => tags.map(tag => tag.textContent)")
    for script in scripts:
        if '"shortcode"' not in script and '"username"' not in script:
            continue
        try:
            collector.ingest(json.loads(script))
        except ValueError:
            continue
    return True


def scan_grid(page, collector, path):
    visit(page, collector, path)
    reels = False
    unchanged = 0
    previous = None
    while unchanged < 4:
        check_page(page, collector, path)
        reels = collector.grid_snapshot(page) or reels
        height = page.evaluate("document.documentElement.scrollHeight")
        counts = len(collector.grid), len(collector.owned), height
        unchanged = unchanged + 1 if counts == previous else 0
        previous = counts
        report("reading_posts", f"Reading Instagram posts ({len(collector.grid)} found)", 32)
        if unchanged < 4:
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            page.wait_for_timeout(1200)
    return reels


def read_post_page(page, collector, post):
    path = urlparse(post["url"]).path
    if not visit(page, collector, path):
        return
    code = post["code"]
    if code in collector.posts and {"caption", "date", "image_urls"} <= collector.posts[code].keys():
        return
    try:
        page.locator("main article, [role=main] article").first.wait_for(timeout=2500)
    except BrowserTimeout:
        pass
    details = page.evaluate("""() => {
      const article = document.querySelector('main article, [role="main"] article');
      return {
        date: article?.querySelector('time[datetime]')?.dateTime,
        caption: article?.querySelector('h1')?.innerText,
        picture: document.querySelector('meta[property="og:image"]')?.content,
      };
    }""")
    record = collector.posts.setdefault(code, {"code": code})
    for key in ("date", "caption"):
        if isinstance(details.get(key), str):
            record.setdefault(key, details[key])
    if picture := image_url(details.get("picture")):
        record.setdefault("image_urls", [picture])


def save_image(client, directory, name, url):
    if not image_url(url):
        return None
    temporary = directory / f"{name}.part"
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                return None
            extension = FORMATS.get(response.headers.get("content-type", "").split(";")[0].lower())
            if not extension:
                return None
            size = 0
            with temporary.open("wb") as image:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_IMAGE_BYTES:
                        return None
                    image.write(chunk)
            if not size:
                return None
        destination = directory / (name + extension)
        temporary.replace(destination)
        return f"images/{destination.name}"
    except (httpx.HTTPError, OSError):
        return None
    finally:
        temporary.unlink(missing_ok=True)


def download_images(profile, posts, output):
    directory = output / "images"
    directory.mkdir(exist_ok=True)
    jobs = []
    if picture := profile.get("profile_picture"):
        jobs.append({"post_url": profile["url"], "kind": "Profile picture", "image_url": picture, "name": "profile"})
    for post in posts:
        for index, url in enumerate(post.get("image_urls", []), 1):
            jobs.append({"post_url": post["url"], "kind": post["kind"], "image_url": url, "name": f"post-{post['code']}-{index}"})
    with httpx.Client(timeout=10, follow_redirects=False) as client, ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(save_image, client, directory, job.pop("name"), job["image_url"]) for job in jobs]
        for index, (job, future) in enumerate(zip(jobs, futures), 1):
            job["file"] = future.result()
            report("saving_images", "Saving Instagram images", 78 + 20 * index // len(jobs))
    return jobs


def scrape(username, output):
    collector = InstagramProfile(username)
    status = None
    try:
        cookies = json.loads(COOKIES.read_text(encoding="utf-8"))
        if not isinstance(cookies, list) or not authenticated(cookies):
            raise ProfileUnavailable("login_required")
        report("opening_profile", "Opening the confirmed Instagram profile", 10)
        with sync_playwright() as playwright:
            browser = launch(playwright, headless=os.environ.get("SCRAPER_BROWSER_VISIBLE") != "1")
            try:
                context = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US")
                context.add_cookies(cookies)
                page = context.new_page()
                page.on("response", collector.collect_response)
                if scan_grid(page, collector, f"/{username}/"):
                    scan_grid(page, collector, f"/{username}/reels/")
                missing = [post for post in collector.records() if not {"caption", "date", "image_urls"} <= post.keys()]
                for index, post in enumerate(missing, 1):
                    report("reading_details", f"Reading Instagram post details ({index} of {len(missing)})", 45 + 30 * index // len(missing))
                    try:
                        read_post_page(page, collector, post)
                    except ProfileUnavailable:
                        raise
                    except BrowserTimeout:
                        continue
            finally:
                browser.close()
    except ProfileUnavailable as error:
        status = error.status
    except (FileNotFoundError, json.JSONDecodeError):
        status = "login_required"
    except (BrowserError, OSError):
        status = "unavailable"
    posts = collector.records()
    images = download_images(collector.profile, posts, output) if posts or not status else []
    if not status and not posts and set(collector.profile) == {"username", "url"}:
        status = "unavailable"
    if not status and any(not item["file"] for item in images):
        status = "images_incomplete"
    if not status and any(not {"caption", "date", "image_urls"} <= post.keys() for post in posts):
        status = "details_incomplete"
    if not status and len(posts) < collector.profile.get("post_count", 0):
        status = "posts_incomplete"
    write_json(output / "instagram.json", {"status": status, "profile": collector.profile, "posts": posts, "images": images})
    report("partial" if status else "complete", "Instagram check finished", 100)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--login", action="store_true")
    mode.add_argument("--account", help="A confirmed Instagram profile URL or username")
    args = parser.parse_args()
    if args.login:
        login()
    else:
        try:
            username = account_name(args.account)
        except ValueError as error:
            parser.error(str(error))
        output = Path(os.environ.get("IG_SCRAPER_OUTPUT_DIR", ROOT / "ig_output" / username))
        output.mkdir(parents=True, exist_ok=True)
        scrape(username, output)
