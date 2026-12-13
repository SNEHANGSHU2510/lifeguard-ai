from fastapi.testclient import TestClient

from app import launcher
from app.config import Settings


def test_missing_live_credentials_are_reported_without_secret_values(monkeypatch):
    cfg = Settings(
        _env_file=None,
        demo_mode=False,
        database_url="",
        token_encryption_key="invalid-secret-value",
        google_client_id="",
        google_client_secret="",
        gemini_api_key="",
    )
    monkeypatch.setattr(launcher, "settings", lambda: cfg)
    with TestClient(launcher.create_app()) as client:
        response = client.get("/api/health")
        assert response.json()["demo"] is False
        assert response.json()["status"] == "configuration_required"
        assert "invalid-secret-value" not in response.text
        assert "GEMINI_API_KEY" in response.json()["missing"]
        assert client.post("/api/auth/demo").status_code == 503
