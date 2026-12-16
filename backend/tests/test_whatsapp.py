import json
from unittest.mock import Mock
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import select

from app import services, whatsapp
from app.config import Settings, settings
from app.db import Notification, User

ACCOUNT = "AC" + "a" * 32
MESSAGE = "SM" + "b" * 32
DAILY = "HX" + "c" * 32
ALERT = "HX" + "d" * 32
NUMBER = "+919876543210"


def configure(monkeypatch, **updates):
    cfg = settings().model_copy(
        update={
            "demo_mode": False,
            "twilio_account_sid": ACCOUNT,
            "twilio_auth_token": "test-token",
            "twilio_whatsapp_from": "whatsapp:+14155238886",
            "twilio_sandbox_mode": True,
            "twilio_trial_mode": False,
            **updates,
        }
    )
    monkeypatch.setattr(whatsapp, "settings", lambda: cfg)
    monkeypatch.setattr(services, "settings", lambda: cfg)
    return cfg


def mock_http(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr(
        whatsapp.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handler), **kw)
    )


def opt_in(client):
    prefs = client.get("/api/me").json()["preferences"]
    assert (
        client.put(
            "/api/preferences", json=prefs | {"whatsapp_enabled": True, "whatsapp_number": NUMBER}
        ).status_code
        == 200
    )
    return client.get("/api/me").json()["id"]


def test_setup_modes_and_no_secrets(client, monkeypatch):
    assert client.get("/api/me").json()["whatsapp_setup"]["mode"] == "demo"
    configure(monkeypatch, twilio_auth_token="")
    data = client.get("/api/me").json()
    assert data["whatsapp_setup"]["missing"] == ["TWILIO_AUTH_TOKEN"]
    configure(monkeypatch)
    data = client.get("/api/me").json()
    assert data["whatsapp_setup"]["configured"]
    assert data["whatsapp_setup"]["mode"] == "sandbox"
    assert "test-token" not in json.dumps(data) and ACCOUNT not in json.dumps(data)
    configure(monkeypatch, twilio_sandbox_mode=False)
    assert set(whatsapp.setup_status()["missing"]) == {
        "TWILIO_DAILY_TEMPLATE_SID",
        "TWILIO_ALERT_TEMPLATE_SID",
    }


@pytest.mark.parametrize(
    "sandbox,kind,template", [(True, "daily", None), (False, "daily", DAILY), (False, "test", ALERT)]
)
def test_transport_payload(monkeypatch, sandbox, kind, template):
    configure(
        monkeypatch,
        twilio_sandbox_mode=sandbox,
        twilio_daily_template_sid=DAILY,
        twilio_alert_template_sid=ALERT,
    )

    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == f"https://api.twilio.com/2010-04-01/Accounts/{ACCOUNT}/Messages.json"
        assert request.headers["authorization"].startswith("Basic ")
        form = parse_qs(request.content.decode())
        assert form["From"] == ["whatsapp:+14155238886"] and form["To"] == ["whatsapp:" + NUMBER]
        if sandbox:
            assert form["Body"] == ["Hello\nworld"] and "ContentSid" not in form
        else:
            assert form["ContentSid"] == [template] and "Body" not in form
            assert json.loads(form["ContentVariables"][0]) == {"1": "Hello world"}
        return httpx.Response(201, json={"sid": MESSAGE})

    mock_http(monkeypatch, handler)
    assert whatsapp.send_message(NUMBER, "Hello\nworld", kind) == MESSAGE


def test_demo_test_requires_consent_and_is_rate_limited(client, db, monkeypatch):
    sender = Mock(side_effect=AssertionError("demo must never send"))
    monkeypatch.setattr(services, "whatsapp", sender)
    assert client.post("/api/notifications/test").status_code == 422
    opt_in(client)
    assert (
        client.post("/api/notifications/test", headers={"origin": "https://evil.example"}).status_code == 403
    )
    response = client.post("/api/notifications/test")
    assert response.json()["status"] == "simulated"
    assert client.post("/api/notifications/test").status_code == 429
    assert not sender.called
    assert client.get("/api/dashboard").json()["notifications"][0]["kind"] == "test"


