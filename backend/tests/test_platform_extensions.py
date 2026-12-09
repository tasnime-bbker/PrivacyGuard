import asyncio
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.services.account_inventory import name_variants
from app.services.auth import (
    ACCESS,
    EMAIL_CALLBACK,
    EMAIL_VERIFIER,
    GOOGLE_CALLBACK,
    GOOGLE_VERIFIER,
    REFRESH,
    Account,
    SupabaseAuth,
)
from app.services.email_checks import EmailChecks
from app.services.scan_jobs import ScanJobs
from app.services.session_store import session_store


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


@pytest.mark.parametrize(("provider_error", "expected_message"), [
    ("Error sending confirmation email", "Supabase could not complete email confirmation. Check the project's Auth Logs."),
    ("Database error saving new user", "Supabase could not save the new account. Check the project's Auth Logs."),
    ("Email address not authorized", "Supabase blocked the confirmation email. Use a project team email or configure custom SMTP."),
    ("Private provider diagnostic", "Supabase could not create the account (HTTP 500). Check the project's Auth Logs."),
])
def test_signup_reports_supabase_error_without_leaking_diagnostics(monkeypatch, caplog, provider_error, expected_message):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    monkeypatch.setenv("SUPABASE_URL", "https://supabase.example.org")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "synthetic-key")
    async_client = httpx.AsyncClient

    def respond(request):
        assert request.url.path == "/auth/v1/signup"
        return httpx.Response(500, json={"msg": provider_error})

    monkeypatch.setattr("app.services.auth.httpx.AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(respond), **options,
    ))
    with TestClient(app) as client:
        response = client.post("/api/auth/signup", json={"email": "sample@example.org", "password": "example-password"})

    assert response.status_code == 503
    assert response.json()["error"]["message"] == expected_message
    assert "Private provider diagnostic" not in caplog.text


@pytest.mark.parametrize("origin", ["http://127.0.0.1:3000", "https://localhost:3000"])
def test_email_signup_link_confirms_and_signs_in_the_signup_browser(monkeypatch, origin):
    credentials = {"email": "sample@example.org", "password": "example-password"}
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:3000")
    monkeypatch.setenv("APP_HTTPS_ORIGIN", "https://localhost:3000")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    monkeypatch.setenv("SUPABASE_URL", "https://supabase.example.org")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "synthetic-key")
    async_client = httpx.AsyncClient
    signup_payload = {}
    verifier = None
    exchange_codes = []
    account_id = str(uuid4())

    def respond(request):
        match request.url.path:
            case "/auth/v1/signup":
                assert request.url.params["redirect_to"] == f"{origin}{EMAIL_CALLBACK}"
                signup_payload.update(json.loads(request.content))
                if signup_payload["email"] == "auto@example.org":
                    return httpx.Response(200, json={"access_token": "auto-access", "refresh_token": "auto-refresh"})
                return httpx.Response(200, json={"id": account_id})
            case "/auth/v1/token":
                assert request.url.params["grant_type"] == "pkce"
                payload = json.loads(request.content)
                assert payload["code_verifier"] == verifier
                exchange_codes.append(payload["auth_code"])
                if payload["auth_code"] != "email-code":
                    return httpx.Response(400, json={"error_code": "bad_code_verifier"})
                return httpx.Response(200, json={"access_token": "email-access", "refresh_token": "email-refresh"})
            case "/auth/v1/user":
                assert request.headers["Authorization"] == "Bearer email-access"
                return httpx.Response(200, json={
                    "id": account_id, "email": credentials["email"], "email_confirmed_at": "2026-01-01T00:00:00Z",
                })
            case _:
                raise AssertionError(f"Unexpected auth path {request.url.path}")

    monkeypatch.setattr("app.services.auth.httpx.AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(respond), **options,
    ))
    with TestClient(app, base_url=origin, follow_redirects=False) as client:
        expired = client.get(f"{EMAIL_CALLBACK}?error_code=otp_expired")
        assert expired.headers["Location"] == f"{origin}/account?confirmation=failed"
        other_browser = client.get(f"{EMAIL_CALLBACK}?code=email-code")
        assert other_browser.headers["Location"] == f"{origin}/account?confirmation=signin"
        assert exchange_codes == []

        signup = client.post("/api/auth/signup", headers={"Origin": origin}, json=credentials)
        assert signup.json() == {"verification_required": True}
        verifier = client.cookies.get(EMAIL_VERIFIER)
        assert verifier
        assert signup_payload == {
            **credentials,
            "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="),
            "code_challenge_method": "s256",
        }
        assert all(attribute in signup.headers["Set-Cookie"] for attribute in ("HttpOnly", "SameSite=lax", "Max-Age=3600"))
        assert ("; Secure" in signup.headers["Set-Cookie"]) == origin.startswith("https:")
        assert client.cookies.get(ACCESS) is None

        unmatched = client.get(f"{EMAIL_CALLBACK}?code=unrelated-code")
        assert unmatched.headers["Location"] == f"{origin}/account?confirmation=signin"
        assert client.cookies.get(ACCESS) is None

        complete = client.get(f"{EMAIL_CALLBACK}?code=email-code")
        assert complete.status_code == 303 and complete.headers["Location"] == f"{origin}/account"
        assert complete.headers["Referrer-Policy"] == "no-referrer"
        assert client.cookies.get(EMAIL_VERIFIER) is None
        assert client.cookies.get(ACCESS) == "email-access"
        assert client.cookies.get(REFRESH) == "email-refresh"
        assert client.get("/api/auth/status").json()["verified"] is True

        immediate = client.post("/api/auth/signup", json={**credentials, "email": "auto@example.org"})
        assert immediate.json() == {"verification_required": False}
        assert client.cookies.get(ACCESS) == "auto-access"
        assert client.cookies.get(EMAIL_VERIFIER) is None


