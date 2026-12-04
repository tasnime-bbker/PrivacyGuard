import asyncio
import json
import subprocess
from io import BytesIO
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.agents import facebook_dork
from app.agents.facebook_dork import dork_query, find_candidate_posts, normalize_post_url
from app.agents.platform_agents import _run_facebook, _run_linkedin
from app.main import app
from app.services.session_store import session_store

CHOSEN = "https://www.facebook.com/example.self"


def test_query_is_exactly_name_site_facebook():
    assert dork_query("Jordan Lee") == '"Jordan Lee" site facebook.com'


def test_only_post_photo_video_links_are_normalised():
    assert normalize_post_url("https://m.facebook.com/page/photos/a.1/2423/?type=3&utm=x") == "https://www.facebook.com/page/photos/a.1/2423"
    assert normalize_post_url("https://fr-fr.facebook.com/photo.php?fbid=77&set=a.1&ref=x") == "https://www.facebook.com/photo.php?fbid=77&set=a.1"
    assert normalize_post_url("https://www.facebook.com/groups/g1/posts/55/") == "https://www.facebook.com/groups/g1/posts/55"
    assert normalize_post_url("https://www.facebook.com/example.self") is None          # a profile
    assert normalize_post_url("https://www.instagram.com/p/abc/") is None                # not facebook


def _client_factory(pages: dict[int, list[str]], seen_bodies: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_bodies.append(body)
        return httpx.Response(200, json={"organic": [{"link": link, "title": "t"} for link in pages.get(body["page"], [])]})

    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    return lambda **kwargs: real(transport=transport, **kwargs)


def test_dork_pages_deep_keeps_only_foreign_posts(monkeypatch, tmp_path):
    bodies: list[dict] = []
    pages = {
        1: ["https://www.facebook.com/other.page/posts/1", "https://www.facebook.com/example.self/photos/9/", "https://www.facebook.com/example.self"],
        2: ["https://m.facebook.com/other.page/posts/1/", "https://www.facebook.com/a.page/videos/7/", "https://example.com/x"],
        3: ["https://www.facebook.com/c.page/photos/3/"],
    }
    monkeypatch.setenv("SEARCH_API_KEY", "k")
    monkeypatch.setenv("FB_DORK_PAGES", "6")
    monkeypatch.setattr(facebook_dork.httpx, "AsyncClient", _client_factory(pages, bodies))

    result = asyncio.run(find_candidate_posts("Jordan Lee", CHOSEN, tmp_path))

    assert [b["q"] for b in bodies] == ['"Jordan Lee" site:facebook.com'] * 4      # pages 1-3, then page 4 is empty -> stop
    assert [b["page"] for b in bodies] == [1, 2, 3, 4]
    assert result["urls"] == [
        "https://www.facebook.com/other.page/posts/1",
        "https://www.facebook.com/a.page/videos/7",
        "https://www.facebook.com/c.page/photos/3",
    ]
    statuses = {item["url"]: item["status"] for item in result["checked"]}
    assert statuses["https://www.facebook.com/example.self/photos/9"].startswith("your own content")
    assert result["pages_searched"] == 3


def test_dork_respects_the_post_limit_and_missing_key(monkeypatch, tmp_path):
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)
    monkeypatch.setattr(facebook_dork, "dotenv_values", lambda _: {})
    assert asyncio.run(find_candidate_posts("A B", CHOSEN, tmp_path))["state"] == "missing_config"

    monkeypatch.setenv("SEARCH_API_KEY", "k")
    monkeypatch.setenv("FB_DORK_MAX_POSTS", "2")
    pages = {1: [f"https://www.facebook.com/p{i}/posts/{i}" for i in range(5)]}
    monkeypatch.setattr(facebook_dork.httpx, "AsyncClient", _client_factory(pages, []))
    result = asyncio.run(find_candidate_posts("A B", CHOSEN, tmp_path))
    assert len(result["urls"]) == 2 and any("limit of 2" in item["status"] for item in result["checked"])