def test_live_test_only_dispatches_its_own_message(client, db, monkeypatch):
    user_id = opt_in(client)
    user = db.get(User, user_id)
    old = services.enqueue(db, user, "old", "daily", "Private inbox content")
    db.commit()
    configure(monkeypatch)
    send = Mock(return_value=MESSAGE)
    monkeypatch.setattr(services, "whatsapp", send)
    result = client.post("/api/notifications/test")
    assert result.status_code == 200 and result.json()["status"] == "accepted"
    send.assert_called_once()
    assert send.call_args.args[0] == NUMBER and send.call_args.args[2] == "test"
    assert "Private" not in send.call_args.args[1]
    assert old.status == "pending"


def test_status_lookup_is_scoped_and_does_not_send(client, db, monkeypatch):
    first = opt_in(client)
    one = services.enqueue(db, db.get(User, first), "daily-first", "daily", "First")
    one.status, one.provider_id = "accepted", MESSAGE
    db.commit()
    client.post("/api/auth/demo")
    second = opt_in(client)
    two = services.enqueue(db, db.get(User, second), "daily-second", "daily", "Second")
    two.status, two.provider_id = "accepted", "SM" + "e" * 32
    db.commit()
    configure(monkeypatch)
    lookup = Mock(return_value=("undelivered", "63015"))
    monkeypatch.setattr(services, "message_status", lookup)
    sender = Mock()
    monkeypatch.setattr(services, "whatsapp", sender)
    assert client.post("/api/notifications/reconcile").json()["checked"] == 1
    lookup.assert_called_once_with(two.provider_id)
    assert one.status == "accepted" and two.status == "undelivered"
    assert not sender.called
    data = client.get("/api/dashboard").json()["notifications"]
    assert len(data) == 1 and data[0]["error_code"] == "63015" and "Sandbox" in data[0]["error_hint"]
    assert client.post("/api/notifications/reconcile").json()["checked"] == 0


@pytest.mark.parametrize(
    "status,expected",
    [
        (400, "failed"),
        (401, "configuration_required"),
        (429, "pending"),
        (500, "delivery_unknown"),
        (408, "delivery_unknown"),
    ],
)
def test_safe_twilio_errors(client, db, monkeypatch, status, expected):
    opt_in(client)
    configure(monkeypatch)

    def handler(request):
        return httpx.Response(status, json={"code": 63015, "message": "private provider response"})

    mock_http(monkeypatch, handler)
    response = client.post("/api/notifications/test")
    assert response.json()["status"] == expected
    data = client.get("/api/dashboard").json()["notifications"][0]
    assert data["error_code"] == "63015" and "private provider response" not in json.dumps(data)


def test_malformed_success_not_retried(client, db, monkeypatch):
    opt_in(client)
    configure(monkeypatch)
    mock_http(monkeypatch, lambda request: httpx.Response(201, text="not JSON"))
    assert client.post("/api/notifications/test").json()["status"] == "delivery_unknown"
    notice = db.scalar(select(Notification))
    services.dispatch(db)
    assert notice.attempts == 1


def test_number_change_cancels_old_outbox(client, db):
    user_id = opt_in(client)
    user = db.get(User, user_id)
    old = services.enqueue(db, user, "old", "critical", "Private content")
    db.commit()
    prefs = client.get("/api/me").json()["preferences"]
    assert (
        client.put("/api/preferences", json=prefs | {"whatsapp_number": "+919876543211"}).status_code == 200
    )
    assert old.status == "canceled"


def test_lookup_validates_account_and_message(monkeypatch):
    configure(monkeypatch)

    def handler(request):
        assert request.method == "GET" and request.url.path.endswith(f"/Messages/{MESSAGE}.json")
        return httpx.Response(
            200, json={"account_sid": ACCOUNT, "sid": MESSAGE, "status": "delivered", "error_code": None}
        )

    mock_http(monkeypatch, handler)
    assert whatsapp.message_status(MESSAGE) == ("delivered", None)


def test_trial_setup_validation(client, monkeypatch):
    configure(monkeypatch, twilio_trial_mode=True, twilio_sandbox_mode=False)
    assert whatsapp.setup_status()["mode"] == "trial"
    assert whatsapp.setup_status()["missing"] == ["TWILIO_TRIAL_TEMPLATE_SID"]
    configure(
        monkeypatch,
        twilio_trial_mode=True,
        twilio_sandbox_mode=False,
        twilio_trial_template_sid=ALERT,
    )
    data = client.get("/api/me").json()
    assert data["whatsapp_setup"]["configured"]
    assert ALERT not in json.dumps(data)
    with pytest.raises(ValueError, match="Choose either"):
        Settings(twilio_trial_mode=True, twilio_sandbox_mode=True)


