"""Telegram Bot API and single-use, user-scoped private-chat pairing.

Only the backend knows the bot token. All Bot API errors are sanitized before
returning to the rest of the application, since the token is in the request URL.
"""

import re
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import select

from .config import settings
from .db import TelegramConnection, now
from .security import digest, utc


class TelegramError(Exception):
    def __init__(self, code=None, retry_after=None):
        super().__init__("Telegram request failed; private details omitted")
        self.code = code
        self.retry_after = retry_after


def bot_id():
    cfg = settings()
    if cfg.demo_mode:
        return "demo"
    token = cfg.telegram_bot_token
    if re.fullmatch(r"[1-9][0-9]{0,19}:[A-Za-z0-9_-]{20,128}", token):
        return token.split(":", 1)[0]
    return None


def linked_chat(db, user_id):
    connection = db.get(TelegramConnection, user_id)
    if connection and connection.bot_id == bot_id() and connection.chat_id:
        return connection.chat_id
    return None


def setup_status(db, user_id):
    connection = db.get(TelegramConnection, user_id)
    configured = bot_id() is not None
    pending = bool(
        connection
        and connection.bot_id == bot_id()
        and connection.link_hash
        and connection.expires_at
        and utc(connection.expires_at) > now()
    )
    return {
        "configured": configured,
        "linked": bool(linked_chat(db, user_id)),
        "pending": pending,
        "missing": [] if configured else ["TELEGRAM_BOT_TOKEN"],
        "mode": "demo" if settings().demo_mode else "live",
    }


def api(method, payload):
    if settings().demo_mode or not bot_id():
        raise ValueError("Configure the Telegram bot on the server before connecting")
    # Do not propagate HTTP exceptions: the URL includes the bot token.
    try:
        with httpx.Client(timeout=10) as client:
            response = client.post(
                f"https://api.telegram.org/bot{settings().telegram_bot_token}/{method}", json=payload
            )
    except httpx.HTTPError:
        raise TelegramError() from None
    try:
        data = response.json()
    except (ValueError, TypeError):
        raise TelegramError(response.status_code if not response.is_success else None) from None
    if not isinstance(data, dict):
        raise TelegramError(response.status_code if not response.is_success else None)
    if not response.is_success or data.get("ok") is not True:
        raw_code = data.get("error_code")
        code = raw_code if type(raw_code) is int and 400 <= raw_code <= 599 else response.status_code
        params = data.get("parameters")
        retry = params.get("retry_after") if isinstance(params, dict) else None
        raise TelegramError(code if 400 <= code <= 599 else None, retry if type(retry) is int else None)
    if "result" not in data:
        raise TelegramError()
    return data["result"]


def create_link(db, user_id):
    identifier = bot_id()
    if not identifier:
        raise ValueError("Set TELEGRAM_BOT_TOKEN in .env and restart")
    current = db.get(TelegramConnection, user_id)
    if current and current.chat_id and current.bot_id == identifier:
        return {"linked": True, "url": None}
    if settings().demo_mode:
        if not current:
            current = TelegramConnection(user_id=user_id, bot_id=identifier)
            db.add(current)
        current.bot_id, current.chat_id = identifier, user_id
        current.link_hash = current.expires_at = current.checked_at = None
        db.commit()
        return {"linked": True, "url": None}
    result = api("getMe", {})
    if (
        not isinstance(result, dict)
        or str(result.get("id")) != identifier
        or result.get("is_bot") is not True
    ):
        raise TelegramError()
    username = result.get("username", "")
    if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
        raise TelegramError()
    token = secrets.token_urlsafe(32)
    if not current:
        current = TelegramConnection(user_id=user_id, bot_id=identifier)
        db.add(current)
    current.bot_id, current.chat_id = identifier, None
    current.link_hash, current.expires_at, current.checked_at = (
        digest(token),
        now() + timedelta(minutes=10),
        None,
    )
    db.commit()
    return {"linked": False, "url": f"https://t.me/{username}?start={token}"}


