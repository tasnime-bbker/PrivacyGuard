import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agents.idcrawl_agent import _candidate, discover
from app.agents.platform_agents import _run_linkedin, _valid_profile_url, run_platforms
from scripts import fb_scraper


def test_facebook_timeline_ignores_home_feed_and_other_authors():
    callbacks = {}
    page = SimpleNamespace(on=lambda event, callback: callbacks.update({event: callback}))
    collector = fb_scraper.Collector(timeline=True)
    fb_scraper.attach(page, collector)

    def receive(query, post_id, actor_id):
        story = {"post_id": post_id, "creation_time": 1700000000, "actors": [{"id": actor_id}]}
        callbacks["response"](SimpleNamespace(
            url="https://www.facebook.com/api/graphql/", status=200,
            request=SimpleNamespace(headers={"x-fb-friendly-name": query}),
            text=lambda: json.dumps(story),
        ))

    receive("CometHomeContentQuery", "home-feed", "123")
    receive("ProfileCometTimelineFeedRefetchQuery", "other-author", "456")
    receive("ProfileCometTimelineFeedRefetchQuery", "profile-post", "123")
    assert "home-feed" not in collector.stories
    assert [key for key, story in collector.stories.items() if fb_scraper.profile_story(story, {"123"})] == ["profile-post"]


@pytest.mark.parametrize(("destination", "notice", "status"), [
    ("https://www.facebook.com/", "", "profile_unavailable"),
    ("https://www.facebook.com/example.friend", "", "profile_unavailable"),
    ("https://www.facebook.com/people/Example/123", "This profile is locked.", "profile_locked"),
    ("https://www.facebook.com/people/Example/123", "This profile is private.", "profile_private"),
])
def test_facebook_timeline_stops_when_redirected_or_restricted(monkeypatch, destination, notice, status):
    target = "https://www.facebook.com/people/Example/123"
    closed = []
    page = SimpleNamespace(
        url=destination, on=lambda *args: None, goto=lambda *args, **kwargs: None,
        inner_text=lambda *args, **kwargs: notice, wait_for_function=lambda *args, **kwargs: None,
        locator=lambda *args: SimpleNamespace(evaluate_all=lambda *args: []),
        eval_on_selector_all=lambda *args: [], evaluate=lambda *args: notice,
        is_closed=lambda: bool(closed), close=lambda: closed.append(True),
    )
    monkeypatch.setattr(fb_scraper, "new_page", lambda _: page)
    monkeypatch.setattr(fb_scraper, "scroll_loop", lambda *args: pytest.fail("The scraper must stop before scrolling."))
    with pytest.raises(fb_scraper.ProfileAccess) as denied:
        fb_scraper.run_timeline(None, target, [])
    assert denied.value.state == status
    assert closed


def test_idcrawl_candidates_are_limited_to_supported_profile_hosts():
    candidate = _candidate({
        "platform": "LinkedIn",
        "url": "https://tn.linkedin.com/in/example",
        "imageUrl": "https://images.example.org/profile.jpg",
        "name": "Jordan Lee",
        "match": "strong",
    })

    assert candidate is not None
    assert candidate["confidence"] == 95
    assert candidate["image_url"] == "https://images.example.org/profile.jpg"
    assert _candidate({"platform": "LinkedIn", "url": "https://example.org/profile"}) is None
    instagram = _candidate({
        "platform": "Instagram", "url": "https://www.instagram.com/example/",
        "imageUrl": "https://images.example.org/avatar.jpg",
    })
    assert instagram["platform"] == "Instagram"
    assert instagram["image_url"] == "https://images.example.org/avatar.jpg"
    inline = _candidate({
        "platform": "LinkedIn", "url": "https://www.linkedin.com/in/sample",
        "avatarDataUrl": "data:image/png;base64,cGhvdG8=",
    })
    assert inline["avatar_data_url"] == "data:image/png;base64,cGhvdG8="
    bad_image = _candidate({
        "platform": "LinkedIn", "url": "https://www.linkedin.com/in/sample",
        "avatarDataUrl": "data:image/svg+xml;base64,cGhvdG8=",
    })
    assert "avatar_data_url" not in bad_image
    assert _candidate({"platform": "X", "url": "https://x.com/example"})["platform"] == "Twitter"
    assert _candidate({"platform": "Pinterest", "url": "https://uk.pinterest.com/example"})["platform"] == "Pinterest"
    assert _candidate({"platform": "Instagram", "url": "https://instagram.com.example.org/example"}) is None


