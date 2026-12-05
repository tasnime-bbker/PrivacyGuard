from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from tempfile import mkdtemp
from typing import Callable
from urllib.parse import parse_qs, urlparse

import httpx
from dotenv import dotenv_values

from ..services.agent_process import run_agent_process as _run
from ..services.session_results import checkpoint_results
from ..services.session_store import session_store
from .facebook_dork import find_candidate_posts

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _BACKEND_ROOT / "scripts"
SCRAPER_PLATFORMS = {"Facebook", "LinkedIn", "Instagram"}
PLATFORM_PROGRESS = {"Facebook": "Facebook scraper", "LinkedIn": "Apify", "Instagram": "Instagram"}


def _session_output(root: Path, session_id: str, agent: str) -> Path:
    session_key = hashlib.sha256(session_id.encode()).hexdigest()[:20]
    output = root / "fb_output" / "sessions" / session_key / agent
    output.mkdir(parents=True, exist_ok=True)
    return output


def _configured_value(root: Path, *names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    local_values = dotenv_values(root / ".env")
    return next((local_values[name] for name in names if local_values.get(name)), None)


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _valid_profile_url(value: str, platform: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    hostname = (parsed.hostname or "").lower().removeprefix("www.")
    expected = {"LinkedIn": "linkedin.com", "Facebook": "facebook.com", "Instagram": "instagram.com"}.get(platform)
    return bool(expected and parsed.scheme == "https" and not parsed.username
                and (hostname == expected or hostname.endswith(f".{expected}")))


def _linkedin_link(value: object, prefixes: tuple[str, ...]) -> str | None:
    if not isinstance(value, str) or not _valid_profile_url(value, "LinkedIn"):
        return None
    parsed = urlparse(value)
    if parsed.username is not None or not any(parsed.path.startswith(prefix) and len(parsed.path) > len(prefix) for prefix in prefixes):
        return None
    return value


def linkedin_interaction_row(record: dict) -> dict:
    post = record.get("post")
    post = post if isinstance(post, dict) else {}
    author = post.get("author")
    author = author if isinstance(author, dict) else {}
    owner_url = _linkedin_link(author.get("linkedinUrl"), ("/in/", "/company/", "/school/", "/showcase/"))
    post_paths = ("/posts/", "/feed/update/")
    post_url = _linkedin_link(post.get("linkedinUrl"), post_paths) or _linkedin_link(post.get("shareLinkedinUrl"), post_paths)
    fields = {
        "post_owner_name": author.get("name"),
        "post_owner_linkedin_url": owner_url,
        "post_linkedin_url": post_url,
        "post_caption": post.get("content") if isinstance(post.get("content"), str) else record.get("post_caption"),
    }
    return {**fields, **{key: value for key, value in record.items() if key not in fields}}


def filter_linkedin_post_records(records: list[dict]) -> list[dict]:
    reposts = {
        index for index, record in enumerate(records)
        if record.get("type") != "comment" and (record.get("repostedBy") or record.get("repostedAt"))
    }
    repost_ids = {str(records[index][key]) for index in reposts for key in ("id", "entityId") if records[index].get(key)}
    repost_comment_ids = {str(identifier) for index in reposts for identifier in (records[index].get("commentIds") or [])}

    retained = []
    for index, record in enumerate(records):
        if record.get("type") == "comment" and (
            str(record.get("postId")) in repost_ids or str(record.get("id")) in repost_comment_ids
        ):
            continue
        if index in reposts:
            record = {key: value for key, value in record.items() if key not in {"comments", "commentIds"}}
        retained.append(record)
    return retained


def linkedin_post_comment_rows(records: list[dict]) -> list[dict]:
    post_paths = ("/posts/", "/feed/update/")
    posts = {}
    pending = []
    for record in records:
        if record.get("type") == "comment":
            pending.append((record, None))
            continue
        for key in ("id", "entityId"):
            if identifier := record.get(key):
                posts[str(identifier)] = record
        pending.extend((comment, record) for comment in (record.get("comments") or []) if isinstance(comment, dict))

    rows = []
    seen = set()
    for comment, parent in pending:
        post = parent or posts.get(str(comment.get("postId")), {})
        pending.extend((reply, post) for reply in (comment.get("replies") or []) if isinstance(reply, dict))
        identifier = comment.get("id") or comment.get("linkedinUrl")
        if identifier:
            if identifier in seen:
                continue
            seen.add(identifier)

        author = comment.get("actor") or comment.get("author") or {}
        name = author.get("name") if isinstance(author, dict) else None
        rows.append({
            "commenter_name": name,
            "comment_text": comment.get("commentary"),
            "comment_date": comment.get("createdAt"),
            "post_url": _linkedin_link(post.get("linkedinUrl"), post_paths) or _linkedin_link(post.get("shareLinkedinUrl"), post_paths),
            "comment_url": _linkedin_link(comment.get("linkedinUrl"), post_paths),
        })
    return rows


async def stop_linkedin_runs(session: dict) -> bool:
    run_ids = set()
    for file in session.get("linkedin_run_files", ()):
        try:
            run_ids.update(run_id for run_id in file.read_text(encoding="utf-8").splitlines() if re.fullmatch(r"[A-Za-z0-9]+", run_id))
        except FileNotFoundError:
            continue
        except OSError:
            return False
    if not run_ids:
        return True
    token = _configured_value(_BACKEND_ROOT.parent, "APIFY_API_TOKEN", "APIFY_TOKEN")
    if not token:
        return False

    terminal = {"ABORTED", "FAILED", "SUCCEEDED", "TIMED-OUT"}
    async with httpx.AsyncClient(
        base_url="https://api.apify.com/v2/", headers={"Authorization": f"Bearer {token}"}, timeout=8,
    ) as client:
        async def abort(run_id: str) -> bool:
            resource = f"actor-runs/{run_id}"

            def status(response: httpx.Response) -> str:
                response.raise_for_status()
                return response.json()["data"]["status"]

            try:
                state = status(await client.get(resource))
                if state not in terminal and state not in {"ABORTING", "TIMING-OUT"}:
                    response = await client.post(f"{resource}/abort", params={"gracefully": "false"})
                    state = status(response) if response.is_success else status(await client.get(resource))
                async with asyncio.timeout(10):
                    while state in {"ABORTING", "TIMING-OUT"}:
                        await asyncio.sleep(0.5)
                        state = status(await client.get(resource))
                return state in terminal
            except (httpx.HTTPError, ValueError, KeyError, TypeError, TimeoutError):
                return False

        return all(await asyncio.gather(*(abort(run_id) for run_id in run_ids)))


def _facebook_output_name(profile_url: str) -> str:
    parsed = urlparse(profile_url)
    if parsed.path.rstrip("/").endswith("profile.php"):
        account = f"id_{parse_qs(parsed.query).get('id', ['unknown'])[0]}"
    else:
        account = parsed.path.rstrip("/").split("/")[-1] or "account"
    # must mirror safe_name() in fb_scraper.py exactly, otherwise the output file is never found
    return re.sub(r"[^\w.\-]+", "_", account)[:60].strip("_") or "x"


async def _run_linkedin(
    candidate: dict, session_id: str, root: Path, on_progress: Callable[[dict], None] | None = None,
) -> dict:
    profile_url = candidate["profile"]
    if not _valid_profile_url(profile_url, "LinkedIn"):
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "rejected", "message": "The selected URL is not a LinkedIn profile."}
    token = _configured_value(root, "APIFY_API_TOKEN", "APIFY_TOKEN")
    if not token:
        return {"source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "missing_config", "message": "Set APIFY_API_TOKEN in the local environment."}

    script = _SCRIPTS_DIR / "apify-ui-run.js"
    output_dir = Path(mkdtemp(dir=_session_output(root, session_id, "apify")))
    output_file = output_dir / "items.json"
    progress_file = output_file.with_name("progress.json")
    stop_file = output_dir / "stop"
    run_ids_file = output_dir / "run-ids.txt"
    session = session_store.get(session_id)
    if session is not None:
        session.setdefault("linkedin_run_files", set()).add(run_ids_file)
    environment = os.environ.copy()
    environment["APIFY_API_TOKEN"] = token
    environment["APIFY_PROFILE_URL"] = profile_url
    environment["APIFY_OUTPUT_FILE"] = str(output_file)
    environment["APIFY_PROGRESS_FILE"] = str(progress_file)
    environment["APIFY_STOP_FILE"] = str(stop_file)
    environment["APIFY_RUN_IDS_FILE"] = str(run_ids_file)
    environment.setdefault("APIFY_PROFILE_DIR", str(root / "apify-profile"))
    completed = await _run(
        ["node", str(script)], root, environment, None, progress_file, on_progress, "Apify", stop_file=stop_file,
    )
    failure = "The Apify run ended before every actor completed." if completed is None or completed.returncode != 0 else ""

    # The runner starts up to three actors (profile, interactions, posts); one may fail while the others succeed.
    summary = _load_json(output_file.with_name("actors.json"), [])
    items = _load_json(output_file, None) if output_file.exists() else None
    extra_actors = []
    failed = []
    for entry in summary if isinstance(summary, list) else []:
        if not isinstance(entry, dict):
            continue
        if entry.get("status") != "ok":
            failed.append(f"{entry.get('label', entry.get('key'))}: {entry.get('error', 'failed')}")
            continue
        if entry.get("key") == "profile":
            continue
        file = output_file.with_name(Path(str(entry.get("file") or "")).name)  # file name only, never a path
        records = _load_json(file, [])
        if isinstance(records, list):
            if entry.get("key") == "interactions":
                records = [linkedin_interaction_row(record) if isinstance(record, dict) else record for record in records]
            elif entry.get("key") == "posts":
                records = filter_linkedin_post_records([record for record in records if isinstance(record, dict)])
            extra_actors.append({
                "key": entry.get("key"),
                "label": entry.get("label", entry.get("key")),
                "record_count": len(records),
                "records": records,
                "output_file": str(file.relative_to(root)),
            })
    messages = [message for message in [failure, *failed] if message]
    if items is None and not extra_actors:
        return {
            "source": "apify", "platform": "LinkedIn", "profile": profile_url, "state": "failed",
            "message": " ".join(messages) or "Apify returned no readable data.",
        }
    if not isinstance(items, list):
        items = []
    post_records = next((actor["records"] for actor in extra_actors if actor["key"] == "posts"), [])
    return {
        "source": "apify",
        "platform": "LinkedIn",
        "profile": profile_url,
        "state": "partial" if messages else "complete",
        "message": " ".join(messages) or "Profile, interactions and posts collected",
        "record_count": len(items) + sum(actor["record_count"] for actor in extra_actors),
        "records": items,
        "actors": extra_actors,
        "linkedin_post_comments": linkedin_post_comment_rows([record for record in post_records if isinstance(record, dict)]),
        "output_file": str(output_file.relative_to(root)),
    }


async def _collect_facebook_profile(
    profile_url: str, session_id: str, root: Path,
    on_progress: Callable[[dict], None] | None,
) -> dict:
    if not (root / "fb_cookies.json").is_file():
        return {"state": "missing_config", "message": "The Facebook profile scrape needs a local login."}

    script = _SCRIPTS_DIR / "fb_scraper.py"
    python = os.environ.get("FB_SCRAPER_PYTHON") or sys.executable
    progress_file = _session_output(root, session_id, "facebook") / "progress.json"
    output_dir = Path(mkdtemp(dir=_session_output(root, session_id, "facebook-data")))
    progress_file.unlink(missing_ok=True)
    environment = {
        **os.environ,
        "PYTHONIOENCODING": "utf-8",
        "FB_SCRAPER_PROGRESS_FILE": str(progress_file),
        "FB_SCRAPER_OUTPUT_DIR": str(output_dir),
    }
    account = _facebook_output_name(profile_url)
    account_dir = output_dir / account
    workbook = account_dir / f"{account}.xlsx"
    state = "complete"
    message = "Facebook profile, posts, albums and photos collected."
    completed = await _run(
        [python, str(script), "--account", profile_url], root, environment,
        None, progress_file, on_progress, "Facebook scraper",
    )
    progress = _load_json(progress_file, {})
    phase = progress.get("phase")
    if phase == "platform_blocked":
        message = (
            "Facebook stopped the profile scan at a login wall or access restriction. "
            "Open Facebook manually and complete any prompts. If access is limited, wait for Facebook to lift the restriction."
        )
        return {"state": "failed", "facebook_profile_access": "blocked", "message": message,
                "profile_data": {"Status": message}}
    if phase in {"profile_locked", "profile_private", "profile_unavailable"}:
        access = phase.removeprefix("profile_")
        message = f"This Facebook profile is {access}."
        return {"state": "failed", "facebook_profile_access": access, "message": message,
                "profile_data": {"Status": message}}
    if completed is None or completed.returncode != 0 or not workbook.is_file():
        state, message = "failed", "The Facebook scraper did not finish the profile workbook."

    profile_file = account_dir / "profile.json"
    profile = _load_json(profile_file, {})
    if workbook.is_file() or profile_file.is_file():
        return {
            "state": "partial" if state == "failed" else state,
            "message": message,
            "profile_data": profile,
            **({"output_file": str(workbook.relative_to(root))} if workbook.is_file() else {}),
            **({"profile_file": str(profile_file.relative_to(root))} if profile_file.is_file() else {}),
        }
    return {"state": state, "message": message, **({"profile_data": profile} if profile else {})}


async def _run_facebook(
    candidate: dict, session_id: str, root: Path, on_progress: Callable[[dict], None] | None = None,
    full_name: str | None = None,
) -> dict:
    profile_url = candidate["profile"]
    base = {"source": "facebook", "platform": "Facebook", "profile": profile_url}
    if not _valid_profile_url(profile_url, "Facebook"):
        return {**base, "state": "rejected", "message": "The selected URL is not a Facebook profile."}

    async def search_previews() -> dict | None:
        if not full_name:
            return None

        def report(update: dict) -> None:
            if on_progress:
                on_progress({"state": "running", **update, "agent": "Facebook Google search"})

        dork = await find_candidate_posts(full_name, profile_url, root, report)
        output = _session_output(root, session_id, "facebook")
        filename = output / f"{_facebook_output_name(profile_url)}-google-previews.json"
        filename.write_text(json.dumps(dork, ensure_ascii=False, indent=2), encoding="utf-8")
        report({"state": dork["state"], "message": dork["message"], "percentage": 100})
        return dork

    async with asyncio.TaskGroup() as tasks:
        profile_task = tasks.create_task(_collect_facebook_profile(profile_url, session_id, root, on_progress))
        mentions_task = tasks.create_task(search_previews())
    profile, dork = profile_task.result(), mentions_task.result()
    result = {**base, **profile}
    if dork is not None:
        result["dork"] = dork
        result["message"] = f'{profile["message"]} {dork["message"]}'
        if profile["state"] != "complete" and dork["previews"]:
            result["state"] = "partial"
        elif profile["state"] == "complete" and dork["state"] != "complete":
            result["state"] = "partial"
    return result


async def _run_instagram(
    candidate: dict, session_id: str, root: Path, on_progress: Callable[[dict], None] | None = None,
) -> dict:
    profile_url = candidate["profile"]
    result = {"source": "instagram", "platform": "Instagram", "profile": profile_url}
    if not _valid_profile_url(profile_url, "Instagram"):
        return {**result, "state": "rejected", "message": "The selected link is not an Instagram profile."}
    if not (root / "ig_cookies.json").is_file():
        return {**result, "state": "missing_config", "message": "Sign in to Instagram once to check this profile."}

    output = Path(mkdtemp(dir=_session_output(root, session_id, "instagram")))
    progress_file = output / "progress.json"
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "IG_SCRAPER_OUTPUT_DIR": str(output),
                   "IG_SCRAPER_PROGRESS_FILE": str(progress_file)}
    completed = await _run([sys.executable, str(_SCRIPTS_DIR / "ig_scraper.py"), "--account", profile_url],
                           root, environment, None, progress_file, on_progress, PLATFORM_PROGRESS["Instagram"])
    payload = _load_json(output / "instagram.json", None)
    if completed is None or completed.returncode or not isinstance(payload, dict):
        return {**result, "state": "failed", "message": "The Instagram check could not be completed."}

    messages = {
        "login_required": "Sign in to Instagram again to check this profile.",
        "private": "This Instagram profile is private.",
        "unavailable": "Some Instagram results could not be accessed.",
        "images_incomplete": "Some Instagram images could not be downloaded.",
        "details_incomplete": "Some Instagram post details could not be read.",
        "posts_incomplete": "Some posts listed on this Instagram profile could not be read.",
    }
    status = payload.get("status")
    posts = payload["posts"]
    images = payload["images"]
    image_count = sum(bool(image.get("file")) for image in images)
    return {
        **result,
        "state": "missing_config" if status == "login_required" else "partial" if status else "complete",
        "message": messages.get(status),
        "profile_data": payload["profile"],
        "records": posts,
        "record_count": len(posts),
        "image_count": image_count,
        "images": images,
        "output_file": (output / "instagram.json").relative_to(root).as_posix(),
    }


async def run_platforms(
    selected_candidates: list[dict],
    allowed_platform_ids: list[str],
    session_id: str,
    on_progress: Callable[[dict], None] | None = None,
) -> list[dict]:
    root = _BACKEND_ROOT.parent
    allowed = set(allowed_platform_ids)
    candidates = [candidate for candidate in selected_candidates if candidate.get("platform") in allowed]
    session = session_store.get(session_id)
    full_name = session["identity"].get("name") if session is not None else None
    groups: dict[str, list[tuple[int, dict]]] = {}
    for index, candidate in enumerate(candidates):
        groups.setdefault(candidate["platform"], []).append((index, candidate))

    async def run_group(platform: str, group: list[tuple[int, dict]]) -> None:
        agent_name = PLATFORM_PROGRESS.get(platform, platform)
        name_to_search = full_name
        for position, (index, candidate) in enumerate(group):
            def report(update: dict) -> None:
                if on_progress:
                    percent = (position + int(update.get("percentage", 0)) / 100) / len(group)
                    on_progress({**update, "agent": update.get("agent", agent_name), "percentage": round(percent * 100)})

            report({"state": "running", "message": f"Starting {agent_name} for confirmed {platform} profile", "percentage": 0})
            if platform == "LinkedIn":
                result = await _run_linkedin(candidate, session_id, root, report)
            elif platform == "Facebook":
                result = await _run_facebook(candidate, session_id, root, report, name_to_search)
                if "dork" in result:
                    name_to_search = None
            elif platform == "Instagram":
                result = await _run_instagram(candidate, session_id, root, report)
            else:
                result = {"source": "platform", "platform": platform, "state": "unsupported", "message": "No local agent is configured for this platform."}
            collected[index] = result
            if session is not None:
                session["agent_runs"] = [item for _, item in sorted(collected.items())]
                checkpoint_results(session_id, session)
            report({"state": result["state"], "message": result.get("message", f"{agent_name} finished"), "percentage": 100})
    collected: dict[int, dict] = {}
    async with asyncio.TaskGroup() as tasks:
        for platform, group in groups.items():
            tasks.create_task(run_group(platform, group))
    return [item for _, item in sorted(collected.items())]
