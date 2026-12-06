import asyncio

import httpx
import pytest

from app.agents.google_dork_agent import (
    ExposureSearchError,
    build_queries,
    category_of,
    exact_match,
    search_self,
)


def test_build_queries_uses_name_and_email_without_phone():
    queries = build_queries({
        "name": "Jordan Lee",
        "email": "jordan@example.com",
        "phone": "+216 00 000 000",
    })

    assert queries[0] == ('"Jordan Lee"', "name", "Jordan Lee")
    assert queries[1] == ('"jordan@example.com"', "email", "jordan@example.com")
    assert len(queries) == 2


def test_name_query_preserves_the_submitted_text_exactly():
    assert build_queries({"name": "  Jordan  Lee  ", "email": "", "phone": ""}) == [
        ('"  Jordan  Lee  "', "name", "  Jordan  Lee  ")
    ]


def test_exact_match_checks_result_text():
    assert exact_match("name", "Jordan Lee", "Jordan Lee profile", "")
    assert exact_match("email", "jordan@example.com", "Contact", "jordan@example.com")
    assert exact_match("phone", "+216 00 000 000", "", "Call 00 000 000")
    assert not exact_match("name", "Jordan Lee", "Jordan Li", "")


def test_result_domains_are_classified():
    assert category_of("github.com") == "code / public repo"
    assert category_of("example.org") == "other website"


def test_search_requires_server_side_api_key(monkeypatch):
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)
    monkeypatch.setattr("app.agents.google_dork_agent.dotenv_values", lambda _: {})

    with pytest.raises(ExposureSearchError):
        asyncio.run(search_self({"name": "Jordan Lee", "email": "jordan@example.com", "phone": ""}))


def test_search_uses_serper_and_maps_public_findings(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"organic": [{
                "title": "Jordan Lee profile",
                "link": "https://github.com/jordanlee",
                "snippet": "A profile for Jordan Lee.",
            }]}

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, headers, json):
            calls.append((url, headers, json))
            return FakeResponse()

    monkeypatch.setenv("SEARCH_API_KEY", "test-key")
    monkeypatch.setattr("app.agents.google_dork_agent.httpx.AsyncClient", FakeClient)
    findings = asyncio.run(search_self({"name": "Jordan Lee", "email": "jordan@example.com", "phone": "+216 00 000 000"}))

    assert calls[0][0] == "https://google.serper.dev/search"
    assert calls[0][1]["X-API-KEY"] == "test-key"
    assert [call[2]["q"] for call in calls] == ['"Jordan Lee"', '"jordan@example.com"']
    assert findings[0]["domain"] == "github.com"
    assert findings[0]["exact_match"] is True


def test_search_reports_zero_results_as_successful_query_progress(monkeypatch):
    updates = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"organic": []}

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setenv("SEARCH_API_KEY", "test-key")
    monkeypatch.setattr("app.agents.google_dork_agent.httpx.AsyncClient", FakeClient)
    findings = asyncio.run(search_self(
        {"name": "Jordan Lee", "email": "", "phone": ""},
        updates.append,
    ))

    assert findings == []
    assert updates[-1]["state"] == "complete"
    assert updates[-1]["result_count"] == 0


def test_empty_quoted_name_retries_once_and_keeps_exact_matches(monkeypatch):
    calls = []
    updates = []

    def respond(request):
        import json

        query = json.loads(request.content)["q"]
        calls.append(query)
        rows = [
            {"title": "Jordan Lee profile", "link": "https://example.org/match", "snippet": ""},
            {"title": "Jordan Smith profile", "link": "https://example.org/unrelated", "snippet": ""},
        ] if query == "Jordan Lee" else []
        return httpx.Response(200, json={"organic": rows})

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setenv("SEARCH_API_KEY", "test-key")
    monkeypatch.setattr("app.agents.google_dork_agent.httpx.AsyncClient", lambda **_: client)

    findings = asyncio.run(search_self({"name": "Jordan Lee", "email": "jordan@example.com"}, updates.append))

    assert calls == ['"Jordan Lee"', "Jordan Lee", '"jordan@example.com"']
    assert [finding["url"] for finding in findings] == ["https://example.org/match"]
    assert findings[0]["exact_match"] is True
    finished = [update for update in updates if update["state"] == "complete"]
    assert [update["result_count"] for update in finished] == [1, 0]
    assert "Retried the name" in finished[0]["message"]


def test_search_reports_provider_http_errors_as_failures(monkeypatch):
    updates = []

    class FakeResponse:
        def raise_for_status(self):
            request = httpx.Request("POST", "https://google.serper.dev/search")
            response = httpx.Response(401, request=request)
            response.raise_for_status()

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setenv("SEARCH_API_KEY", "test-key")
    monkeypatch.setattr("app.agents.google_dork_agent.httpx.AsyncClient", FakeClient)
    with pytest.raises(ExposureSearchError, match="HTTP 401"):
        asyncio.run(search_self({"name": "Jordan Lee", "email": "", "phone": ""}, updates.append))

    assert updates[-1]["state"] == "failed"
    assert "HTTP 401" in updates[-1]["message"]
