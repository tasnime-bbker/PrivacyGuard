import asyncio
import json
import subprocess
from pathlib import Path

from app.agents.idcrawl_agent import _candidate, discover
from app.agents.platform_agents import _run_linkedin, _valid_profile_url, run_platforms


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
    assert _candidate({"platform": "Twitter / X", "url": "https://x.com/example"}) is None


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

    async def fake_run(command, root, environment, timeout, progress_file, on_progress, agent_name):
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


def test_idcrawl_receives_the_exact_submitted_name_and_headless_flag(monkeypatch):
    calls = []

    async def fake_to_thread(function, command, **kwargs):
        calls.append(command)
        output_dir = Path(kwargs["env"]["IDCRAWL_OUTPUT_DIR"])
        (output_dir / "parse-idcrawl-results.json").write_text(json.dumps({"profiles": [], "sections": {"Images": {"items": []}}}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("app.agents.idcrawl_agent.asyncio.to_thread", fake_to_thread)
    result = asyncio.run(discover("  Jordan  Lee  ", "exact-name-session"))

    assert calls[0][2] == "  Jordan  Lee  "
    assert calls[0][-1] == "--headless"
    assert result["raw_data"]["sections"]["Images"]["items"] == []


def test_idcrawl_failure_returns_browser_progress_detail(monkeypatch):
    async def fake_to_thread(function, command, **kwargs):
        progress_file = Path(kwargs["env"]["IDCRAWL_PROGRESS_FILE"])
        progress_file.write_text(json.dumps({
            "phase": "paused_for_review",
            "message": "TimeoutError: IDCrawl Search button did not respond",
            "percentage": 100,
        }), encoding="utf-8")
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr("app.agents.idcrawl_agent.asyncio.to_thread", fake_to_thread)
    result = asyncio.run(discover("Jordan Lee", "failed-idcrawl-session"))

    assert result["state"] == "failed"
    assert result["message"] == "TimeoutError: IDCrawl Search button did not respond"