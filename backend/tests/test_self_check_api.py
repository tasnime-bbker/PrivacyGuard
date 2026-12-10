import asyncio
import json
from concurrent.futures import Future
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.agents import idcrawl_agent, platform_agents
from app.main import app
from app.services import session_results
from app.services.session_store import session_store


@pytest.fixture(autouse=True)
def session_export_root(monkeypatch, tmp_path):
    monkeypatch.setattr(session_results, "_ROOT", tmp_path)


def test_results_page_projects_visible_fields_and_leaves_full_results_intact():
    with TestClient(app) as client:
        identity = {"name": "Sample Person", "email": "sample@example.org"}
        session_id = client.post("/api/identity/verify", json=identity).json()["session_id"]
        session = session_store.get(session_id)
        contact = {"name": "Example author", "linkedinUrl": "https://www.linkedin.com/in/example", "unneeded": "raw"}
        post = {"author": contact, "content": "Original caption", "comments": ["unneeded detail"]}
        linkedin = {
            "source": "apify", "platform": "LinkedIn", "state": "complete", "record_count": 2,
            "records": [{"fullName": "Example profile", "raw_field": "unneeded"}],
            "actors": [
                {"key": "posts", "records": [{"text": "full export only"}]},
                {"label": "LinkedIn Interactions", "records": [{"commentary": "Example interaction", "post": post}]},
            ],
            "linkedin_post_comments": [{"comment_text": "Example comment", "unneeded": "raw"}],
        }
        session["agent_runs"] = [linkedin]
        session["search_completed"] = True
        path = f"/api/results/{session_id}"
        full = client.get(path).json()
        page = client.get(path, params={"view": "page"}).json()

    assert full["agent_runs"] == [linkedin]
    assert page["search_status"] == "complete"
    preview, = page["agent_runs"]
    assert preview["record_count"] == 2
    assert preview["records"] == [{"fullName": "Example profile"}]
    assert preview["actors"] == [{"label": "LinkedIn Interactions", "records": [{
        "commentary": "Example interaction",
        "post": {"content": "Original caption", "author": {"name": contact["name"], "linkedinUrl": contact["linkedinUrl"]}},
    }]}]
    assert preview["linkedin_post_comments"] == [{"comment_text": "Example comment"}]


def test_results_step_waits_for_collection_and_the_users_public_search_choice():
    with TestClient(app) as client:
        identity = {"name": "Sample Person", "email": "sample@example.org"}
        session_id = client.post("/api/identity/verify", json=identity).json()["session_id"]
        session = session_store.get(session_id)
        path = f"/api/results/{session_id}"
        query = {"view": "page"}

        assert client.get(path, params=query).json() == {"state": "start", "results": [], "agent_runs": []}
        session.update(search_started=True, search_completed=True, discovery_state="complete")
        assert client.get(path, params={"view": "state"}).json() == {"state": "profiles"}
        assert client.get(path, params=query).json() == {"state": "profiles", "results": [], "agent_runs": []}

        response = client.post("/api/search/exposure", json={"session_id": session_id, "consent": True})
        assert response.status_code == 200
        assert response.json()["findings"] == []

        pending = Future()
        session["tasks"] = {"platforms": pending}
        assert client.get(path, params=query).json() == {"state": "collecting", "results": [], "agent_runs": []}
        pending.set_result(None)
        ready = client.get(path, params=query)
        assert ready.headers["cache-control"] == "no-store"
        assert ready.json()["state"] == "ready"
        assert ready.json()["results"] == []


def test_stopping_an_unrun_scan_does_not_unlock_results():
    with TestClient(app) as client:
        identity = {"name": "Sample Person", "email": "sample@example.org"}
        session_id = client.post("/api/identity/verify", json=identity).json()["session_id"]
        session_store.get(session_id).update(stopped=True)
        response = client.get(f"/api/results/{session_id}", params={"view": "state"})
        assert response.json() == {"state": "start"}


