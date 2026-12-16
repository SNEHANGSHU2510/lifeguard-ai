import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import select

from .config import settings
from .db import OAuthState, Session, User, get_db, now
from .providers import request as provider_request
from .schemas import Preferences
from .security import current_user, digest, encrypt, utc
from .services import seed_demo

router = APIRouter(prefix="/api/auth")


def set_session(db, user, response):
    token = secrets.token_urlsafe(32)
    db.add(Session(id=digest(token), user_id=user.id, expires_at=now() + timedelta(days=7)))
    db.commit()
    response.set_cookie(
        "lg_session",
        token,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="lax",
        max_age=604800,
        path="/",
    )
    return response


@router.post("/demo")
def demo(request: Request, db=Depends(get_db)):
    if not settings().demo_mode:
        raise HTTPException(404)
    if request.headers.get("origin") != settings().frontend_url:
        raise HTTPException(403, "Untrusted origin")
    # Each demo session gets its own data, preventing cross-browser leakage.
    user = User(
        google_sub="demo:" + secrets.token_hex(16),
        email="you@example.com",
        name="Alex Morgan",
        preferences=Preferences().model_dump(),
    )
    db.add(user)
    db.commit()
    seed_demo(db, user)
    return set_session(db, user, JSONResponse({"ok": True}))


@router.get("/google")
def google_start(db=Depends(get_db)):
    if settings().demo_mode:
        raise HTTPException(400, "Switch to live mode and configure Google credentials first")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    db.add(OAuthState(id=digest(state), verifier=verifier, expires_at=now() + timedelta(minutes=10)))
    db.commit()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {
        "client_id": settings().google_client_id,
        "redirect_uri": settings().public_api_url + "/api/auth/callback",
        "response_type": "code",
        "scope": "openid email profile https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/calendar.events",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))
    response.set_cookie(
        "lg_oauth", state, httponly=True, secure=settings().cookie_secure, samesite="lax", max_age=600
    )
    return response


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", db=Depends(get_db)):
    stored = db.get(OAuthState, digest(state))
    if (
        not stored
        or not secrets.compare_digest(request.cookies.get("lg_oauth", ""), state)
        or utc(stored.expires_at) < now()
    ):
        raise HTTPException(400, "Invalid or expired OAuth state")
    verifier = stored.verifier
    db.delete(stored)
    db.commit()
    if not code:
        raise HTTPException(400, "Google sign-in was not completed")
    tokens = provider_request(
        "POST",
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": settings().google_client_id,
            "client_secret": settings().google_client_secret,
            "redirect_uri": settings().public_api_url + "/api/auth/callback",
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    try:
        info = id_token.verify_oauth2_token(
            tokens["id_token"],
            GoogleRequest(),
            settings().google_client_id,
            clock_skew_in_seconds=30,
        )
    except (ValueError, GoogleAuthError):
        raise HTTPException(
            400,
            "Google identity could not be verified. Check that your computer's date and time are set automatically, then start sign-in again from LifeGuard.",
        ) from None
    if not info.get("email_verified"):
        raise HTTPException(403, "Google email must be verified")
    required = {
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/calendar.events",
    }
    if not required.issubset(set(tokens.get("scope", "").split())):
        raise HTTPException(400, "Gmail and Calendar permissions are required")
    user = db.scalar(select(User).where(User.google_sub == info["sub"]))
    if not user:
        user = User(
            google_sub=info["sub"],
            email=info["email"],
            name=info.get("name", info["email"]),
            preferences=Preferences().model_dump(),
        )
        db.add(user)
        db.flush()
    if not tokens.get("refresh_token"):
        from .security import decrypt

        previous = decrypt(user.tokens) if user.tokens else {}
        if not previous.get("refresh_token"):
            raise HTTPException(400, "Offline access missing; revoke app access and reconnect")
        tokens["refresh_token"] = previous["refresh_token"]
    tokens.pop("id_token", None)
    tokens["expires"] = now().timestamp() + tokens.get("expires_in", 3600)
    user.tokens = encrypt(tokens)
    response = RedirectResponse(settings().frontend_url.rstrip("/") + "/#signed-in")
    response.delete_cookie("lg_oauth")
    return set_session(db, user, response)


@router.post("/logout")
def logout(request: Request, user=Depends(current_user), db=Depends(get_db)):
    session = db.get(Session, digest(request.cookies["lg_session"]))
    db.delete(session)
    db.commit()
    response = JSONResponse({"ok": True})
    response.delete_cookie("lg_session")
    return response
