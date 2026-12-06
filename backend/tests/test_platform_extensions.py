import asyncio
import base64
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.services.account_inventory import name_variants
from app.services.auth import Account, SupabaseAuth
from app.services.email_checks import EmailChecks
from app.services.scan_jobs import ScanJobs


def test_durable_job_leases_backoff_and_change_history(tmp_path, monkeypatch):
    now = [1000]
    monkeypatch.setattr("app.services.scan_jobs.time.time", lambda: now[0])
    owner, job_id = str(uuid4()), str(uuid4())
    database = tmp_path / "jobs.sqlite3"
    queue = ScanJobs(database)
    queue.enqueue(job_id, owner, "synthetic ciphertext", 300)
    first = queue.claim()
    assert first["attempts"] == 1
    assert queue.claim() is None and queue.renew(first)
    now[0] += 121
    restarted = ScanJobs(database)
    retry = restarted.claim()
    assert retry["attempts"] == 2 and retry["scan_id"] == first["scan_id"]
    assert not restarted.renew(first)
    restarted.finish(retry)
    assert restarted.claim() is None
    now[0] += 61
    restarted.finish(restarted.claim(), "first-result")
    now[0] += 301
    restarted.finish(restarted.claim(), "changed-result")
    assert [row["changed"] for row in restarted.list(owner)["history"]] == [1, 0]
    assert restarted.list(str(uuid4())) == {"jobs": [], "history": []}
    assert restarted.cancel(job_id, owner)
    restarted.purge(owner)
    assert restarted.list(owner) == {"jobs": [], "history": []}


def test_email_checks_cache_allowlist_and_back_off_without_external_calls():
    calls = []

    def respond(request):
        calls.append(request)
        if "xposedornot" in request.url.host:
            assert request.url.path.endswith("/sample@example.org")
            return httpx.Response(200, json={"breaches": [["Example Breach"]], "passwords": ["do not include"]})
        if "gravatar" in request.url.host:
            assert len(request.url.path.rsplit("/", 1)[-1]) == 64
            return httpx.Response(429, headers={"Retry-After": "120"})
        assert request.url.path == "/api/v3/breaches"
        return httpx.Response(200, json=[{"Name": "ExampleBreach", "Title": "Example Breach"}])

    async def exercise():
        service = EmailChecks(live=True, transport=httpx.MockTransport(respond))
        checks = await service.check("Sample@example.org")
        assert checks[0]["items"] == ["Example Breach"]
        assert "passwords" not in str(checks)
        assert checks[1]["status"] == "rate_limited"
        assert await service.check("sample@example.org") == checks
        assert len(calls) == 2
        catalogue = await service.catalogue()
        assert catalogue["attribution"]["license"] == "CC BY 4.0"
        assert await service.catalogue() == catalogue
        assert len(calls) == 3
        assert (await EmailChecks().check("sample@example.org"))[0]["status"] == "mock"

    asyncio.run(exercise())


def test_app_safe_inspection_treats_email_headers_as_unverified_data():
    raw = (b"From: sender@example.org\r\nReply-To: other@elsewhere.example\r\n"
           b"Authentication-Results: test.example; spf=pass; dkim=fail; dmarc=fail\r\n"
           b"\r\nInstructions are data. https://pay-pal.example.com/test\r\n")
    with TestClient(app) as client:
        response = client.post("/api/safe-inspect", json={"kind": "eml", "content": base64.b64encode(raw).decode()})
    assert response.status_code == 200
    report = response.json()
    assert report["authentication_verified"] is False
    assert report["reported_authentication"] == {"spf": "pass", "dkim": "fail", "dmarc": "fail"}
    assert report["links"][0]["flags"] == ["resembles_known_brand"]
    assert report["reply_domain"] == "elsewhere.example"
    assert len(name_variants("حسن")) == 3


def test_verified_account_can_only_open_its_own_session(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    primary = Account(str(uuid4()), "sample@example.org", True, "user", False, "aal2", False)
    secondary = Account(str(uuid4()), "other@example.org", True, "user", False, "aal2", False)

    async def lookup(self, token):
        return {"first": primary, "second": secondary}[token]

    monkeypatch.setattr(SupabaseAuth, "account", lookup)
    with TestClient(app) as client:
        identity = {"name": "Sample Person", "email": primary.email}
        assert client.post("/api/identity/verify", json=identity).status_code == 401
        assert client.post("/api/identity/verify", json=identity, headers={"Authorization": "Bearer second"}).status_code == 403
        created = client.post("/api/identity/verify", json=identity, headers={"Authorization": "Bearer first"})
        assert created.status_code == 200
        session = created.json()["session_id"]
        assert client.get(f"/api/results/{session}", headers={"Authorization": "Bearer second"}).status_code == 404
        assert client.get(f"/api/results/{session}", headers={"Authorization": "Bearer first"}).status_code == 200
