import asyncio
import json
import subprocess
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.agents import facebook_dork, platform_agents
from app.agents.facebook_dork import dork_query, find_candidate_posts, normalize_post_url
from app.agents.platform_agents import _run_facebook, _run_linkedin
from app.main import app
from app.services.session_store import session_store

CHOSEN = "https://www.facebook.com/example.self"


def test_query_is_exactly_name_site_facebook():
    assert dork_query("Jordan Lee") == '"Jordan Lee" site facebook'


def test_only_post_photo_video_links_are_normalised():
    assert normalize_post_url("https://m.facebook.com/page/photos/a.1/2423/?type=3&utm=x") == "https://www.facebook.com/page/photos/a.1/2423"
    assert normalize_post_url("https://fr-fr.facebook.com/photo.php?fbid=77&set=a.1&ref=x") == "https://www.facebook.com/photo.php?fbid=77&set=a.1"
    assert normalize_post_url("https://www.facebook.com/groups/g1/posts/55/") == "https://www.facebook.com/groups/g1/posts/55"
    assert normalize_post_url("https://www.facebook.com/example.self") is None          # a profile
    assert normalize_post_url("https://www.instagram.com/p/abc/") is None                # not facebook


def _client_factory(pages: dict[int, list[dict]], seen_bodies: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_bodies.append(body)
        return httpx.Response(200, json={"organic": pages.get(body["page"], [])})

    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    return lambda **kwargs: real(transport=transport, **kwargs)


@pytest.mark.parametrize(("page_override", "expected_pages"), [(None, 20), ("21", 20), ("11", 11)])
def test_facebook_search_saves_google_previews_and_caps_pages(monkeypatch, tmp_path, page_override, expected_pages):
    bodies = []
    pages = {
        1: [
            {"link": "https://m.facebook.com/other.page/posts/1/", "snippet": "@Jordan <b>Lee</b> was tagged."},
            {"link": "https://www.facebook.com/groups/sample-group/?ref=google", "title": "Sample group",
             "source": "Facebook \u00b7 Weekend Club"},
            {"link": f"{CHOSEN}/photos/9", "snippet": "A photo from the confirmed profile."},
            {"link": f"{CHOSEN}/posts/10", "snippet": "A comment tagging Jordan Lee."},
            {"link": f"{CHOSEN}/posts/11", "snippet": "Thanks @example.self for your help."},
            {"link": "https://example.org/posts/1", "snippet": "Jordan Lee"},
        ],
        2: [
            {"link": "https://www.facebook.com/other.page/posts/1", "title": "Same post"},
            {"link": "https://www.facebook.com/groups/sample-group/posts/5", "snippet": "Jordan Lee: Nice work"},
        ],
        3: [{"link": "https://www.facebook.com/other.page/posts/1"}],
        4: [
            {"link": "https://www.facebook.com/photo.php?fbid=12"},
            {"link": "https://www.facebook.com/reel/35"},
            {"link": f"{CHOSEN}/posts/10?comment_id=99", "snippet": "Text without a full name."},
            {"link": f"{CHOSEN}/posts/12", "title": "Post with no text"},
        ],
        **{page: [{"link": f"https://www.facebook.com/groups/group-{page}"}] for page in range(5, 22)},
    }
    monkeypatch.setenv("SEARCH_API_KEY", "k")
    if page_override is None:
        monkeypatch.delenv("FB_DORK_PAGES", raising=False)
    else:
        monkeypatch.setenv("FB_DORK_PAGES", page_override)
    monkeypatch.setattr(facebook_dork.httpx, "AsyncClient", _client_factory(pages, bodies))

    result = asyncio.run(find_candidate_posts("Jordan Lee", CHOSEN, tmp_path))

    assert [body["q"] for body in bodies] == ['"Jordan Lee" site facebook'] * expected_pages
    assert [body["page"] for body in bodies] == list(range(1, expected_pages + 1))
    assert result["pages_searched"] == expected_pages
    previews = {item["url"]: item for item in result["previews"]}
    post = previews["https://www.facebook.com/other.page/posts/1"]
    assert post["snippet"] == "@Jordan Lee was tagged."
    assert post["name_in_preview"] is True
    group = previews["https://www.facebook.com/groups/sample-group"]
    assert group["kind"] == "Group"
    assert group["group_or_page_name"] == "Weekend Club"
    assert group["name_in_preview"] is False
    assert previews[f"{CHOSEN}/posts/10"]["name_in_preview"] is True
    assert previews[f"{CHOSEN}/posts/11"]["snippet"] == "Thanks @example.self for your help."
    assert f"{CHOSEN}/photos/9" not in previews
    assert previews[f"{CHOSEN}/posts/10?comment_id=99"]["snippet"] == "Text without a full name."
    assert previews[f"{CHOSEN}/posts/12"]["snippet"] == ""
    assert f"https://www.facebook.com/groups/group-{expected_pages}" in previews
    assert len(previews) == expected_pages + 5


@pytest.mark.parametrize("last_requested_page", [8, 9])
def test_facebook_search_stops_after_seven_unique_pages(monkeypatch, tmp_path, last_requested_page):
    bodies = []
    pages = {page: [{"link": f"https://www.facebook.com/groups/group-{page}"}] for page in range(1, 8)}
    if last_requested_page == 9:
        pages.update({8: pages[7], 9: pages[7]})
    monkeypatch.setenv("SEARCH_API_KEY", "k")
    monkeypatch.delenv("FB_DORK_PAGES", raising=False)
    monkeypatch.setattr(facebook_dork.httpx, "AsyncClient", _client_factory(pages, bodies))

    result = asyncio.run(find_candidate_posts("Jordan Lee", CHOSEN, tmp_path))

    assert [body["page"] for body in bodies] == list(range(1, last_requested_page + 1))
    assert result["pages_searched"] == last_requested_page
    assert result["state"] == "complete"
    assert len(result["previews"]) == 7


def test_facebook_search_reports_a_missing_key(monkeypatch, tmp_path):
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)
    monkeypatch.setattr(facebook_dork, "dotenv_values", lambda _: {})
    assert asyncio.run(find_candidate_posts("Jordan Lee", CHOSEN, tmp_path))["state"] == "missing_config"