def test_trial_payload_and_manual_test(client, db, monkeypatch):
    opt_in(client)
    configure(
        monkeypatch,
        twilio_trial_mode=True,
        twilio_sandbox_mode=False,
        twilio_trial_template_sid=ALERT,
        twilio_whatsapp_from="whatsapp:+12345678901",
    )

    def handler(request):
        assert parse_qs(request.content.decode()) == {
            "To": ["whatsapp:" + NUMBER],
            "From": ["whatsapp:+12345678901"],
            "ContentSid": [ALERT],
        }
        return httpx.Response(201, json={"sid": MESSAGE})

    mock_http(monkeypatch, handler)
    result = client.post("/api/notifications/test")
    assert result.status_code == 200
    assert result.json()["status"] == "accepted"
    row = db.scalar(select(Notification))
    assert row.provider_id == MESSAGE
    assert "preset template" in row.body
    assert client.post("/api/notifications/test").status_code == 429
    with pytest.raises(ValueError, match="manual template tests"):
        whatsapp.send_message(NUMBER, "Private alert", "critical")


def test_trial_scheduled_whatsapp_suppressed_telegram_unaffected(client, db, monkeypatch):
    user_id = opt_in(client)
    user = db.get(User, user_id)
    user.preferences = user.preferences | {"telegram_enabled": True, "daily_hour": 0}
    db.commit()
    old = services.enqueue(db, user, "old", "daily", "Private inbox data")
    db.commit()
    configure(
        monkeypatch,
        twilio_trial_mode=True,
        twilio_sandbox_mode=False,
        twilio_trial_template_sid=ALERT,
    )
    monkeypatch.setattr(services.telegram, "linked_chat", lambda db, uid: 12345)
    telegram_send = Mock(return_value="42")
    monkeypatch.setattr(services.telegram, "send_message", telegram_send)
    whatsapp_send = Mock(side_effect=AssertionError("trial must never send scheduled alerts"))
    monkeypatch.setattr(services, "whatsapp", whatsapp_send)
    services.schedule_notifications(db, user)
    services.dispatch(db)
    assert old.status == "canceled"
    assert not whatsapp_send.called
    assert telegram_send.called
    assert all(
        row.channel == "telegram" for row in db.scalars(select(Notification).where(Notification.id != old.id))
    )


def configure_trial(monkeypatch):
    return configure(
        monkeypatch, twilio_trial_mode=True, twilio_sandbox_mode=False, twilio_trial_template_sid=ALERT
    )


def enable_trial_checkins(client):
    prefs = client.get("/api/me").json()["preferences"]
    result = client.put("/api/preferences", json=prefs | {"whatsapp_trial_reminders_enabled": True})
    assert result.status_code == 200 and result.json()["whatsapp_trial_reminders_enabled"]


def test_trial_reminders_twice_daily_one_attempt_per_12_hours(client, db, monkeypatch):
    from datetime import datetime, timedelta

    user_id = opt_in(client)
    user = db.get(User, user_id)
    configure_trial(monkeypatch)
    enable_trial_checkins(client)
    clock = [datetime.fromisoformat("2026-12-17T08:00:05+05:30")]
    monkeypatch.setattr(services, "now", lambda: clock[0])
    sent = []

    def handler(request):
        form = parse_qs(request.content.decode())
        assert form == {
            "To": ["whatsapp:" + NUMBER],
            "From": ["whatsapp:+14155238886"],
            "ContentSid": [ALERT],
        }
        sent.append(clock[0])
        return httpx.Response(201, json={"sid": MESSAGE})

    mock_http(monkeypatch, handler)
    for offset in (0, 1, 60, 360, 719, 720, 721):
        clock[0] = datetime.fromisoformat("2026-12-17T08:00:05+05:30") + timedelta(minutes=offset)
        services.schedule_notifications(db, user)
        services.dispatch(db)
    assert len(sent) == 2 and sent[1] - sent[0] == timedelta(hours=12)
    rows = db.scalars(select(Notification)).all()
    assert len(rows) == 2
    assert all(
        row.kind == "trial_reminder" and row.status == "accepted" and row.attempts == 1 for row in rows
    )


