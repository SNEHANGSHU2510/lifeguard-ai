from unittest.mock import Mock

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.db import Email, User, now
from app.providers import Google
from app.schemas import Analysis, Extraction, category
from app.services import ingest


def test_category_thresholds_and_structured_validation():
    assert [category(s) for s in [0, 20, 40, 65, 85, 100]] == [
        "Negligible",
        "Low",
        "Moderate",
        "High",
        "Critical",
        "Critical",
    ]
    with pytest.raises(ValidationError):
        Analysis(score=101, summary="x", reason="x")
    with pytest.raises(ValidationError):
        Extraction(
            key="x",
            kind="commitment",
            title="test",
            owner="me",
            deadline="2026-12-20T10:00:00",
            confidence=0.8,
            evidence="x",
        )


def test_gmail_history_pagination():
    google = Google(None, None)
    google.call = Mock(
        side_effect=[
            {
                "history": [{"messagesAdded": [{"message": {"id": "a"}}]}],
                "nextPageToken": "next",
                "historyId": "9",
            },
            {
                "history": [{"messagesAdded": [{"message": {"id": "b"}}, {"message": {"id": "a"}}]}],
                "historyId": "10",
            },
        ]
    )
    assert google.message_ids("3") == (["a", "b"], "10")
    assert google.call.call_args.kwargs["params"]["pageToken"] == "next"


def test_expired_history_falls_back_without_skipping_arrivals():
    google = Google(None, None)
    error = httpx.HTTPStatusError(
        "expired", request=httpx.Request("GET", "https://example.com"), response=httpx.Response(404)
    )
    google.call = Mock(return_value={"historyId": "100"})
    google.message_ids = Mock(side_effect=[error, (["a"], None)])
    assert google.messages("1") == (["a"], "100")


def test_ingestion_duplicate_prevention(client, db):
    user = db.get(User, client.get("/api/me").json()["id"])
    message = dict(
        provider_id="unique",
        thread_id="thread",
        sender=user.email,
        subject="Please submit report",
        body="I will send the report tomorrow.",
        direction="sent",
        received_at=now(),
    )
    assert ingest(db, user, message)
    assert not ingest(db, user, message)
    assert len(db.scalars(select(Email).where(Email.provider_id == "unique")).all()) == 1
