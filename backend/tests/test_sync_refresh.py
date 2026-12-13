from datetime import timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from app import services
from app.config import settings
from app.db import Email, User, now
from app.providers import Google


def test_full_scan_requests_recent_non_draft_messages():
    google = Google(None, None)
    google.call = Mock(return_value={"messages": []})
    google.message_ids()
    query = google.call.call_args.kwargs["params"]["q"]
    assert "newer_than:30d" in query
    assert "-in:drafts" in query


def test_sync_prioritizes_recent_threads_then_refreshes_checkpoint(client, db, monkeypatch):
    user = db.get(User, client.get("/api/me").json()["id"])
    user.history_id = "before"
    user.daily_plan = {"steps": [{"id": "stale"}]}
    db.commit()
    timestamp = now()
    messages = {
        key: {
            "provider_id": key,
            "thread_id": thread,
            "sender": "test@example.com",
            "subject": key,
            "body": "Informational update",
            "direction": "received",
            "received_at": timestamp - timedelta(hours=age),
        }
        for key, thread, age in [
            ("older", "older-thread", 48),
            ("promise", "active-thread", 24),
            ("latest", "active-thread", 0),
        ]
    }
    google = Mock()
    google.messages.return_value = (["older"], "after")
    google.message_ids.return_value = (["promise", "latest"], None)
    google.message.side_effect = messages.__getitem__
    monkeypatch.setattr(services, "Google", Mock(return_value=google))
    monkeypatch.setattr(services, "settings", lambda: settings().model_copy(update={"demo_mode": False}))
    ingested = []
    real_ingest = services.ingest

    def capture(db, user, message):
        ingested.append(message["provider_id"])
        return real_ingest(db, user, message)

    monkeypatch.setattr(services, "ingest", capture)
    before = client.get("/api/sync/status").json()
    assert services.sync_user(db, user) == 3
    assert ingested == ["promise", "latest", "older"]
    assert user.history_id == "after"
    assert user.daily_plan == {}
    after = client.get("/api/sync/status").json()
    assert after["email_count"] == before["email_count"] + 3
    assert after["synced_at"] != before["synced_at"]
    assert client.get("/api/dashboard").json()["emails"][0]["subject"] == "latest"
    assert services.sync_user(db, user) == 0


def test_sync_failure_does_not_advance_checkpoint(client, db, monkeypatch):
    user = db.get(User, client.get("/api/me").json()["id"])
    user.history_id = "before"
    db.commit()
    google = Mock()
    google.messages.return_value = (["new"], "after")
    google.message_ids.return_value = ([], None)
    google.message.side_effect = RuntimeError("temporary failure")
    monkeypatch.setattr(services, "Google", Mock(return_value=google))
    monkeypatch.setattr(services, "settings", lambda: settings().model_copy(update={"demo_mode": False}))
    with pytest.raises(RuntimeError):
        services.sync_user(db, user)
    assert user.history_id == "before"
    assert client.get("/api/sync/status").json()["error"]


def test_sync_status_is_scoped_to_signed_in_user(client, db):
    first = client.get("/api/me").json()["id"]
    email = db.scalar(select(Email).where(Email.user_id == first))
    db.delete(email)
    db.commit()
    assert client.get("/api/sync/status").json()["email_count"] == 6
    client.post("/api/auth/demo")
    assert client.get("/api/sync/status").json()["email_count"] == 7