def test_trial_reminders_do_not_retry_rate_limit_or_catch_up(client, db, monkeypatch):
    from datetime import datetime, timedelta

    user_id = opt_in(client)
    user = db.get(User, user_id)
    configure_trial(monkeypatch)
    enable_trial_checkins(client)
    clock = [datetime.fromisoformat("2026-12-17T08:00:00+05:30")]
    monkeypatch.setattr(services, "now", lambda: clock[0])
    send = Mock(
        side_effect=httpx.HTTPStatusError(
            "rate limit", request=httpx.Request("POST", "https://example.com"), response=httpx.Response(429)
        )
    )
    monkeypatch.setattr(services, "whatsapp", send)
    services.schedule_notifications(db, user)
    services.dispatch(db)
    assert db.scalar(select(Notification)).status == "failed"
    services.schedule_notifications(db, user)
    services.dispatch(db)
    assert send.call_count == 1
    clock[0] += timedelta(hours=12)
    services.schedule_notifications(db, user)
    clock[0] += timedelta(hours=2)
    services.dispatch(db)
    assert send.call_count == 1
    assert db.scalar(select(Notification).where(Notification.dedupe_key.endswith(":20"))).status == "canceled"


def test_trial_reminder_consent_reset_on_recipient_change_and_optout(client, db, monkeypatch):
    from datetime import datetime

    user_id = opt_in(client)
    user = db.get(User, user_id)
    configure_trial(monkeypatch)
    enable_trial_checkins(client)
    monkeypatch.setattr(services, "now", lambda: datetime.fromisoformat("2026-12-17T08:00:00+05:30"))
    services.schedule_notifications(db, user)
    row = db.scalar(select(Notification))
    assert row.status == "pending"
    prefs = client.get("/api/me").json()["preferences"]
    result = client.put("/api/preferences", json=prefs | {"whatsapp_number": "+919876543211"})
    assert result.status_code == 200 and not result.json()["whatsapp_trial_reminders_enabled"]
    assert row.status == "canceled"
    enable_trial_checkins(client)
    prefs = client.get("/api/me").json()["preferences"]
    result = client.put("/api/preferences", json=prefs | {"whatsapp_enabled": False})
    assert result.status_code == 200 and not result.json()["whatsapp_trial_reminders_enabled"]


def test_trial_reminder_cap_is_shared_across_installation_and_schedule_changes(client, db, monkeypatch):
    from datetime import datetime, timedelta

    first = db.get(User, opt_in(client))
    configure_trial(monkeypatch)
    enable_trial_checkins(client)
    client.post("/api/auth/demo")
    second = db.get(User, opt_in(client))
    enable_trial_checkins(client)
    clock = [datetime.fromisoformat("2026-12-17T08:00:00+05:30")]
    monkeypatch.setattr(services, "now", lambda: clock[0])
    sender = Mock(return_value=MESSAGE)
    monkeypatch.setattr(services, "whatsapp", sender)
    services.schedule_notifications(db, first)
    services.schedule_notifications(db, second)
    services.dispatch(db)
    assert sender.call_count == 1
    # Moving the preference hour during the next 12h cannot bypass the cap.
    clock[0] += timedelta(hours=1)
    second.preferences = second.preferences | {"daily_hour": 9}
    db.commit()
    services.schedule_notifications(db, second)
    services.dispatch(db)
    assert sender.call_count == 1


def test_trial_reminders_require_configuration_and_cannot_send_in_production(client, db, monkeypatch):
    opt_in(client)
    configure(monkeypatch, twilio_trial_mode=True, twilio_sandbox_mode=False, twilio_trial_template_sid="")
    prefs = client.get("/api/me").json()["preferences"]
    assert (
        client.put("/api/preferences", json=prefs | {"whatsapp_trial_reminders_enabled": True}).status_code
        == 422
    )
    configure(
        monkeypatch,
        twilio_sandbox_mode=False,
        twilio_daily_template_sid=DAILY,
        twilio_alert_template_sid=ALERT,
    )
    with pytest.raises(ValueError, match="Trial reminders require trial mode"):
        whatsapp.send_message(NUMBER, "sample", "trial_reminder")
