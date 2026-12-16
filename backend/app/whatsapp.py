"""Twilio WhatsApp configuration and read-only delivery reconciliation."""

import json
import re

import httpx

from .config import settings


def setup_status():
    cfg = settings()
    missing = []
    for key, pattern in (
        ("twilio_account_sid", r"AC[0-9a-fA-F]{32}"),
        ("twilio_auth_token", r"\S+"),
        ("twilio_whatsapp_from", r"whatsapp:\+[1-9]\d{7,14}"),
    ):
        if not re.fullmatch(pattern, getattr(cfg, key)):
            missing.append(key.upper())
    if cfg.twilio_trial_mode:
        if not re.fullmatch(r"HX[0-9a-fA-F]{32}", cfg.twilio_trial_template_sid):
            missing.append("TWILIO_TRIAL_TEMPLATE_SID")
    elif not cfg.twilio_sandbox_mode:
        for key in ("twilio_daily_template_sid", "twilio_alert_template_sid"):
            if not re.fullmatch(r"HX[0-9a-fA-F]{32}", getattr(cfg, key)):
                missing.append(key.upper())
    mode = (
        "demo"
        if cfg.demo_mode
        else "trial"
        if cfg.twilio_trial_mode
        else "sandbox"
        if cfg.twilio_sandbox_mode
        else "production"
    )
    return {
        "mode": mode,
        "configured": cfg.demo_mode or not missing,
        "missing": [] if cfg.demo_mode else missing,
        "sender": cfg.twilio_whatsapp_from
        if re.fullmatch(r"whatsapp:\+[1-9]\d{7,14}", cfg.twilio_whatsapp_from)
        else None,
    }


def send_message(number, body, kind):
    cfg = settings()
    if not setup_status()["configured"] or cfg.demo_mode:
        raise ValueError("Configure Twilio WhatsApp before sending")
    if not re.fullmatch(r"\+[1-9]\d{7,14}", number):
        raise ValueError("A valid international phone number is required")
    data = {"From": cfg.twilio_whatsapp_from, "To": "whatsapp:" + number}
    if kind == "trial_reminder" and not cfg.twilio_trial_mode:
        raise ValueError("Trial reminders require trial mode")
    if cfg.twilio_trial_mode:
        if kind not in {"test", "trial_reminder"}:
            raise ValueError("Twilio trial supports manual template tests and opted-in preset reminders only")
        # The new Try out WhatsApp API rejects Body and ContentVariables.
        data["ContentSid"] = cfg.twilio_trial_template_sid
    elif cfg.twilio_sandbox_mode:
        # Requires a joined recipient and a user-opened 24-hour service window.
        # Twilio enforces the window; failed submissions are never silently changed to templates.
        data["Body"] = body[:1500]
    else:
        data["ContentSid"] = (
            cfg.twilio_daily_template_sid if kind == "daily" else cfg.twilio_alert_template_sid
        )
        # Leave room for static text in the approved WhatsApp template.
        text = " ".join(body.split())
        if len(text) > 900:
            text = text[:897] + "..."
        data["ContentVariables"] = json.dumps({"1": text})
    with httpx.Client(timeout=15) as client:
        response = client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Messages.json",
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
            data=data,
        )
        response.raise_for_status()
        try:
            sid = response.json().get("sid", "")
        except (ValueError, AttributeError) as exc:
            raise RuntimeError("Provider returned an invalid message reference") from exc
        if not isinstance(sid, str) or not re.fullmatch(r"(?:SM|MM)[0-9a-fA-F]{32}", sid):
            # An ambiguous success must not be automatically submitted again.
            raise RuntimeError("Provider returned no valid message reference")
        return sid


def message_status(sid):
    cfg = settings()
    if not re.fullmatch(r"(?:SM|MM)[0-9a-fA-F]{32}", sid):
        raise ValueError("Invalid stored message reference")
    with httpx.Client(timeout=10) as client:
        response = client.get(
            f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Messages/{sid}.json",
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
        )
        response.raise_for_status()
        data = response.json()
        if data.get("sid") != sid or data.get("account_sid") != cfg.twilio_account_sid:
            raise ValueError("Unexpected provider message reference")
        status = data.get("status")
        if status not in {
            "accepted",
            "queued",
            "sending",
            "sent",
            "delivered",
            "read",
            "failed",
            "undelivered",
            "canceled",
        }:
            raise ValueError("Unexpected delivery status")
        return status, safe_error_code(data.get("error_code"))


def safe_error_code(value):
    value = str(value) if value is not None else ""
    return value if re.fullmatch(r"\d{3,6}", value) else None


def response_error_code(response):
    try:
        return safe_error_code(response.json().get("code"))
    except (ValueError, AttributeError):
        return None


def error_hint(code):
    return {
        "20003": "Twilio authentication failed. Check the account SID and auth token.",
        "63015": "Join this account's WhatsApp Sandbox from your recipient phone, then retry.",
        "63016": "Send a WhatsApp message to the Sandbox to open its 24-hour window, or use an approved production template.",
        "63007": "Check that the configured From number is a WhatsApp-enabled sender.",
        "21608": "Verify the recipient in Twilio or upgrade the trial account.",
        "21658": "The message is too long for the configured template. Check the template's character limit.",
        "21610": "This recipient has opted out. Re-enable messaging with the provider before retrying.",
        "20429": "Twilio rate-limited the request. A bounded retry may follow.",
    }.get(code, "Check this message in Twilio Messaging Logs for details." if code else None)
