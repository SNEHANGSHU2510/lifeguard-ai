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


def test_database_revision_check_is_read_only(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    url = f"sqlite:///{tmp_path / 'migration.db'}"
    engine = create_engine(url)
    assert launcher.database_status(url) == "database_migration_required"
    assert inspect(engine).get_table_names() == []
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('0003')"))
    assert launcher.database_status(url) == "database_migration_required"
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = '0004'"))
    assert launcher.database_status(url) == "ok"
    engine.dispose()


def test_database_unavailable_is_safe(monkeypatch):
    from sqlalchemy.exc import OperationalError

    def fail(*args, **kwargs):
        raise OperationalError("private-database-details", None, Exception("private-credentials"))

    monkeypatch.setattr(launcher, "create_engine", fail)
    assert launcher.database_status("postgresql://example.invalid/db") == "database_unavailable"


def test_outdated_live_database_blocks_sign_in_and_reports_migration(monkeypatch):
    from cryptography.fernet import Fernet

    cfg = Settings(
        _env_file=None,
        demo_mode=False,
        database_url="postgresql://example.invalid/db",
        token_encryption_key=Fernet.generate_key().decode(),
        google_client_id="synthetic-client",
        google_client_secret="synthetic-secret",
        gemini_api_key="synthetic-key",
    )
    monkeypatch.setattr(launcher, "settings", lambda: cfg)
    monkeypatch.setattr(launcher, "database_status", lambda _: "database_migration_required")
    with TestClient(launcher.create_app()) as client:
        health = client.get("/api/health")
        assert health.json()["status"] == "database_migration_required"
        assert health.json()["missing"] == []
        assert client.get("/api/auth/google").status_code == 503
        assert client.get("/api/dashboard").status_code == 503
        assert "synthetic-secret" not in health.text
        assert "example.invalid" not in health.text