def test_platform_urls_must_match_their_provider():
    assert _valid_profile_url("https://www.facebook.com/example", "Facebook")
    assert _valid_profile_url("https://tn.linkedin.com/in/example", "LinkedIn")
    assert not _valid_profile_url("http://facebook.com/example", "Facebook")
    assert not _valid_profile_url("https://example.org/profile", "LinkedIn")


def test_linkedin_agent_reports_missing_token_without_starting_a_run(monkeypatch):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    monkeypatch.setattr("app.agents.platform_agents.dotenv_values", lambda _: {})
    runs = asyncio.run(run_platforms([{
        "platform": "LinkedIn",
        "profile": "https://linkedin.com/in/example",
    }], ["LinkedIn"], "test-session"))

    assert runs[0]["state"] == "missing_config"


def test_linkedin_agent_reads_dotenv_token_and_runs_adapter_without_network(monkeypatch, tmp_path):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    monkeypatch.setattr("app.agents.platform_agents.dotenv_values", lambda _: {"APIFY_API_TOKEN": "test-token"})
    submitted = {}

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name, *, stop_file):
        assert timeout is None
        assert stop_file == Path(environment["APIFY_STOP_FILE"])
        submitted.update({"url": environment["APIFY_PROFILE_URL"], "token": environment["APIFY_API_TOKEN"]})
        Path(environment["APIFY_OUTPUT_FILE"]).write_text(json.dumps([]), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.platform_agents._run", fake_run)
    result = asyncio.run(_run_linkedin({
        "platform": "LinkedIn",
        "profile": "https://linkedin.com/in/example",
    }, "test-session", tmp_path))

    assert result["state"] == "complete"
    assert result["record_count"] == 0
    assert submitted == {"url": "https://linkedin.com/in/example", "token": "test-token"}


@pytest.mark.parametrize(("visibility", "expected_flag"), [(None, "--visible"), ("0", "--headless")])
def test_idcrawl_receives_the_exact_submitted_name_and_browser_flag(monkeypatch, tmp_path, visibility, expected_flag):
    monkeypatch.setattr("app.agents.idcrawl_agent._WORKSPACE_ROOT", tmp_path)
    if visibility is None:
        monkeypatch.delenv("SCRAPER_BROWSER_VISIBLE", raising=False)
    else:
        monkeypatch.setenv("SCRAPER_BROWSER_VISIBLE", visibility)
    calls = []

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        assert timeout is None
        calls.append(command)
        output_dir = Path(environment["IDCRAWL_OUTPUT_DIR"])
        (output_dir / "parse-idcrawl-results.json").write_text(json.dumps({"profiles": [], "sections": {"Images": {"items": []}}}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.idcrawl_agent._run", fake_run)
    result = asyncio.run(discover("  Jordan  Lee  ", "exact-name-session"))

    assert calls[0][2] == "  Jordan  Lee  "
    assert calls[0][-1] == expected_flag
    assert result["raw_data"]["sections"]["Images"]["items"] == []


def test_idcrawl_failure_returns_browser_progress_detail(monkeypatch):
    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
        progress_file.write_text(json.dumps({
            "phase": "paused_for_review",
            "message": "TimeoutError: IDCrawl Search button did not respond",
            "percentage": 100,
        }), encoding="utf-8")
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr("app.agents.idcrawl_agent._run", fake_run)
    result = asyncio.run(discover("Jordan Lee", "failed-idcrawl-session"))

    assert result["state"] == "failed"
    assert result["message"] == "TimeoutError: IDCrawl Search button did not respond"
