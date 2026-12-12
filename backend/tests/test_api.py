from datetime import timedelta

import pymupdf
from sqlalchemy import select

from app.db import Email, Item, User, now
from app.intelligence import persist_analysis
from app.schemas import Analysis, Update


def test_dashboard_and_persistent_status(client):
    data = client.get("/api/dashboard").json()
    assert data["stats"]["emails"] == 7
    assert data["stats"]["overdue"] == 1
    item = data["items"][0]
    assert client.patch("/api/items/" + item["id"], json={"status": "completed"}).status_code == 200
    assert client.get("/api/dashboard").json()["stats"]["completed"] == 1
    assert client.patch("/api/items/" + item["id"], json={"status": "invalid"}).status_code == 422


def test_cross_user_isolation(client):
    first = client.get("/api/dashboard").json()
    client.post("/api/auth/demo")
    second = client.get("/api/dashboard").json()
    assert {e["id"] for e in first["emails"]}.isdisjoint(e["id"] for e in second["emails"])
    assert client.get("/api/emails/" + first["emails"][0]["id"]).status_code == 404
    assert (
        client.patch("/api/items/" + first["items"][0]["id"], json={"status": "completed"}).status_code == 404
    )
    assert (
        client.post(
            "/api/items/" + first["items"][0]["id"] + "/calendar", json={"approved": True}
        ).status_code
        == 404
    )


def test_auth_csrf_and_logout(client):
    assert client.post("/api/sync", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/dashboard").status_code == 401


def test_feedback_and_calendar_approval(client):
    data = client.get("/api/dashboard").json()
    email = data["emails"][0]
    assert client.post(f"/api/emails/{email['id']}/feedback", json={"score": 101}).status_code == 422
    assert client.post(f"/api/emails/{email['id']}/feedback", json={"score": 10}).status_code == 200
    item = data["items"][0]
    path = f"/api/items/{item['id']}/calendar"
    assert client.post(path, json={"approved": False}).status_code == 422
    one = client.post(path, json={"approved": True}).json()
    assert client.post(path, json={"approved": True}).json() == one
    assert one["demo"] is True
    assert client.get("/api/calendar").json()["conflicts"]


def test_document_extraction_dedupe_and_validation(client):
    content = b"Please pay the invoice. Payment deadline 2026-12-25T09:00:00+05:30."
    response = client.post("/api/documents", files={"file": ("invoice.txt", content, "text/plain")})
    assert response.status_code == 200
    assert response.json()["analysis"]["actions"][0]["deadline"].endswith("+05:30")
    assert client.post("/api/documents", files={"file": ("invoice.txt", content)}).json()["duplicate"]
    assert client.post("/api/documents", files={"file": ("bad.exe", content)}).status_code == 415
    assert client.post("/api/documents", files={"file": ("bad.pdf", b"not a PDF")}).status_code == 422
    assert client.post("/api/documents", files={"file": ("empty.txt", b"")}).status_code == 422
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Please complete the registration.")
        blob = pdf.tobytes()
    assert client.post("/api/documents", files={"file": ("registration.pdf", blob)}).status_code == 200


def test_notifications_opt_in_and_deduplication(client):
    prefs = client.get("/api/me").json()["preferences"]
    assert client.put("/api/preferences", json=prefs | {"whatsapp_enabled": True}).status_code == 422
    prefs.update(whatsapp_enabled=True, whatsapp_number="+919876543210", daily_hour=0)
    assert client.put("/api/preferences", json=prefs).status_code == 200
    client.post("/api/notifications/preview")
    first = client.get("/api/dashboard").json()["notifications"]
    client.post("/api/notifications/preview")
    second = client.get("/api/dashboard").json()["notifications"]
    assert len(first) == len(second) > 0
    assert all(n["status"] == "simulated" for n in second)
    assert client.put("/api/preferences", json=prefs | {"timezone": "Invalid/Zone"}).status_code == 422


def test_completion_evidence_and_deadline_history_are_scoped(client, db):
    user_id = client.get("/api/me").json()["id"]
    user = db.get(User, user_id)
    item = db.scalar(select(Item).where(Item.user_id == user_id))
    updated_deadline = now() + timedelta(days=8)
    analysis = Analysis(
        score=50,
        summary="Delivered",
        reason="Evidence",
        updates=[
            Update(item_id=item.id, change="completion", confidence=0.99, evidence="The report is attached."),
            Update(
                item_id=item.id,
                change="deadline",
                deadline=updated_deadline,
                confidence=0.95,
                evidence="New deadline",
            ),
        ],
    )
    persist_analysis(db, user, "new-source", "wrong-thread", analysis)
    assert item.status == "pending"
    persist_analysis(db, user, "new-source", item.thread_id, analysis)
    db.commit()
    assert item.status == "needs_confirmation"
    assert item.history[-1]["previous_deadline"]
    assert item.history[-1]["source"] == "new-source"


def test_delete_workspace(client, db):
    user_id = client.get("/api/me").json()["id"]
    assert client.request("DELETE", "/api/account", json={"approved": True}).status_code == 200
    assert db.get(User, user_id) is None
    assert not db.scalar(select(Email).where(Email.user_id == user_id))
    assert client.get("/api/dashboard").status_code == 401