def test_stop_cancels_all_work_and_preserves_completed_results(monkeypatch):
    async def check():
        started = {name: asyncio.Event() for name in ("discovery", "platforms", "exposure")}
        cancelled = set()
        kept_run = {"source": "facebook", "platform": "Facebook", "state": "complete"}

        def worker(name):
            async def run(*args):
                started[name].set()
                try:
                    await asyncio.Future()
                finally:
                    cancelled.add(name)
            return run

        monkeypatch.setattr("app.main.discover_idcrawl", worker("discovery"))
        monkeypatch.setattr("app.main.run_platforms", worker("platforms"))
        monkeypatch.setattr("app.main.search_self", worker("exposure"))
        stopped = []

        async def abort_remote(session):
            assert cancelled == set(started)
            stopped.append(session)
            return True

        monkeypatch.setattr("app.main.stop_linkedin_runs", abort_remote)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            created = await client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"})
            session_id = created.json()["session_id"]
            session = session_store.get(session_id)
            session.update(selected_candidates=[{"platform": "Facebook"}], selected_platforms=["Facebook"], agent_runs=[kept_run])
            exposure = {"session_id": session_id, "consent": True}
            paths = {
                "/api/discovery/idcrawl": {"session_id": session_id, "authorized_scope": True},
                "/api/search/platforms": {"session_id": session_id, "allowed_platform_ids": ["Facebook"]},
                "/api/search/exposure": exposure,
            }
            try:
                assert (await client.post("/api/search/exposure/start", json=exposure)).json()["status"] == "started"
                requests = [asyncio.create_task(client.post(path, json=payload)) for path, payload in paths.items()]
                async with asyncio.timeout(3):
                    await asyncio.gather(*(event.wait() for event in started.values()))
                stop_path = f"/api/session/{session_id}/stop"
                assert (await client.post(stop_path)).json() == {"status": "stopped"}
                for response in await asyncio.gather(*requests):
                    assert response.status_code == 409
                assert (await client.post("/api/search/exposure/start", json=exposure)).status_code == 409
                assert (await client.post(stop_path)).json() == {"status": "stopped"}
                assert stopped == [session]
                progress = (await client.get(f"/api/progress/{session_id}")).json()
                assert progress["phase"] == "stopped"
                assert progress["active"] is False
                results = (await client.get(f"/api/results/{session_id}")).json()
                assert results["agent_runs"] == [kept_run]
                assert results["search_status"] == "stopped"
            finally:
                session_store.clear(session_id)

    asyncio.run(check())


def test_exposure_search_requires_explicit_consent():
    with TestClient(app) as client:
        response = client.post("/api/search/exposure", json={"session_id": "missing", "consent": False})

    assert response.status_code == 403


def test_exposure_search_requires_a_session():
    with TestClient(app) as client:
        response = client.post("/api/search/exposure", json={"session_id": "missing", "consent": True})

    assert response.status_code == 404


def test_exposure_search_stores_findings_in_its_session(monkeypatch):
    calls = 0

    async def fake_search(identity, on_progress=None):
        nonlocal calls
        calls += 1
        assert identity["email"] == "jordan@example.com"
        if on_progress:
            on_progress({"phase": "searching", "message": "Searching submitted email", "percentage": 50})
        return [{
            "searched": "jordan@example.com",
            "searched_type": "email",
            "category": "other website",
            "domain": "example.org",
            "exact_match": True,
            "title": "Example result",
            "url": "https://example.org/result",
            "snippet": "jordan@example.com",
        }]

    monkeypatch.setattr("app.main.search_self", fake_search)
    with TestClient(app) as client:
        created = client.post("/api/identity/verify", json={
            "name": "Jordan Lee",
            "email": "jordan@example.com",
            "phone": "+216 00 000 000",
        })
        session_id = created.json()["session_id"]
        searched = client.post("/api/search/exposure", json={"session_id": session_id, "consent": True})
        repeated = client.post("/api/search/exposure", json={"session_id": session_id, "consent": True})
        results = client.get(f"/api/results/{session_id}")
        saved = json.loads(session_results.results_path(session_id).read_text(encoding="utf-8"))

    assert created.json()["verification_status"] == "self_attestation_required"
    assert searched.status_code == 200
    assert searched.json()["exact_match_count"] == 1
    assert repeated.json() == searched.json()
    assert calls == 1
    assert results.json()["results"][0]["url"] == "https://example.org/result"
    assert saved["results"] == results.json()["results"]