def consume_updates(db, updates):
    """Accept only exact /start codes in a private chat owned by the sender."""
    if not isinstance(updates, list):
        raise TelegramError()
    ids = []
    for update in updates:
        if not isinstance(update, dict) or type(update.get("update_id")) is not int:
            raise TelegramError()
        ids.append(update["update_id"])
        message = update.get("message")
        if not isinstance(message, dict):
            continue
        chat, sender = message.get("chat"), message.get("from")
        if not isinstance(chat, dict) or not isinstance(sender, dict):
            continue
        if chat.get("type") != "private" or type(chat.get("id")) is not int or chat["id"] <= 0:
            continue
        if sender.get("id") != chat["id"] or sender.get("is_bot") is not False:
            continue
        text = message.get("text")
        match = re.fullmatch(r"/start ([A-Za-z0-9_-]{43})", text) if isinstance(text, str) else None
        if not match:
            continue
        connection = db.scalar(
            select(TelegramConnection).where(
                TelegramConnection.link_hash == digest(match[1]),
                TelegramConnection.bot_id == bot_id(),
                TelegramConnection.expires_at > now(),
                TelegramConnection.chat_id.is_(None),
            )
        )
        if not connection:
            continue
        chat_id = str(chat["id"])
        existing = db.scalar(
            select(TelegramConnection).where(
                TelegramConnection.bot_id == bot_id(),
                TelegramConnection.chat_id == chat_id,
            )
        )
        if existing and existing.user_id != connection.user_id:
            # A chat cannot receive notifications from a second LifeGuard account.
            continue
        connection.chat_id = chat_id
        connection.link_hash = connection.expires_at = None
        db.flush()
    db.commit()
    return max(ids) + 1 if ids else None


def check_link(db, user_id):
    if linked_chat(db, user_id):
        return True
    if not setup_status(db, user_id)["pending"]:
        return False
    current = db.get(TelegramConnection, user_id)
    if current.checked_at and utc(current.checked_at) > now() - timedelta(seconds=3):
        return False
    current.checked_at = now()
    db.commit()
    # Poll only on explicit check. Acknowledge a batch *after* committing it.
    # The final response remains unacknowledged for a later request. No durable
    # offset can become stale if Telegram chooses a new ID after a long idle period.
    updates = api("getUpdates", {"timeout": 0, "limit": 100, "allowed_updates": ["message"]})
    for _ in range(3):
        offset = consume_updates(db, updates)
        if offset is None:
            break
        updates = api(
            "getUpdates", {"timeout": 0, "limit": 100, "offset": offset, "allowed_updates": ["message"]}
        )
        if linked_chat(db, user_id):
            break
    return bool(linked_chat(db, user_id))


def notification_text(kind):
    # The Telegram payload intentionally contains no Gmail subjects, task titles,
    # personal data, or AI-generated private summaries.
    text = {
        "daily": "Your daily action plan is ready.",
        "critical": "A critical email needs your attention.",
        "deadline": "A responsibility is due within 24 hours.",
        "overdue": "A responsibility is overdue.",
        "test": "Your Telegram notification connection is being checked.",
    }.get(kind, "A new notification is ready.")
    return "LifeGuard AI — " + text + " Open your LifeGuard dashboard for details."


def send_message(chat_id, kind):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", chat_id):
        raise ValueError("Connect a private Telegram chat first")
    text = notification_text(kind)
    url = settings().frontend_url
    if url.startswith("https://"):
        text += "\n" + url
    result = api(
        "sendMessage",
        {
            "chat_id": int(chat_id),
            "text": text,
            "protect_content": True,
            "link_preview_options": {"is_disabled": True},
        },
    )
    if not isinstance(result, dict) or type(result.get("message_id")) is not int or result["message_id"] <= 0:
        raise TelegramError()
    chat = result.get("chat")
    if not isinstance(chat, dict) or str(chat.get("id")) != chat_id or chat.get("type") != "private":
        raise TelegramError()
    return f"tg:{result['message_id']}"


def error_hint(code):
    return {
        "400": "Telegram rejected the message. Reconnect your private bot chat.",
        "401": "Check TELEGRAM_BOT_TOKEN in the backend environment.",
        "403": "Open the private bot chat and unblock the bot, then reconnect if needed.",
        "429": "Telegram rate-limited this request. Retry later.",
        "409": "Use a dedicated bot with no webhook or other getUpdates consumer.",
    }.get(code)
