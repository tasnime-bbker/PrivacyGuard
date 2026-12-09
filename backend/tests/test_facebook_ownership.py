import base64
import json
from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.services import facebook_ownership, session_results
from app.services.auth import Account, SupabaseAuth
from app.services.session_store import session_store

PROFILE = "https://www.facebook.com/example.identity"
FACEBOOK_ID = "567890"
HTTP_ORIGIN = "http://127.0.0.1:3000"
HTTPS_ORIGIN = "https://localhost:3000"
PRIMARY = {"Authorization": "Bearer primary"}
SECONDARY = {"Authorization": "Bearer secondary"}


def picture_bytes(reverse=False):
    row = bytes(224 - 28 * index if reverse else 28 * index for index in range(9))
    with Image.frombytes("L", (9, 8), row * 8) as image:
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


@pytest.fixture
def account_client(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("APP_ORIGIN", HTTP_ORIGIN)
    monkeypatch.setenv("APP_HTTPS_ORIGIN", HTTPS_ORIGIN)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("GUARDIAN_ENABLED", "false")
    monkeypatch.setenv("SCAN_ARCHIVE_MODE", "mock")
    monkeypatch.setenv("JOBS_ENABLED", "false")
    monkeypatch.setenv("PRIVACYGUARD_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("FACEBOOK_APP_ID", "123456")
    monkeypatch.setenv("FACEBOOK_APP_SECRET", "fake-app-secret")
    monkeypatch.setenv("FACEBOOK_REDIRECT_URI", f"{HTTP_ORIGIN}/auth/facebook/callback")
    monkeypatch.setenv("FACEBOOK_PROFILE_BINDINGS", json.dumps({PROFILE: FACEBOOK_ID}))
    monkeypatch.setattr(session_results, "_ROOT", tmp_path)
    accounts = {
        "primary": Account(str(uuid4()), "primary@example.org", True, "user", False),
        "secondary": Account(str(uuid4()), "secondary@example.org", True, "user", False),
    }

    async def account(self, token):
        if token not in accounts:
            raise HTTPException(401, "Sign in to continue.")
        return accounts[token]

    monkeypatch.setattr(SupabaseAuth, "account", account)
    with TestClient(app, base_url=HTTP_ORIGIN) as client:
        yield client


def scan(client, headers=PRIMARY):
    username = headers["Authorization"].split()[-1]
    response = client.post("/api/identity/verify", headers=headers, json={
        "name": "José Álvarez", "email": f"{username}@example.org",
    })
    assert response.status_code == 200
    session_id = response.json()["session_id"]
    session = session_store.get(session_id)
    session.update(
        candidates=[{
            "id": "facebook-candidate", "profile": PROFILE, "platform": "Facebook",
            "display_name": "  JOSE    Alvarez  ",
            "avatar_data_url": "data:image/png;base64," + base64.b64encode(picture_bytes()).decode(),
        }],
        discovery_state="complete",
    )
    return session_id


def start(client, session_id, headers=PRIMARY, *, origin=HTTP_ORIGIN):
    response = client.post("/api/candidates/facebook/start", headers=headers, json={
        "session_id": session_id, "candidate_id": "facebook-candidate",
    })
    assert response.status_code == 200, response.text
    authorization = urlsplit(response.json()["authorization_url"])
    assert authorization.hostname == "www.facebook.com"
    assert authorization.path == "/v21.0/dialog/oauth"
    params = parse_qs(authorization.query)
    assert params["redirect_uri"] == [f"{origin}/auth/facebook/callback"]
    assert params["scope"] == ["public_profile"]
    assert params["response_type"] == ["code"]
    state = params["state"][0]
    assert json.loads(state)["candidateId"] == "facebook-candidate"
    return state


def complete(client, state, headers=PRIMARY):
    return client.post("/api/candidates/facebook/complete", headers=headers, json={"state": state, "code": "fake-code"})


def confirm(client, session_id, skip=False):
    return client.post("/api/candidates/confirm", headers=PRIMARY, json={
        "session_id": session_id, "candidate_ids": ["facebook-candidate"], "authorized_scope_confirmed": True,
        "skip_facebook_verification_for_testing": skip,
    })


def graph_stub(monkeypatch, *, provider_id=FACEBOOK_ID, name="José Álvarez", silhouette=False, reverse=False, origin=HTTP_ORIGIN):
    async_client = httpx.AsyncClient
    calls = []

    def respond(request):
        calls.append((request.url.host, request.url.path))
        if request.url.path == "/v21.0/oauth/access_token":
            assert request.url.host == "graph.facebook.com"
            assert request.url.params["code"] == "fake-code"
            assert request.url.params["redirect_uri"] == f"{origin}/auth/facebook/callback"
            return httpx.Response(200, json={"access_token": "fake-token"})
        if request.url.path == "/v21.0/me":
            assert request.url.params["fields"] == "id,name,picture.type(large)"
            assert request.headers["Authorization"] == "Bearer fake-token"
            return httpx.Response(200, json={
                "name": name, "id": provider_id, "picture": {"data": {
                    "is_silhouette": silhouette, "url": "https://test.fbcdn.net/photo.png",
                }},
            })
        assert request.url.host == "test.fbcdn.net"
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=picture_bytes(reverse))

    monkeypatch.setattr(facebook_ownership.httpx, "AsyncClient", lambda **kwargs: async_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    return calls


@pytest.mark.parametrize("origin", [HTTP_ORIGIN, HTTPS_ORIGIN])
def test_facebook_oauth_binds_candidate_and_rejects_replay_and_reuse(account_client, monkeypatch, origin):
    client = account_client
    calls = graph_stub(monkeypatch, origin=origin)
    session_id = scan(client)
    assert confirm(client, session_id).status_code == 403
    primary = {**PRIMARY, "Origin": origin}
    secondary = {**SECONDARY, "Origin": origin}
    state = start(client, session_id, primary, origin=origin)
    assert complete(client, state, SECONDARY).status_code == 404
    tampered = json.loads(state)
    tampered["csrfToken"] += "!"
    assert complete(client, json.dumps(tampered)).status_code == 400
    assert calls == []

    result = complete(client, state, primary)
    assert result.status_code == 200 and result.json() == {"verified": True}
    assert complete(client, state).status_code == 400
    candidates = client.post("/api/discovery/idcrawl", headers=PRIMARY, json={
        "session_id": session_id, "authorized_scope": True,
    }).json()["candidates"]
    assert candidates[0]["facebook_verified"] is True
    assert "facebook_app_scoped_id" not in candidates[0]
    assert session_store.get(session_id)["facebook_verifications"]["facebook-candidate"]["facebook_app_scoped_id"] == FACEBOOK_ID
    assert confirm(client, session_id).status_code == 200

    other_session = scan(client, SECONDARY)
    other_state = start(client, other_session, secondary, origin=origin)
    rejected = complete(client, other_state, secondary)
    assert rejected.status_code == 409
    status = client.get(f"/api/session/{other_session}/facebook-verification/facebook-candidate", headers=SECONDARY)
    assert status.json()["status"] == "failed"
    assert "already linked" in status.json()["message"]


@pytest.mark.parametrize(("case", "expected_status", "expected_error"), [
    ({"provider_id": "000123"}, 403, "does not own"),
    ({"silhouette": True}, 422, "custom Facebook profile photo"),
    ({"name": "Jane Doe"}, 422, "name does not match"),
    ({"reverse": True}, 422, "photo does not match"),
])
def test_facebook_rejects_invalid_identity_or_photo(account_client, monkeypatch, case, expected_status, expected_error):
    graph_stub(monkeypatch, **case)
    session_id = scan(account_client)
    response = complete(account_client, start(account_client, session_id))
    assert response.status_code == expected_status
    assert expected_error in response.json()["error"]["message"]
    assert confirm(account_client, session_id).status_code == 403


def test_local_testing_switches_are_enforced_by_the_server(account_client, monkeypatch):
    client = account_client
    session_id = scan(client)
    alternate_identity = {"name": "José Álvarez", "email": "alternate@example.org"}
    assert client.post("/api/identity/verify", headers=PRIMARY, json=alternate_identity).status_code == 403
    alternate_identity["use_test_email"] = True
    assert client.post("/api/identity/verify", headers=PRIMARY, json=alternate_identity).status_code == 200
    assert confirm(client, session_id, skip=True).status_code == 200

    monkeypatch.setenv("APP_ENV", "production")
    assert client.get("/api/health").json()["local_testing"] is False
    assert client.post("/api/identity/verify", headers=PRIMARY, json=alternate_identity).status_code == 403
    assert confirm(client, session_id, skip=True).status_code == 403
    assert client.post("/api/search/platforms", headers=PRIMARY, json={
        "session_id": session_id, "allowed_platform_ids": ["Facebook"],
    }).status_code == 403