def test_json_export_combines_session_results_and_legacy_facebook_rows(monkeypatch, tmp_path):
    async def fake_platforms(candidates, platforms, session_id, callback):
        account_dir = session_results.results_path(session_id).parent / "facebook-data" / "run" / "example"
        account_dir.mkdir(parents=True)
        workbook_path = account_dir / "example.xlsx"
        workbook = Workbook()
        workbook.active.title = "posts"
        workbook.active.append(["post_id", "text", "reactions", "shares"])
        workbook.active.append(["123456789012345678", None, 0, None])
        workbook.create_sheet("albums").append(["title"])
        workbook["albums"].append(["Example album"])
        workbook.save(workbook_path)
        workbook.close()
        account_dir.joinpath("photos.json").write_text('[{"id": "photo-1"}]', encoding="utf-8")
        return [
            {"source": "facebook", "profile_data": {"name": "Jordan Lee"},
             "output_file": str(workbook_path.relative_to(tmp_path)), "dork": {"previews": []}},
            {"source": "instagram", "records": [{"caption": "Photo caption"}]},
            {"source": "apify", "actors": [{"key": "posts", "records": [{"text": "LinkedIn post"}]}]},
        ]

    monkeypatch.setattr("app.main.run_platforms", fake_platforms)
    with TestClient(app) as client:
        session_id = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"}).json()["session_id"]
        facebook = {"platform": "Facebook", "profile": "https://www.facebook.com/example", "id": "fb"}
        session = session_store.get(session_id)
        session.update(selected_candidates=[facebook], selected_platforms=["Facebook"],
                       idcrawl_data={"profiles": [{"url": facebook["profile"]}]}, results=[{"title": "Public result"}])
        assert client.post("/api/search/platforms", json={"session_id": session_id, "allowed_platform_ids": ["Facebook"]}).status_code == 200
        path = session_results.results_path(session_id)
        saved = path.read_bytes()
        response = client.get(f"/api/results/{session_id}/json")
        assert response.status_code == 200
        assert response.content == saved
        assert "privacyguard-results.json" in response.headers["content-disposition"]
        result = response.json()
        assert result["idcrawl_data"]["profiles"] == [{"url": facebook["profile"]}]
        assert result["results"] == [{"title": "Public result"}]
        fb, instagram, linkedin = result["agent_runs"]
        assert fb["posts"] == [{"post_id": "123456789012345678", "text": "", "reactions": 0, "shares": None}]
        assert fb["albums"] == [{"title": "Example album"}]
        assert fb["photos"] == [{"id": "photo-1"}]
        assert instagram["records"] == [{"caption": "Photo caption"}]
        assert linkedin["actors"][0]["records"] == [{"text": "LinkedIn post"}]
        assert client.delete(f"/api/session/{session_id}").status_code == 200
        assert path.read_bytes() == saved


def test_background_public_search_starts_once_and_records_completion(monkeypatch):
    calls = 0

    async def fake_search(identity, on_progress=None):
        nonlocal calls
        calls += 1
        if on_progress:
            on_progress({
                "phase": "searching",
                "message": "Searching submitted name",
                "percentage": 50,
                "query_type": "name",
                "query_index": 1,
                "query_total": 1,
                "state": "complete",
                "result_count": 0,
            })
        return [{
            "searched": identity["name"],
            "searched_type": "name",
            "category": "other website",
            "domain": "example.org",
            "exact_match": True,
            "title": "Example result",
            "url": "https://example.org/result",
            "snippet": identity["name"],
        }]

    monkeypatch.setattr("app.main.search_self", fake_search)
    with TestClient(app) as client:
        created = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"})
        session_id = created.json()["session_id"]
        started = client.post("/api/search/exposure/start", json={"session_id": session_id, "consent": True})
        results = client.post("/api/search/exposure", json={"session_id": session_id, "consent": True})
        progress = client.get(f"/api/progress/{session_id}")
        diagnostics = client.get(f"/api/results/{session_id}")

    assert started.status_code == 200
    assert started.json()["status"] == "started"
    assert results.json()["findings"][0]["exact_match"] is True
    assert calls == 1
    assert {agent["name"] for agent in progress.json()["agents"]} >= {"Serper"}
    assert diagnostics.json()["search_queries"][0]["result_count"] == 0


def test_missing_idcrawl_script_is_reported_as_a_discovery_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(idcrawl_agent, "_BACKEND_ROOT", tmp_path)

    with TestClient(app) as client:
        session_id = client.post(
            "/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"}
        ).json()["session_id"]
        response = client.post("/api/discovery/idcrawl", json={"session_id": session_id, "authorized_scope": True})

        assert response.status_code == 503
        assert response.json()["error"]["message"] == "The IDCrawl profile discovery script is missing."
        assert client.get(f"/api/progress/{session_id}").json()["phase"] == "failed"