@pytest.mark.parametrize("origin", ["http://127.0.0.1:3000", "https://localhost:3000"])
def test_google_sign_in_exchanges_code_and_uses_the_existing_session(monkeypatch, origin):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:3000")
    monkeypatch.setenv("APP_HTTPS_ORIGIN", "https://localhost:3000")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    monkeypatch.setenv("SUPABASE_URL", "https://supabase.example.org")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "synthetic-key")
    async_client = httpx.AsyncClient
    verifier = None
    account_id = str(uuid4())
    claims = base64.urlsafe_b64encode(b'{"aal":"aal1"}').decode().rstrip("=")
    access = f"synthetic.{claims}.token"

    def respond(request):
        assert request.headers["apikey"] == "synthetic-key"
        match request.url.path:
            case "/auth/v1/settings":
                return httpx.Response(200, json={"external": {"google": True}})
            case "/auth/v1/token":
                assert request.url.params["grant_type"] == "pkce"
                payload = json.loads(request.content)
                assert payload["code_verifier"] == verifier
                if payload["auth_code"] != "google-code":
                    return httpx.Response(400, json={"error_code": "bad_code_verifier"})
                return httpx.Response(200, json={"access_token": access, "refresh_token": "synthetic-refresh"})
            case "/auth/v1/user":
                assert request.headers["Authorization"] == f"Bearer {access}"
                return httpx.Response(200, json={
                    "id": account_id, "email": "sample@example.org", "email_confirmed_at": "2026-01-01T00:00:00Z",
                    "factors": [{"factor_type": "totp", "status": "verified"}],
                    "user_metadata": {"role": "admin"},
                })
            case _:
                raise AssertionError(f"Unexpected auth path {request.url.path}")

    monkeypatch.setattr("app.services.auth.httpx.AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(respond), **options,
    ))
    with TestClient(app, base_url=origin, follow_redirects=False) as client:
        assert client.get("/api/auth/providers").json() == {"google": True}
        missing = client.get(f"{GOOGLE_CALLBACK}?code=google-code")
        assert missing.headers["Location"] == f"{origin}/account?google=failed"

        start = client.post("/api/auth/google/start", headers={"Origin": origin})
        assert start.status_code == 200
        verifier = client.cookies.get(GOOGLE_VERIFIER)
        assert verifier
        assert all(attribute in start.headers["Set-Cookie"] for attribute in ("HttpOnly", "SameSite=lax", "Max-Age=600"))
        assert ("; Secure" in start.headers["Set-Cookie"]) == origin.startswith("https:")
        consent = urlsplit(start.json()["url"])
        assert consent.hostname == "supabase.example.org" and consent.path == "/auth/v1/authorize"
        assert parse_qs(consent.query) == {
            "provider": ["google"],
            "redirect_to": [f"{origin}{GOOGLE_CALLBACK}"],
            "code_challenge": [base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")],
            "code_challenge_method": ["s256"],
        }

        failed = client.get(f"{GOOGLE_CALLBACK}?code=unrelated-code")
        assert failed.headers["Location"] == f"{origin}/account?google=failed"
        assert client.cookies.get(ACCESS) is None
        complete = client.get(f"{GOOGLE_CALLBACK}?code=google-code")
        assert complete.status_code == 303 and complete.headers["Location"] == f"{origin}/account"
        assert complete.headers["Referrer-Policy"] == "no-referrer"
        assert client.cookies.get(GOOGLE_VERIFIER) is None
        assert client.cookies.get(ACCESS) == access
        assert client.cookies.get(REFRESH) == "synthetic-refresh"
        status = client.get("/api/auth/status").json()
        assert status["signed_in"] and status["verified"] and status["email"] == "sample@example.org"
        assert client.get("/api/me/scans").status_code == 200
        assert client.get("/api/admin/summary").status_code == 403


def test_rejected_browser_session_returns_to_signed_out_status(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")

    async def reject(self, token):
        raise HTTPException(401, "Invalid authentication session.")

    monkeypatch.setattr(SupabaseAuth, "account", reject)
    with TestClient(app) as client:
        client.cookies.set(ACCESS, "expired-session", path="/")
        status = client.get("/api/auth/status")
        assert status.json() == {"enabled": True, "signed_in": False}
        assert status.headers["Set-Cookie"].startswith(f"{ACCESS}=")
        assert "Max-Age=0" in status.headers["Set-Cookie"]
        assert client.get("/api/auth/status", headers={"Authorization": "Bearer expired-session"}).status_code == 401


@pytest.mark.parametrize(("email", "verification_status"), [
    ("sample@example.org", "email_verified"),
    ("alternate@example.org", "self_attestation_required"),
])
def test_verified_account_can_only_open_its_own_session(monkeypatch, email, verification_status):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:3000")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    primary = Account(str(uuid4()), "sample@example.org", True, "user", False)
    secondary = Account(str(uuid4()), "other@example.org", True, "user", False)
    admin = Account(str(uuid4()), "admin@example.org", True, "admin", False)
    unverified_admin = Account(str(uuid4()), "pending@example.org", False, "admin", False)

    async def lookup(self, token):
        return {"first": primary, "second": secondary, "admin": admin, "unverified": unverified_admin}[token]

    monkeypatch.setattr(SupabaseAuth, "account", lookup)
    with TestClient(app) as client:
        assert client.get("/api/admin/summary").status_code == 401
        assert client.get("/api/admin/summary", headers={"Authorization": "Bearer admin"}).status_code == 200
        assert client.get("/api/admin/summary", headers={"Authorization": "Bearer unverified"}).status_code == 403
        identity = {"name": "Sample Person", "email": email}
        assert client.post("/api/identity/verify", json=identity).status_code == 401
        assert client.post("/api/identity/verify", json=identity, headers={"Authorization": "Bearer unverified"}).status_code == 403
        headers = {"Authorization": "Bearer first"}
        if email != primary.email:
            assert client.post("/api/identity/verify", json=identity, headers=headers).status_code == 403
            identity["use_test_email"] = True
        created = client.post("/api/identity/verify", json=identity, headers=headers)
        assert created.status_code == 200
        assert created.json()["verification_status"] == verification_status
        session = created.json()["session_id"]
        assert session_store.get(session)["identity"]["email"] == email
        assert client.get(f"/api/results/{session}", headers={"Authorization": "Bearer second"}).status_code == 404
        assert client.get(f"/api/results/{session}", headers=headers).status_code == 200
