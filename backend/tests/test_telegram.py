import json
from datetime import timedelta
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select

from app import services, telegram
from app.config import settings
from app.db import Notification, TelegramConnection, User, now
from app.security import digest

BOT_ID = "123456789"
BOT_TOKEN = BOT_ID + ":" + "x" * 40
CHAT_ID = "987654321"
NUMBER = "+919876543210"


def live_telegram(monkeypatch, *, dispatch_live=False):
    cfg = settings().model_copy(update={"demo_mode": False, "telegram_bot_token": BOT_TOKEN})
    monkeypatch.setattr(telegram, "settings", lambda: cfg)
    if dispatch_live:
        monkeypatch.setattr(services, "settings", lambda: cfg)
    return cfg


def preferences(client, **changes):
    payload = client.get("/api/me").json()["preferences"] | changes
    return client.put("/api/preferences", json=payload)


def link_demo(client):
    res = client.post("/api/telegram/link/start")
    assert res.json() == {"linked": True, "url": None}
    assert client.get("/api/me").json()["telegram_setup"]["linked"]


def update(code, *, chat_id=987654321, kind="private", sender_id=None, update_id=1):
    return {
        "update_id": update_id,
        "message": {
            "text": "/start " + code,
            "chat": {"id": chat_id, "type": kind},
            "from": {"id": chat_id if sender_id is None else sender_id, "is_bot": False},
        },
    }


@pytest.mark.parametrize(
    "telegram_enabled,whatsapp_enabled,channels",
    [
        (True, False, {"telegram"}),
        (False, True, {"whatsapp"}),
        (True, True, {"telegram", "whatsapp"}),
        (False, False, set()),
    ],
)
def test_schedule_routes_each_opted_in_channel_once(client, db, telegram_enabled, whatsapp_enabled, channels):
    if telegram_enabled:
        link_demo(client)
    assert (
        preferences(
            client,
            telegram_enabled=telegram_enabled,
            whatsapp_enabled=whatsapp_enabled,
            whatsapp_number=NUMBER,
            daily_hour=0,
        ).status_code
        == 200
    )
    assert client.post("/api/notifications/preview").status_code == 200
    notices = client.get("/api/dashboard").json()["notifications"]
    assert {n["channel"] for n in notices} == channels
    assert {n["status"] for n in notices} <= {"simulated"}
    daily = [n for n in notices if n["kind"] == "daily"]
    assert {n["channel"] for n in daily} == channels
    assert len(daily) == len(channels)
    assert client.post("/api/notifications/preview").status_code == 200
    assert len(client.get("/api/dashboard").json()["notifications"]) == len(notices)


def test_telegram_consent_test_and_independent_cooldown(client, db, monkeypatch):
    send = Mock(side_effect=AssertionError("demo must not send"))
    monkeypatch.setattr(telegram, "send_message", send)
    assert preferences(client, telegram_enabled=True).status_code == 422
    assert (
        client.post("/api/telegram/link/start", headers={"origin": "https://evil.example"}).status_code == 403
    )
    link_demo(client)
    assert client.post("/api/notifications/test?channel=telegram").status_code == 422
    assert (
        preferences(client, telegram_enabled=True, whatsapp_enabled=True, whatsapp_number=NUMBER).status_code
        == 200
    )
    assert client.post("/api/notifications/test?channel=telegram").json()["status"] == "simulated"
    assert client.post("/api/notifications/test").json()["status"] == "simulated"
    assert client.post("/api/notifications/test?channel=telegram").status_code == 429
    assert client.post("/api/notifications/test?channel=other").status_code == 422
    assert not send.called


