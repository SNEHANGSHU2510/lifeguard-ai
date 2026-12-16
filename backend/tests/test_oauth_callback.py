from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from google.auth.exceptions import InvalidValue

from app import auth, security
from app.config import settings


@pytest.fixture
def google_callback(client, monkeypatch):
    cfg = settings().model_copy(
        update={
            "demo_mode": False,
            "google_client_id": "test-client",
            "token_encryption_key": Fernet.generate_key().decode(),
        }
    )
    monkeypatch.setattr(auth, "settings", lambda: cfg)
    monkeypatch.setattr(security, "settings", lambda: cfg)
    response = client.get("/api/auth/google", follow_redirects=False)
    state = parse_qs(urlparse(response.headers["location"]).query)["state"][0]
    monkeypatch.setattr(
        auth,
        "provider_request",
        Mock(
            return_value={
                "id_token": "synthetic-id-token",
                "access_token": "synthetic-access",
                "refresh_token": "synthetic-refresh",
                "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/calendar.events",
                "expires_in": 3600,
            }
        ),
    )
    return {"state": state, "code": "synthetic-code"}


def test_callback_allows_small_clock_skew_and_creates_session(client, google_callback, monkeypatch):
    verify = Mock(
        return_value={"sub": "google-test-subject", "email": "test@example.com", "email_verified": True}
    )
    monkeypatch.setattr(auth.id_token, "verify_oauth2_token", verify)
    response = client.get("/api/auth/callback", params=google_callback, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == settings().frontend_url.rstrip("/") + "/#signed-in"
    assert verify.call_args.kwargs["clock_skew_in_seconds"] == 30
    assert verify.call_args.args[2] == "test-client"
    assert "lg_session" in response.cookies
    assert client.get("/api/me").json()["email"] == "test@example.com"
    assert client.get("/api/dashboard").status_code == 200


def test_callback_rejects_invalid_tokens_without_exposing_provider_details(
    client, google_callback, monkeypatch
):
    monkeypatch.setattr(
        auth.id_token, "verify_oauth2_token", Mock(side_effect=InvalidValue("private-provider-details"))
    )
    response = client.get("/api/auth/callback", params=google_callback)
    assert response.status_code == 400
    assert "private-provider-details" not in response.text
    assert "date and time" in response.json()["detail"]
    assert "lg_session" not in response.cookies