def test_candidate_discovery_can_retry_partial_results(monkeypatch):
    calls = 0

    async def discover(full_name, session_id, on_progress=None):
        nonlocal calls
        calls += 1
        candidate = {"id": "fb", "platform": "Facebook"}
        if calls == 1:
            return {"state": "partial", "candidates": [candidate]}
        if calls == 2:
            return {"state": "failed", "candidates": []}
        return {"state": "complete", "candidates": [candidate, {"id": "li", "platform": "LinkedIn"}]}

    monkeypatch.setattr("app.main.discover_idcrawl", discover)
    with TestClient(app) as client:
        session_id = client.post(
            "/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"}
        ).json()["session_id"]
        payload = {"session_id": session_id, "authorized_scope": True}
        path = "/api/discovery/idcrawl"
        first = client.post(path, json=payload).json()
        assert first["state"] == "partial"
        assert first["locked_platform_ids"] == ["Facebook"]
        assert client.post(path, json=payload).json() == first
        assert client.get(f"/api/progress/{session_id}").json()["phase"] == "discovery_partial"
        assert client.post(path, json={**payload, "retry": True}).json() == first
        retried = client.post(path, json={**payload, "retry": True}).json()
        assert retried["state"] == "complete"
        assert retried["locked_platform_ids"] == ["Facebook", "LinkedIn"]
        assert calls == 3


def test_candidate_discovery_finishes_while_public_search_is_still_running(monkeypatch):
    candidate = {
        "id": "linkedin-1",
        "platform": "LinkedIn",
        "profile": "https://linkedin.com/in/example",
        "display_name": "Jordan Lee",
        "confidence": 95,
        "status": "needs_confirmation",
    }

    async def slow_search(identity, on_progress=None):
        if on_progress:
            on_progress({
                "phase": "searching",
                "message": "Searching submitted name",
                "percentage": 20,
                "query_type": "name",
                "query_index": 1,
                "query_total": 1,
                "state": "complete",
                "result_count": 0,
            })
        await asyncio.sleep(0.08)
        return []

    async def quick_discovery(full_name, session_id, on_progress=None):
        await asyncio.sleep(0.005)
        return {"source": "idcrawl", "state": "complete", "candidates": [candidate], "raw_data": {"sections": {}}}

    monkeypatch.setattr("app.main.search_self", slow_search)
    monkeypatch.setattr("app.main.discover_idcrawl", quick_discovery)
    with TestClient(app) as client:
        created = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"})
        session_id = created.json()["session_id"]
        started = client.post("/api/search/exposure/start", json={"session_id": session_id, "consent": True})
        discovered = client.post("/api/discovery/idcrawl", json={"session_id": session_id, "authorized_scope": True})
        progress = client.get(f"/api/progress/{session_id}")
        completed = client.post("/api/search/exposure", json={"session_id": session_id, "consent": True})

    assert started.status_code == 200
    assert discovered.json()["candidates"] == [candidate]
    assert progress.json()["agents"]
    assert completed.json()["findings"] == []


