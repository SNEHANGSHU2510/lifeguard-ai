import hashlib
import json
from datetime import timezone

from cryptography.fernet import Fernet
from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession

from .config import settings
from .db import Session, User, get_db, now


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def encrypt(tokens: dict):
    return Fernet(settings().token_encryption_key.encode()).encrypt(json.dumps(tokens).encode()).decode()


def decrypt(value: str):
    return json.loads(Fernet(settings().token_encryption_key.encode()).decrypt(value.encode()))


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def current_user(
    request: Request, lg_session: str | None = Cookie(default=None), db: DBSession = Depends(get_db)
):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if request.headers.get("origin") != settings().frontend_url:
            raise HTTPException(403, "Untrusted request origin")
    session = db.get(Session, digest(lg_session)) if lg_session else None
    if not session or utc(session.expires_at) <= now():
        raise HTTPException(401, "Please sign in")
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(401, "Session expired")
    return user