def test_linkedin_runs_three_actors_and_survives_one_failure(monkeypatch, tmp_path):
    monkeypatch.setattr("app.agents.platform_agents.dotenv_values", lambda _: {"APIFY_API_TOKEN": "t"})
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        folder = Path(environment["APIFY_OUTPUT_FILE"]).parent
        Path(environment["APIFY_OUTPUT_FILE"]).write_text(json.dumps([{"name": "Me"}]), encoding="utf-8")
        (folder / "posts.json").write_text(json.dumps([{"text": f"post {i}"} for i in range(30)]), encoding="utf-8")
        (folder / "actors.json").write_text(json.dumps([
            {"key": "profile", "label": "LinkedIn Profile", "status": "ok", "count": 1, "file": "items.json"},
            {"key": "interactions", "label": "LinkedIn Interactions", "status": "failed", "count": 0, "file": None, "error": "run ended FAILED"},
            {"key": "posts", "label": "LinkedIn Posts", "status": "ok", "count": 30, "file": "posts.json"},
        ]), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.platform_agents._run", fake_run)
    result = asyncio.run(_run_linkedin({"platform": "LinkedIn", "profile": "https://tn.linkedin.com/in/x"}, "s", tmp_path))

    assert result["state"] == "complete"
    assert result["records"] == [{"name": "Me"}]
    assert [(a["label"], a["record_count"]) for a in result["actors"]] == [("LinkedIn Posts", 30)]
    assert "LinkedIn Interactions: run ended FAILED" in result["message"]


def test_facebook_keeps_only_comments_by_the_chosen_account(monkeypatch, tmp_path):
    (tmp_path / "fb_cookies.json").write_text("[]", encoding="utf-8")
    seen = {}

    async def fake_dork(full_name, profile_url, root, on_progress=None):
        seen["name"] = full_name
        urls = ["https://www.facebook.com/a/posts/1", "https://www.facebook.com/b/posts/2", "https://www.facebook.com/c/posts/3"]
        return {"query": dork_query(full_name), "state": "complete", "message": "ok", "pages_searched": 2, "results_seen": 20,
                "urls": urls, "checked": [{"url": u, "status": "queued"} for u in urls]}

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        seen["command"] = command
        folder = Path(environment["FB_SCRAPER_OUTPUT_DIR"]) / "example.self"
        folder.mkdir(parents=True)
        (folder / "example.self.xlsx").write_bytes(b"x")
        (folder / "profile.json").write_text("{}", encoding="utf-8")
        (folder / "interactions.json").write_text(json.dumps([
            {"source_url": "https://www.facebook.com/a/posts/1", "status": "comment_by_chosen", "comment_text": "Congrats", "post_text": "Wedding"},
            {"source_url": "https://www.facebook.com/b/posts/2", "status": "no_comment_by_chosen_found", "post_text": "someone else's text"},
        ]), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.platform_agents.find_candidate_posts", fake_dork)
    monkeypatch.setattr("app.agents.platform_agents._run", fake_run)
    result = asyncio.run(_run_facebook({"platform": "Facebook", "profile": CHOSEN}, "s", tmp_path, None, "Jordan Lee"))

    assert seen["name"] == "Jordan Lee"
    assert seen["command"][seen["command"].index("--account") + 1] == CHOSEN
    assert "--interactions-file" in seen["command"] and seen["command"][seen["command"].index("--by") + 1] == CHOSEN
    assert [row["comment_text"] for row in result["interactions"]] == ["Congrats"]       # nothing from other posts is kept
    statuses = {item["url"]: item["status"] for item in result["dork"]["checked"]}
    assert statuses["https://www.facebook.com/a/posts/1"] == "comment by your account found"
    assert statuses["https://www.facebook.com/b/posts/2"] == "opened: no comment by your account"
    assert statuses["https://www.facebook.com/c/posts/3"].startswith("not opened")


def test_workbook_has_the_new_actor_and_facebook_interaction_sheets():
    with TestClient(app) as client:
        session_id = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"}).json()["session_id"]
        session_store.get(session_id)["agent_runs"] = [
            {"source": "apify", "platform": "LinkedIn", "state": "complete", "records": [{"a": 1}], "record_count": 3,
             "actors": [{"label": "LinkedIn Posts", "records": [{"text": "p", "media": {"x": 1}}]},
                        {"label": "LinkedIn Interactions", "records": [{"kind": "comment"}]}]},
            {"source": "facebook", "platform": "Facebook", "state": "complete", "profile_data": {"name": "Me"},
             "interactions": [{"source_url": "u", "post_text": "t", "comment_text": "c", "comment_images_local": ["a.jpg", "b.jpg"]}],
             "dork": {"query": '"Jordan Lee" site:facebook.com', "state": "complete", "pages_searched": 3, "results_seen": 25, "opened": 2,
                      "checked": [{"url": "u", "status": "comment by your account found"}]}},
        ]
        response = client.get(f"/api/results/{session_id}/workbook")

    book = load_workbook(BytesIO(response.content))
    assert {"LinkedIn Apify", "LinkedIn Posts", "LinkedIn Interactions", "FB Interactions", "FB Dork Checked"} <= set(book.sheetnames)
    sheet = book["FB Interactions"]
    header = [c.value for c in sheet[1]]
    assert sheet.cell(2, header.index("comment_images_local") + 1).value == "a.jpg\nb.jpg"