def test_platform_agents_receive_only_session_discovered_and_confirmed_profiles(monkeypatch):
    candidate = {
        "id": "facebook-account-1",
        "platform": "Facebook",
        "profile": "https://www.facebook.com/example-self",
        "display_name": "Jordan Lee",
        "confidence": 95,
        "status": "needs_confirmation",
    }
    instagram = {
        **candidate, "id": "instagram-account-1", "platform": "Instagram",
        "profile": "https://www.instagram.com/example.self/",
        "image_url": "https://images.example.org/avatar.jpg",
    }
    calls = []

    async def fake_discover(full_name, session_id, on_progress=None):
        assert full_name == "Jordan Lee"
        assert session_id
        if on_progress:
            on_progress({"phase": "complete", "message": "Found one profile", "percentage": 100})
        return {"source": "idcrawl", "state": "complete", "candidates": [candidate, instagram]}

    async def fake_platforms(selected, allowed, session_id, on_progress=None):
        calls.append((selected, allowed, session_id))
        if on_progress:
            on_progress({"agent": "Facebook scraper", "state": "complete", "message": "Done", "percentage": 75})
        return [{"source": "facebook", "platform": "Facebook", "state": "complete"}]

    monkeypatch.setattr("app.main.discover_idcrawl", fake_discover)
    monkeypatch.setattr("app.main.run_platforms", fake_platforms)
    with TestClient(app) as client:
        created = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"})
        session_id = created.json()["session_id"]
        denied = client.post("/api/discovery/idcrawl", json={"session_id": session_id, "authorized_scope": False})
        discovered = client.post("/api/discovery/idcrawl", json={"session_id": session_id, "authorized_scope": True})
        rejected = client.post("/api/candidates/confirm", json={
            "session_id": session_id,
            "candidate_ids": ["not-discovered"],
            "authorized_scope_confirmed": True,
        })
        confirmed = client.post("/api/candidates/confirm", json={
            "session_id": session_id,
            "candidate_ids": [candidate["id"], instagram["id"]],
            "authorized_scope_confirmed": True,
        })
        unsupported = client.post("/api/search/platforms", json={
            "session_id": session_id,
            "allowed_platform_ids": ["TikTok"],
        })
        ran = client.post("/api/search/platforms", json={
            "session_id": session_id,
            "allowed_platform_ids": ["Facebook", "Instagram"],
        })
        progress = client.get(f"/api/progress/{session_id}")

    assert denied.status_code == 403
    assert discovered.json()["candidates"] == [candidate, instagram]
    assert discovered.json()["scraper_platform_ids"] == ["Facebook", "Instagram"]
    assert rejected.status_code == 400
    assert confirmed.json()["ownership_status"] == "self_attested"
    assert confirmed.json()["confirmed_urls"] == [candidate["profile"], instagram["profile"]]
    assert confirmed.json()["allowed_platform_ids"] == ["Facebook", "Instagram"]
    assert unsupported.status_code == 403
    assert ran.json()["runs"][0]["state"] == "complete"
    assert calls == [([candidate, instagram], ["Facebook", "Instagram"], session_id)]
    assert progress.json()["phase"] == "platform_agents_complete"
    assert progress.json()["agents"][0]["state"] == "complete"


def test_instagram_results_export_posts_and_only_images_for_the_session(monkeypatch, tmp_path):
    monkeypatch.setattr("app.main.__file__", str(tmp_path / "backend/app/main.py"))
    with TestClient(app) as client:
        session_id = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "j@example.com"}).json()["session_id"]
        output = platform_agents._session_output(tmp_path, session_id, "instagram") / "run"
        (output / "images").mkdir(parents=True)
        (output / "images/profile.jpg").write_bytes(b"fixture image")
        (output / "private.json").write_bytes(b"not an image")
        session_store.get(session_id)["agent_runs"] = [{
            "source": "instagram", "platform": "Instagram", "state": "complete", "profile_data": {"bio": "Example bio"},
            "records": [{"url": "https://www.instagram.com/p/Example123/", "caption": "Example caption"}],
            "images": [{"file": "images/profile.jpg"}, {"file": "private.json"}], "image_count": 1,
            "output_file": (output / "instagram.json").relative_to(tmp_path).as_posix(),
        }]
        workbook = client.get(f"/api/results/{session_id}/workbook")
        images = client.get(f"/api/results/{session_id}/instagram-images")

    assert workbook.status_code == images.status_code == 200
    book = load_workbook(BytesIO(workbook.content))
    assert {"Instagram Profile", "Instagram Posts", "Instagram Images"} <= set(book.sheetnames)
    assert list(book["Instagram Posts"].values)[1][1] == "Example caption"
    with ZipFile(BytesIO(images.content)) as bundle:
        assert bundle.namelist() == ["instagram-1/images/profile.jpg"]
        assert bundle.read(bundle.namelist()[0]) == b"fixture image"