def test_stop_linkedin_runs_aborts_only_active_runs_recorded_by_the_session(monkeypatch, tmp_path):
    monkeypatch.setenv("APIFY_API_TOKEN", "test-token")
    run_file = tmp_path / "runs.txt"
    run_file.write_text("activeRun\nfinishedRun\nactiveRun\n", encoding="utf-8")
    (tmp_path / "other-session.txt").write_text("unrelatedRun\n", encoding="utf-8")
    aborted = []

    def respond(request):
        assert request.headers["Authorization"] == "Bearer test-token"
        resource = request.url.path
        if resource == "/v2/actor-runs/finishedRun":
            return httpx.Response(200, json={"data": {"status": "SUCCEEDED"}})
        if resource == "/v2/actor-runs/activeRun":
            return httpx.Response(200, json={"data": {"status": "RUNNING"}})
        assert resource == "/v2/actor-runs/activeRun/abort"
        assert request.method == "POST"
        assert request.url.params["gracefully"] == "false"
        aborted.append(resource)
        return httpx.Response(200, json={"data": {"status": "ABORTED"}})

    client = httpx.AsyncClient
    monkeypatch.setattr(platform_agents.httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs))
    assert asyncio.run(platform_agents.stop_linkedin_runs({"linkedin_run_files": {run_file}}))
    assert aborted == ["/v2/actor-runs/activeRun/abort"]