def test_telegram_link_is_hashed_expires_and_private(client, db, monkeypatch):
    live_telegram(monkeypatch)
    api = Mock(return_value={"id": int(BOT_ID), "username": "lifeguard_test_bot", "is_bot": True})
    monkeypatch.setattr(telegram, "api", api)
    user_id = client.get("/api/me").json()["id"]
    res = client.post("/api/telegram/link/start").json()
    code = parse_qs(urlsplit(res["url"]).query)["start"][0]
    row = db.get(TelegramConnection, user_id)
    assert row.link_hash == digest(code) and code not in row.link_hash
    assert not row.chat_id and row.expires_at
    assert BOT_TOKEN not in json.dumps(client.get("/api/me").json())
    assert code not in json.dumps(client.get("/api/me").json())
    # Group messages and sender/chat mismatches cannot claim a connection.
    telegram.consume_updates(db, [update(code, kind="group"), update(code, sender_id=123)])
    assert not row.chat_id
    row.expires_at = now() - timedelta(seconds=1)
    db.commit()
    telegram.consume_updates(db, [update(code)])
    assert not row.chat_id
    second = client.post("/api/telegram/link/start").json()
    new_code = parse_qs(urlsplit(second["url"]).query)["start"][0]
    assert new_code != code
    telegram.consume_updates(db, [update(code)])
    assert not row.chat_id
    api.side_effect = [[update(new_code, update_id=15)], []]
    assert client.post("/api/telegram/link/check").json()["linked"]
    assert row.chat_id == CHAT_ID and row.link_hash is None and row.expires_at is None
    assert api.call_args.args == (
        "getUpdates",
        {"timeout": 0, "limit": 100, "offset": 16, "allowed_updates": ["message"]},
    )
    assert not client.get("/api/me").json()["preferences"]["telegram_enabled"]
    assert preferences(client, telegram_enabled=True).status_code == 200


def test_chat_cannot_be_bound_to_second_user_or_replayed(client, db, monkeypatch):
    live_telegram(monkeypatch)
    monkeypatch.setattr(
        telegram,
        "api",
        Mock(return_value={"id": int(BOT_ID), "username": "lifeguard_test_bot", "is_bot": True}),
    )
    first = client.get("/api/me").json()["id"]
    code = parse_qs(urlsplit(client.post("/api/telegram/link/start").json()["url"]).query)["start"][0]
    telegram.consume_updates(db, [update(code)])
    client.post("/api/auth/demo")
    second = client.get("/api/me").json()["id"]
    assert first != second
    second_code = parse_qs(urlsplit(client.post("/api/telegram/link/start").json()["url"]).query)["start"][0]
    telegram.consume_updates(db, [update(code, chat_id=123), update(second_code)])
    assert db.get(TelegramConnection, first).chat_id == CHAT_ID
    assert db.get(TelegramConnection, second).chat_id is None
    assert not client.get("/api/me").json()["telegram_setup"]["linked"]


def test_one_failure_does_not_affect_other_provider_and_no_private_telegram_body(client, db, monkeypatch):
    live_telegram(monkeypatch, dispatch_live=True)
    user_id = client.get("/api/me").json()["id"]
    user = db.get(User, user_id)
    db.add(TelegramConnection(user_id=user_id, bot_id=BOT_ID, chat_id=CHAT_ID))
    db.commit()
    assert (
        preferences(client, telegram_enabled=True, whatsapp_enabled=True, whatsapp_number=NUMBER).status_code
        == 200
    )
    tg = services.enqueue(db, user, "same", "critical", "Private email subject and details", "telegram")
    wa = services.enqueue(db, user, "same", "critical", "Private email subject and details", "whatsapp")
    db.commit()
    sender = Mock(side_effect=telegram.TelegramError(403))
    monkeypatch.setattr(telegram, "send_message", sender)
    wa_sender = Mock(return_value="SM" + "a" * 32)
    monkeypatch.setattr(services, "whatsapp", wa_sender)
    services.dispatch(db)
    assert tg.status == "failed" and tg.error_code == "403" and wa.status == "accepted"
    assert "Private email" not in tg.body
    sender.assert_called_once_with(CHAT_ID, "critical")
    wa_sender.assert_called_once_with(NUMBER, wa.body, "critical")
    assert (
        "unblock"
        in next(
            n for n in client.get("/api/dashboard").json()["notifications"] if n["channel"] == "telegram"
        )["error_hint"]
    )


def test_opt_out_and_disconnect_only_cancel_selected_channel(client, db):
    link_demo(client)
    assert (
        preferences(client, telegram_enabled=True, whatsapp_enabled=True, whatsapp_number=NUMBER).status_code
        == 200
    )
    user_id = client.get("/api/me").json()["id"]
    user = db.get(User, user_id)
    wa = services.enqueue(db, user, "key", "daily", "Private plan")
    tg = services.enqueue(db, user, "key", "daily", "Private plan", "telegram")
    db.commit()
    assert client.post("/api/telegram/unlink").status_code == 200
    assert tg.status == "canceled" and wa.status == "pending"
    assert not db.get(TelegramConnection, user_id)
    assert client.get("/api/me").json()["preferences"]["whatsapp_enabled"]
    assert preferences(client, whatsapp_enabled=False).status_code == 200
    assert wa.status == "canceled"


