from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app import services
from app.config import settings
from app.db import User, now
from app.schemas import Analysis, provider_schema


def test_generation_schema_preserves_title_field_and_local_constraints():
    schema = provider_schema(Analysis)
    extraction = schema["$defs"]["Extraction"]
    assert "title" in extraction["properties"]
    assert set(extraction["required"]) <= set(extraction["properties"])
    assert "maxLength" not in extraction["properties"]["title"]
    with pytest.raises(ValidationError):
        Analysis.model_validate({"score": 101, "summary": "x", "reason": "x"})
    with pytest.raises(ValidationError):
        Analysis.model_validate(
            {
                "score": 10,
                "summary": "x",
                "reason": "x",
                "actions": [
                    {
                        "key": "x",
                        "kind": "responsibility",
                        "title": "x",
                        "owner": "me",
                        "deadline": "2026-12-20T09:00:00",
                        "confidence": 0.8,
                        "evidence": "x",
                    }
                ],
            }
        )


def test_manual_sync_returns_accepted_without_running_in_request(client, monkeypatch):
    executor = Mock()
    monkeypatch.setattr(services, "sync_executor", executor)
    response = client.post("/api/sync")
    assert response.status_code == 202
    assert response.json()["started"] is True
    assert client.get("/api/sync/status").json()["progress"]["status"] == "queued"
    assert client.post("/api/sync").json()["started"] is False
    assert executor.submit.call_count == 1


def test_batch_commits_before_download_of_next_batch_and_retains_checkpoint(client, db, monkeypatch):
    user = db.get(User, client.get("/api/me").json()["id"])
    user.history_id = "before"
    db.commit()
    google = Mock()
    google.messages.return_value = (["new", "later"], "after")
    google.message_ids.return_value = (["new", "later"], None)
    google.message.side_effect = lambda key: {
        "provider_id": key,
        "thread_id": key,
        "sender": "test@example.com",
        "subject": "Synthetic notice",
        "body": "An informational update",
        "direction": "received",
        "received_at": now(),
    }
    monkeypatch.setattr(services, "Google", Mock(return_value=google))
    monkeypatch.setattr(
        services, "settings", lambda: settings().model_copy(update={"demo_mode": False, "sync_batch_size": 1})
    )
    assert services.sync_user(db, user) == 1
    assert google.message.call_count == 1
    assert user.history_id == "before"
    progress = client.get("/api/sync/status").json()["progress"]
    assert progress["processed"] == 1
    assert progress["remaining"] == 1
    assert progress["status"] == "partial"
    assert services.sync_user(db, user) == 1
    assert user.history_id == "after"
    assert services.get_sync_progress(user.id)["status"] == "completed"


def test_errors_identify_service_without_provider_payload():
    assert "quota" in services.safe_sync_error(SimpleNamespace(code=429), "analyzing")
    assert "Gemini" in services.safe_sync_error(SimpleNamespace(code=503), "analyzing")
    assert "Gmail" in services.safe_sync_error(SimpleNamespace(code=403), "fetching")
    assert "database" in services.safe_sync_error(RuntimeError("private data"), "saving")