def test_confirmation_prunes_unconfirmed_idcrawl_accounts(monkeypatch, tmp_path):
    monkeypatch.setattr(idcrawl_agent, "_WORKSPACE_ROOT", tmp_path)
    chosen = "https://m.facebook.com/chosen.user/"
    other = "https://www.facebook.com/other.user"
    post = "https://www.facebook.com/chosen.user/posts/1"
    raw = {
        "profiles": [
            {"platform": "Facebook", "url": chosen},
            {"platform": "Facebook", "url": other},
        ],
        "profileLinks": {"Facebook": [{"url": post}, {"url": f"{other}/posts/2"}]},
        "sections": {
            "Facebook": {"items": [{"handle": "other.user"}, {"handle": "chosen.user"}]},
            "Images": {"items": [{"caption": "Public image result"}]},
        },
    }

    with TestClient(app) as client:
        session_id = client.post(
            "/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"}
        ).json()["session_id"]
        session = session_store.get(session_id)
        session["candidates"] = [
            {"id": "chosen", "platform": "Facebook", "profile": chosen, "display_name": "Jordan Lee"},
            {"id": "other", "platform": "Facebook", "profile": other, "display_name": "Another Jordan Lee"},
        ]
        session["idcrawl_data"] = raw
        output = idcrawl_agent._session_output(session_id)
        output.mkdir(parents=True)
        parsed = output / "parse-idcrawl-results.json"
        parsed.write_text(json.dumps(raw), encoding="utf-8")
        for name in ("idcrawl-raw.json", "before-submit.png", "debug.png"):
            (output / name).write_text(other, encoding="utf-8")

        payload = {
            "session_id": session_id,
            "candidate_ids": ["chosen"],
            "authorized_scope_confirmed": True,
        }
        assert client.post("/api/candidates/confirm", json=payload).status_code == 200
        assert client.post("/api/candidates/confirm", json=payload).status_code == 200

        data = session["idcrawl_data"]
        assert [candidate["id"] for candidate in session["candidates"]] == ["chosen"]
        assert data["profiles"] == [raw["profiles"][0]]
        assert data["interactions"] == [{"url": post, "platform": "Facebook"}]
        assert data["sections"]["Facebook"]["items"] == [{"handle": "chosen.user"}]
        assert data["sections"]["Images"] == raw["sections"]["Images"]
        assert json.loads(parsed.read_text(encoding="utf-8")) == data
        assert list(output.iterdir()) == [parsed]


def test_workbook_export_consolidates_idcrawl_results_with_profile_links_and_photos():
    with TestClient(app) as client:
        created = client.post("/api/identity/verify", json={"name": "Jordan Lee", "email": "jordan@example.com"})
        session_id = created.json()["session_id"]
        session = session_store.get(session_id)
        profile = "https://www.instagram.com/example.self/"
        avatar = "https://images.example.org/avatar.jpg"
        session["selected_candidates"] = [{
            "platform": "Instagram", "profile": profile, "display_name": "Jordan Lee", "image_url": avatar,
        }]
        session["idcrawl_data"] = {
            "profiles": [
                {"platform": "Instagram", "url": profile, "name": "Jordan Lee", "bio": "Example bio"},
                {"platform": "Instagram", "url": "https://www.instagram.com/another.user/", "name": "Another account"},
            ],
            "sections": {
                "Images": {"items": [{"caption": "Public image result", "source": "example.org"}]},
                "Alumni": {"items": [{"name": "Example graduate", "school": "Example school"}]},
            },
            "profileLinks": {"Other": [{"url": "https://example.org/result", "text": "Example link"}]},
        }
        session["results"] = [{"domain": "example.org", "title": "Example"}]
        session["search_completed"] = True
        session["agent_runs"] = [
            {"source": "apify", "platform": "LinkedIn", "state": "complete", "record_count": 1, "records": [{"name": "Jordan Lee"}]},
            {"source": "facebook", "platform": "Facebook", "state": "complete", "profile_data": {"name": "Jordan Lee"}},
        ]
        response = client.get(f"/api/results/{session_id}/workbook")

    workbook = load_workbook(BytesIO(response.content))
    assert response.status_code == 200
    assert workbook.sheetnames == ["Confirmed Profiles", "Public Search", "LinkedIn Profile", "Facebook Profile"]
    sheet = workbook["Confirmed Profiles"]
    header = {cell.value: cell.column for cell in sheet[1]}
    assert sheet.cell(2, header["platform"]).value == "Instagram"
    assert sheet.cell(2, header["url"]).hyperlink.target == profile
    assert sheet.cell(2, header["profile_picture_url"]).hyperlink.target == avatar
    assert [row[0].value for row in list(sheet.rows)[1:]] == ["Confirmed profile", "Web link", "Images"]