def test_linkedin_runs_three_actors_and_survives_one_failure(monkeypatch, tmp_path):
    monkeypatch.setattr("app.agents.platform_agents.dotenv_values", lambda _: {"APIFY_API_TOKEN": "t"})
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name, *, stop_file):
        folder = Path(environment["APIFY_OUTPUT_FILE"]).parent
        Path(environment["APIFY_OUTPUT_FILE"]).write_text(json.dumps([{"name": "Me"}]), encoding="utf-8")
        posts = [{"text": f"post {i}"} for i in range(27)] + [
            {"type": "post", "id": "original"},
            {"type": "post", "entityId": "repost", "repostedBy": {"name": "Example user"}},
            {"type": "comment", "postId": "original", "actor": {"name": "Example commenter"}},
            {"type": "comment", "postId": "repost", "actor": {"name": "Example repost commenter"}},
        ]
        (folder / "posts.json").write_text(json.dumps(posts), encoding="utf-8")
        (folder / "actors.json").write_text(json.dumps([
            {"key": "profile", "label": "LinkedIn Profile", "status": "ok", "count": 1, "file": "items.json"},
            {"key": "interactions", "label": "LinkedIn Interactions", "status": "failed", "count": 0, "file": None, "error": "run ended FAILED"},
            {"key": "posts", "label": "LinkedIn Posts", "status": "ok", "count": 30, "file": "posts.json"},
        ]), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.platform_agents._run", fake_run)
    result = asyncio.run(_run_linkedin({"platform": "LinkedIn", "profile": "https://tn.linkedin.com/in/x"}, "s", tmp_path))
    assert [comment["commenter_name"] for comment in result["linkedin_post_comments"]] == ["Example commenter"]
    assert any(post.get("repostedBy") for post in result["actors"][0]["records"])

    assert result["state"] == "partial"
    assert result["records"] == [{"name": "Me"}]
    assert [(a["label"], a["record_count"]) for a in result["actors"]] == [("LinkedIn Posts", 30)]
    assert "LinkedIn Interactions: run ended FAILED" in result["message"]


def test_facebook_saves_google_previews_when_profile_scrape_fails(monkeypatch, tmp_path):
    (tmp_path / "fb_cookies.json").write_text("[]", encoding="utf-8")
    started, searched = asyncio.Event(), asyncio.Event()
    preview = {
        "url": "https://www.facebook.com/groups/sample-group", "kind": "Group",
        "title": "Example group", "snippet": "Jordan Lee was mentioned.", "name_in_preview": True,
    }

    async def fake_dork(full_name, profile_url, root, on_progress=None):
        await started.wait()
        assert full_name == "Jordan Lee" and profile_url == CHOSEN
        searched.set()
        return {"query": dork_query(full_name), "state": "complete", "message": "Saved 1 preview.", "previews": [preview]}

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        assert command[2:] == ["--account", CHOSEN]
        assert timeout is None
        started.set()
        await searched.wait()
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(platform_agents, "find_candidate_posts", fake_dork)
    monkeypatch.setattr(platform_agents, "_run", fake_run)

    async def check():
        return await asyncio.wait_for(
            _run_facebook({"platform": "Facebook", "profile": CHOSEN}, "s", tmp_path, None, "Jordan Lee"),
            timeout=2,
        )

    result = asyncio.run(check())
    assert result["state"] == "partial"
    assert result["dork"]["previews"] == [preview]
    saved, = tmp_path.glob("fb_output/sessions/*/facebook/*-google-previews.json")
    assert json.loads(saved.read_text(encoding="utf-8"))["previews"] == [preview]


def test_facebook_locked_profile_returns_status_without_a_profile_workbook(monkeypatch, tmp_path):
    (tmp_path / "fb_cookies.json").write_text("[]", encoding="utf-8")

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        progress_file.write_text(json.dumps({"phase": "profile_locked"}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(platform_agents, "_run", fake_run)
    result = asyncio.run(_run_facebook({"platform": "Facebook", "profile": CHOSEN}, "s", tmp_path))
    assert result["facebook_profile_access"] == "locked"
    assert result["profile_data"] == {"Status": "This Facebook profile is locked."}
    assert "output_file" not in result


def test_facebook_access_restriction_is_reported_with_saved_google_previews(monkeypatch, tmp_path):
    (tmp_path / "fb_cookies.json").write_text("[]", encoding="utf-8")
    previews = [{"url": "https://www.facebook.com/groups/example"}]

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        progress_file.write_text('{"phase": "platform_blocked"}', encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    async def fake_search(*args, **kwargs):
        return {"state": "complete", "message": "Saved 1 preview.", "previews": previews}

    monkeypatch.setattr(platform_agents, "_run", fake_run)
    monkeypatch.setattr(platform_agents, "find_candidate_posts", fake_search)

    result = asyncio.run(_run_facebook({"platform": "Facebook", "profile": CHOSEN}, "s", tmp_path, full_name="Jordan Lee"))

    assert result["state"] == "partial"
    assert result["facebook_profile_access"] == "blocked"
    assert "Open Facebook manually" in result["message"]
    assert result["dork"]["previews"] == previews
    assert "output_file" not in result


def test_workbook_exports_facebook_google_previews():
    with TestClient(app) as client:
        session_id = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"}).json()["session_id"]
        session_store.get(session_id)["agent_runs"] = [{
            "source": "facebook", "platform": "Facebook", "state": "partial",
            "dork": {"query": dork_query("Jordan Lee"), "state": "complete", "pages_searched": 2,
                     "previews": [
                         {"url": "https://www.facebook.com/groups/sample-group", "kind": "Group",
                          "title": "Example group", "snippet": "Jordan Lee", "name_in_preview": True},
                         {"url": "https://www.facebook.com/groups/123/posts/456", "kind": "Post or media",
                          "title": "Sample post", "snippet": "Jordan Lee \u25b7 Weekend Club \u00b7 Public", "name_in_preview": True},
                         {"url": "https://www.facebook.com/example.page/posts/456", "kind": "Post or media",
                          "title": "Sample post", "snippet": "", "name_in_preview": False},
                     ]},
        }]
        response = client.get(f"/api/results/{session_id}/workbook")

    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content))
    headers, group, post = list(book["Facebook Mentions"].values)
    assert headers[0] == "Group or page name"
    assert group[0] == "Example group"
    assert post[0] == "Weekend Club"
    headers, row = list(book["Facebook Links to Review"].values)
    assert headers[0] == "Group or page name"
    assert row[0] == "example page"


def test_workbook_has_the_new_actor_and_facebook_interaction_sheets():
    with TestClient(app) as client:
        session_id = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"}).json()["session_id"]
        session_store.get(session_id)["agent_runs"] = [
            {"source": "apify", "platform": "LinkedIn", "state": "complete", "records": [{"a": 1}], "record_count": 3,
             "actors": [{"label": "LinkedIn Posts", "records": [
                 {"type": "post", "id": "post1", "linkedinUrl": "https://www.linkedin.com/posts/sample",
                  "text": "p", "media": {"x": 1}},
                 {"type": "comment", "id": "comment1", "postId": "post1", "commentary": "Nice work",
                  "actor": {"name": "Example commenter"}, "replies": [
                      {"id": "reply1", "commentary": "Thank you", "actor": {"name": "Example reply author"}},
                  ]},
                 {"type": "post", "id": "repost1", "repostedAt": {"timestamp": 1700000000000},
                  "text": "Example repost", "commentIds": ["linked-comment"], "comments": [
                      {"id": "nested-comment", "commentary": "Nested repost comment"},
                  ]},
                 {"type": "comment", "id": "flat-comment", "postId": "repost1", "commentary": "Repost comment"},
                 {"type": "comment", "id": "linked-comment", "commentary": "Repost comment linked by ID"},
             ]},
                        {"label": "LinkedIn Interactions", "records": [
                            {"actor": {"linkedinUrl": "https://www.linkedin.com/in/commenter"},
                             "post": {"author": {"linkedinUrl": "https://www.linkedin.com/company/sample-org", "name": "Sample organization"},
                                      "linkedinUrl": "https://www.linkedin.com/posts/sample", "content": "Example original caption"},
                             "commentary": "Thank you"},
                            {"actor": {"linkedinUrl": "https://www.linkedin.com/in/commenter"},
                             "post": {"author": {}, "header": {"imageLink": "https://www.linkedin.com/in/commenter"}}},
                        ]}]},
            {"source": "facebook", "platform": "Facebook", "state": "complete", "profile_data": {"name": "Me"},
             "interactions": [{"source_url": "u", "post_text": "t", "comment_text": "c", "comment_images_local": ["a.jpg", "b.jpg"]}],
             "dork": {"query": '"Jordan Lee" site:facebook.com', "state": "complete", "pages_searched": 3, "results_seen": 25, "opened": 2,
                      "checked": [{"url": "u", "status": "comment by your account found"}]}},
        ]
        response = client.get(f"/api/results/{session_id}/workbook")

    book = load_workbook(BytesIO(response.content))
    assert {"LinkedIn Profile", "LinkedIn Posts", "LinkedIn Interactions", "FB Interactions", "Facebook Links Checked"} <= set(book.sheetnames)
    comments = book["LinkedIn Post Comments"]
    columns = {cell.value: cell.column for cell in comments[1]}
    assert comments.cell(2, columns["Commenter name"]).value == "Example commenter"
    assert comments.cell(3, columns["Commenter name"]).value == "Example reply author"
    assert comments.cell(3, columns["Post"]).hyperlink.target == "https://www.linkedin.com/posts/sample"
    assert comments.max_row == 3
    posts = list(book["LinkedIn Posts"].values)
    assert posts[2][posts[0].index("text")] == "Example repost"
    assert "comments" not in posts[0] and "commentIds" not in posts[0]
    linkedin = book["LinkedIn Interactions"]
    columns = {cell.value: cell.column for cell in linkedin[1]}
    assert linkedin.cell(2, columns["Post owner name"]).value == "Sample organization"
    assert linkedin.cell(2, columns["post_owner_linkedin_url"]).hyperlink.target == "https://www.linkedin.com/company/sample-org"
    assert linkedin.cell(2, columns["post_linkedin_url"]).hyperlink.target == "https://www.linkedin.com/posts/sample"
    assert linkedin.cell(2, columns["Post caption"]).value == "Example original caption"
    assert linkedin.cell(3, columns["Post caption"]).value is None
    assert linkedin.cell(3, columns["post_owner_linkedin_url"]).value is None
    sheet = book["FB Interactions"]
    header = [c.value for c in sheet[1]]
    assert sheet.cell(2, header.index("comment_images_local") + 1).value == "a.jpg\nb.jpg"
