"""Verify that hosted access is checked before invoking the model."""

import json

import pytest
from fastapi.testclient import TestClient

from fzulg import access
from fzulg.api import app


@pytest.fixture
def hosted(monkeypatch):
    config = dict(apiKey="web-key", authDomain="demo.firebaseapp.com", projectId="demo", appId="web-app")
    monkeypatch.setenv("K_SERVICE", "demo")
    monkeypatch.setenv("FZULG_ALLOWED_EMAILS", " Reviewer@example.com ")
    monkeypatch.setenv("FIREBASE_WEB_CONFIG", json.dumps({**config, "serverOnly": "never expose this"}))
    return config


def test_hosted_app_requires_access_configuration(hosted, monkeypatch):
    monkeypatch.delenv("FZULG_ALLOWED_EMAILS", raising=False)
    with pytest.raises(KeyError, match="FZULG_ALLOWED_EMAILS"):
        with TestClient(app):
            pytest.fail("A service with no allowlist must not start")


def test_auth_config_serves_only_public_firebase_fields(hosted, client):
    assert client.get("/auth/config").json() == {"firebase": hosted}


@pytest.mark.parametrize("route", ["extract", "estimate", "draft", "export/pdf"])
def test_hosted_routes_reject_missing_credentials_before_work(hosted, client, fake_llm, route):
    response = client.post(f"/api/{route}", json={})
    assert response.status_code == 401
    assert not fake_llm.calls


@pytest.mark.parametrize(
    ("claims", "expected_status"),
    [
        ({"email": "reviewer@example.com", "email_verified": False}, 403),
        ({"email": "visitor@example.com", "email_verified": True}, 403),
        ({"email": "Reviewer@Example.com", "email_verified": True}, 200),
    ],
)
def test_only_verified_invited_accounts_can_call_model(hosted, client, fake_llm, monkeypatch, claims, expected_status):
    monkeypatch.setattr(access, "firebase_app", lambda project_id: project_id)
    monkeypatch.setattr(access.auth, "verify_id_token", lambda token, *, app: claims)

    response = client.post("/api/estimate", json={"profile": {}}, headers={"Authorization": "Bearer firebase-token"})
    assert response.status_code == expected_status
    assert bool(fake_llm.calls) is (expected_status == 200)


def test_invalid_token_is_unauthenticated(hosted, client, monkeypatch):
    def reject(token, *, app):
        raise access.auth.InvalidIdTokenError("Invalid token")

    monkeypatch.setattr(access, "firebase_app", lambda project_id: project_id)
    monkeypatch.setattr(access.auth, "verify_id_token", reject)
    response = client.get("/api/health", headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401