def test_telegram_transport_uses_only_generic_text_and_validates_response(monkeypatch):
    live_telegram(monkeypatch)
    client = httpx.Client

    def handler(request):
        assert request.url.path.endswith("/sendMessage")
        payload = json.loads(request.content)
        assert payload["chat_id"] == int(CHAT_ID) and payload["protect_content"]
        assert "critical email" in payload["text"] and "localhost" not in payload["text"]
        return httpx.Response(
            200,
            json={"ok": True, "result": {"message_id": 10, "chat": {"id": int(CHAT_ID), "type": "private"}}},
        )

    monkeypatch.setattr(
        telegram.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handler), **kw)
    )
    assert telegram.send_message(CHAT_ID, "critical") == "tg:10"


@pytest.mark.parametrize(
    "error,status",
    [
        (telegram.TelegramError(429, 10), "pending"),
        (telegram.TelegramError(429, 120), "failed"),
        (telegram.TelegramError(500), "delivery_unknown"),
        (telegram.TelegramError(), "delivery_unknown"),
    ],
)
def test_telegram_failure_semantics(client, db, monkeypatch, error, status):
    live_telegram(monkeypatch, dispatch_live=True)
    user_id = client.get("/api/me").json()["id"]
    db.add(TelegramConnection(user_id=user_id, bot_id=BOT_ID, chat_id=CHAT_ID))
    db.commit()
    preferences(client, telegram_enabled=True)
    monkeypatch.setattr(telegram, "send_message", Mock(side_effect=error))
    res = client.post("/api/notifications/test?channel=telegram")
    assert res.json()["status"] == status
    assert BOT_TOKEN not in res.text
    notice = db.scalar(select(Notification))
    assert notice.channel == "telegram"
    if status != "pending":
        services.dispatch(db)
        assert notice.attempts == 1


def test_telegram_accepted_is_not_polled_as_twilio(client, db, monkeypatch):
    live_telegram(monkeypatch, dispatch_live=True)
    user = db.get(User, client.get("/api/me").json()["id"])
    row = services.enqueue(db, user, "daily", "daily", "private", "telegram")
    row.status, row.provider_id = "accepted", "tg:123"
    db.commit()
    monkeypatch.setattr(services, "setup_status", lambda: {"configured": True})
    poll = Mock()
    monkeypatch.setattr(services, "message_status", poll)
    assert services.reconcile_delivery(db) == 0
    assert row.status == "accepted" and not poll.called


def test_critical_email_routes_both_without_leaking_telegram_details(client, db, monkeypatch):
    from app.schemas import Analysis

    link_demo(client)
    preferences(client, telegram_enabled=True, whatsapp_enabled=True, whatsapp_number=NUMBER)
    user = db.get(User, client.get("/api/me").json()["id"])
    monkeypatch.setattr(
        services, "analyze", Mock(return_value=Analysis(score=95, summary="Private summary", reason="Urgent"))
    )
    assert services.ingest(
        db,
        user,
        {
            "provider_id": "new-critical",
            "subject": "Private subject",
            "body": "Private body",
            "thread_id": "new-thread",
            "sender": "sender@example.com",
            "direction": "received",
            "received_at": now(),
        },
    )
    rows = list(db.scalars(select(Notification).where(Notification.kind == "critical")))
    assert len(rows) == 2 and {row.channel for row in rows} == {"telegram", "whatsapp"}
    assert "Private subject" in next(row.body for row in rows if row.channel == "whatsapp")
    assert "Private" not in next(row.body for row in rows if row.channel == "telegram")


def test_delete_account_removes_link(client, db):
    link_demo(client)
    user_id = client.get("/api/me").json()["id"]
    assert db.get(TelegramConnection, user_id)
    assert client.request("DELETE", "/api/account", json={"approved": True}).status_code == 200
    assert db.get(TelegramConnection, user_id) is None
