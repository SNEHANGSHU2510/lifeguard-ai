import hashlib
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select

from . import telegram
from .auth import router as auth_router
from .config import settings
from .db import Base, Email, Item, Notification, Session, TelegramConnection, engine, get_db, now
from .intelligence import adjusted_score, analyze, persist_analysis, ranked_plan
from .planning import daily_plan
from .providers import Google
from .schemas import Approval, Feedback, ItemPatch, Preferences, category
from .security import current_user, utc
from .services import (
    dispatch,
    dispatch_lock,
    enqueue,
    get_sync_progress,
    reconcile_delivery,
    schedule_notifications,
    start_sync,
    tick,
)
from .whatsapp import error_hint, setup_status

if settings().live_setup_errors():
    raise RuntimeError("Live configuration is incomplete. Use app.launcher:create_app for setup status.")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
# HTTP client logs can contain sensitive URL query parameters.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app):
    if settings().demo_mode:
        Base.metadata.create_all(engine)
    scheduler = BackgroundScheduler(timezone=settings().timezone)
    if settings().scheduler_enabled:
        scheduler.add_job(tick, "interval", minutes=1, id="lifeguard", max_instances=1, coalesce=True)
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title="LifeGuard AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings().frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(auth_router)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    from fastapi.responses import JSONResponse

    logging.getLogger(__name__).error(
        "Request failed: %s %s (%s)", request.method, request.url.path, type(exc).__name__
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Operation failed. Check service configuration and try again. Private provider details were omitted."
        },
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "demo": settings().demo_mode}


@app.get("/api/me")
def me(user=Depends(current_user), db=Depends(get_db)):
    whatsapp = setup_status()
    telegram_setup = telegram.setup_status(db, user.id)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "demo": settings().demo_mode,
        "preferences": Preferences.model_validate(user.preferences),
        "synced_at": user.synced_at,
        "sync_error": user.sync_error,
        "whatsapp_setup": whatsapp,
        "telegram_setup": telegram_setup,
        "integrations": {
            "google": "demo" if settings().demo_mode else "connected" if user.tokens else "disconnected",
            "gemini": "demo"
            if settings().demo_mode
            else "configured"
            if settings().gemini_api_key
            else "missing",
            "telegram": "simulated"
            if settings().demo_mode
            else "connected"
            if telegram_setup["linked"]
            else "configured"
            if telegram_setup["configured"]
            else "missing",
            "whatsapp": "simulated"
            if settings().demo_mode
            else "configured"
            if whatsapp["configured"]
            else "missing",
        },
    }


def item_json(item):
    due = utc(item.deadline) if item.deadline else None
    hours = (due - now()).total_seconds() / 3600 if due else None
    risk = (
        "resolved"
        if item.status == "completed"
        else "overdue"
        if hours is not None and hours < 0
        else "high"
        if hours is not None and hours < 24
        else "moderate"
        if hours is not None and hours < 72
        else "low"
    )
    return {
        "id": item.id,
        "kind": item.kind,
        "title": item.title,
        "owner": item.owner,
        "deadline": due,
        "status": item.status,
        "risk": risk,
        "evidence": item.evidence,
        "confidence": item.confidence,
        "history": item.history,
        "source_id": item.source_id,
        "calendar_id": item.calendar_id,
    }


@app.get("/api/dashboard")
def dashboard(user=Depends(current_user), db=Depends(get_db)):
    emails = db.scalars(
        select(Email).where(Email.user_id == user.id).order_by(Email.received_at.desc())
    ).all()
    items = db.scalars(select(Item).where(Item.user_id == user.id).order_by(Item.created_at.desc())).all()
    notifications = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).all()
    serialized = [item_json(i) for i in items]
    return {
        "emails": [
            {
                "id": e.id,
                "subject": e.subject,
                "sender": e.sender,
                "direction": e.direction,
                "received_at": utc(e.received_at),
                "analysis": e.analysis,
                "feedback": e.feedback,
            }
            for e in emails
        ],
        "items": serialized,
        "plan": [
            p
            for p in (user.daily_plan or {}).get("steps", [])
            if any(i.id == p["id"] and i.status != "completed" for i in items)
        ]
        or ranked_plan(items),
        "plan_source": (user.daily_plan or {}).get("source", "deadline ranking"),
        "notifications": [
            {
                "id": n.id,
                "kind": n.kind,
                "channel": n.channel,
                "body": n.body,
                "status": n.status,
                "created_at": utc(n.created_at),
                "attempts": n.attempts,
                "error_code": n.error_code,
                "error_hint": telegram.error_hint(n.error_code)
                if n.channel == "telegram"
                else error_hint(n.error_code),
                "status_checked_at": utc(n.status_checked_at) if n.status_checked_at else None,
            }
            for n in notifications
        ],
        "stats": {
            "emails": len(emails),
            "critical": sum(e.analysis.get("score", 0) >= 85 for e in emails),
            "pending": sum(i.status != "completed" for i in items),
            "completed": sum(i.status == "completed" for i in items),
            "overdue": sum(i["risk"] == "overdue" for i in serialized),
        },
        "activity": [
            {
                "day": (now() - timedelta(days=n)).strftime("%a"),
                "emails": sum(
                    utc(e.received_at).date() == (now() - timedelta(days=n)).date() for e in emails
                ),
            }
            for n in range(6, -1, -1)
        ],
    }


@app.post("/api/sync", status_code=202)
def sync(user=Depends(current_user), db=Depends(get_db)):
    started = start_sync(user.id)
    return {"started": started, "status": "queued" if started else "running", "demo": settings().demo_mode}


@app.get("/api/sync/status")
def sync_status(user=Depends(current_user), db=Depends(get_db)):
    return {
        "synced_at": utc(user.synced_at).isoformat() if user.synced_at else None,
        "error": user.sync_error,
        "email_count": db.scalar(select(func.count()).select_from(Email).where(Email.user_id == user.id)),
        "progress": get_sync_progress(user.id),
    }


@app.post("/api/plan")
def generate_plan(user=Depends(current_user), db=Depends(get_db)):
    items = db.scalars(select(Item).where(Item.user_id == user.id)).all()
    return {"steps": daily_plan(db, user, items, force=True)}


@app.get("/api/emails/{email_id}")
def email_detail(email_id: str, user=Depends(current_user), db=Depends(get_db)):
    email = db.scalar(select(Email).where(Email.id == email_id, Email.user_id == user.id))
    if not email:
        raise HTTPException(404, "Email not found")
    return {"body": email.body}


@app.post("/api/emails/{email_id}/feedback")
def feedback(email_id: str, payload: Feedback, user=Depends(current_user), db=Depends(get_db)):
    email = db.scalar(select(Email).where(Email.id == email_id, Email.user_id == user.id))
    if not email:
        raise HTTPException(404, "Email not found")
    email.feedback = payload.score
    db.flush()
    score = adjusted_score(db, user, email.sender, email.analysis.get("base_score", email.analysis["score"]))
    email.analysis = email.analysis | {"score": score, "category": category(score)}
    db.commit()
    return {"ok": True}


def owned_item(db, user, item_id):
    item = db.scalar(select(Item).where(Item.id == item_id, Item.user_id == user.id))
    if not item:
        raise HTTPException(404, "Item not found")
    return item


@app.patch("/api/items/{item_id}")
def update_item(item_id: str, payload: ItemPatch, user=Depends(current_user), db=Depends(get_db)):
    item = owned_item(db, user, item_id)
    item.status = payload.status
    item.history = item.history + [{"at": now().isoformat(), "event": "user_" + payload.status}]
    db.commit()
    return item_json(item)


@app.get("/api/items/{item_id}/follow-up")
def follow_up(item_id: str, user=Depends(current_user), db=Depends(get_db)):
    item = owned_item(db, user, item_id)
    return {
        "draft": f"Hi {item.owner},\n\nFollowing up on: {item.title}. Could you share a status update and confirm the expected completion date?\n\nThank you,\n{user.name}",
        "sent": False,
    }


def cancel_channel(db, user_id, channel):
    for notice in db.scalars(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.channel == channel,
            Notification.status == "pending",
        )
    ):
        notice.status = "canceled"


@app.put("/api/preferences")
def preferences(payload: Preferences, user=Depends(current_user), db=Depends(get_db)):
    if payload.whatsapp_enabled and not payload.whatsapp_number:
        raise HTTPException(422, "Add a WhatsApp phone number before enabling notifications")
    with dispatch_lock:
        db.refresh(user)
        if payload.telegram_enabled and not telegram.linked_chat(db, user.id):
            raise HTTPException(422, "Connect your private Telegram bot chat before enabling Telegram")
        old = Preferences.model_validate(user.preferences)
        if not payload.whatsapp_enabled:
            payload.whatsapp_trial_reminders_enabled = False
        if payload.whatsapp_trial_reminders_enabled:
            if setup_status()["mode"] != "trial":
                # Carrying an old opt-in into production must not authorize a
                # different message type or resurrect trial reminders.
                payload.whatsapp_trial_reminders_enabled = False
            elif (
                not payload.whatsapp_enabled
                or not payload.whatsapp_number
                or not setup_status()["configured"]
            ):
                raise HTTPException(422, "Configure and enable WhatsApp before opting into trial check-ins")
            elif old.whatsapp_trial_reminders_enabled and old.whatsapp_number != payload.whatsapp_number:
                # The previous opt-in was granted for the previous recipient.
                payload.whatsapp_trial_reminders_enabled = False
        if not payload.whatsapp_enabled or old.whatsapp_number != payload.whatsapp_number:
            cancel_channel(db, user.id, "whatsapp")
        if old.whatsapp_trial_reminders_enabled and not payload.whatsapp_trial_reminders_enabled:
            for notice in db.scalars(
                select(Notification).where(
                    Notification.user_id == user.id,
                    Notification.channel == "whatsapp",
                    Notification.kind == "trial_reminder",
                    Notification.status == "pending",
                )
            ):
                notice.status = "canceled"
        if not payload.telegram_enabled:
            cancel_channel(db, user.id, "telegram")
        user.preferences = payload.model_dump()
        db.commit()
    return user.preferences


@app.post("/api/telegram/link/start")
def start_telegram_link(user=Depends(current_user), db=Depends(get_db)):
    with dispatch_lock:
        db.refresh(user)
        try:
            # Re-pairing after a server bot change must never send old queued alerts.
            if not telegram.linked_chat(db, user.id):
                cancel_channel(db, user.id, "telegram")
                user.preferences = Preferences.model_validate(user.preferences).model_dump() | {
                    "telegram_enabled": False
                }
                db.commit()
            return telegram.create_link(db, user.id)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        except telegram.TelegramError as exc:
            raise HTTPException(
                502,
                telegram.error_hint(str(exc.code))
                or "Could not connect to Telegram. Check bot configuration and try again.",
            ) from None


@app.post("/api/telegram/link/check")
def check_telegram_link(user=Depends(current_user), db=Depends(get_db)):
    with dispatch_lock:
        try:
            return {"linked": telegram.check_link(db, user.id)}
        except telegram.TelegramError as exc:
            raise HTTPException(
                502, telegram.error_hint(str(exc.code)) or "Could not check Telegram. Try again."
            ) from None


@app.post("/api/telegram/unlink")
def unlink_telegram(user=Depends(current_user), db=Depends(get_db)):
    with dispatch_lock:
        db.refresh(user)
        cancel_channel(db, user.id, "telegram")
        user.preferences = Preferences.model_validate(user.preferences).model_dump() | {
            "telegram_enabled": False
        }
        connection = db.get(TelegramConnection, user.id)
        if connection:
            db.delete(connection)
        db.commit()
    return {"ok": True}


@app.post("/api/notifications/preview")
def preview_notifications(user=Depends(current_user), db=Depends(get_db)):
    if not settings().demo_mode:
        raise HTTPException(400, "Manual simulation is only available in demo mode")
    schedule_notifications(db, user)
    dispatch(db, user_id=user.id)
    return {"ok": True}


@app.post("/api/notifications/test")
def test_notification(
    channel: Literal["whatsapp", "telegram"] = "whatsapp", user=Depends(current_user), db=Depends(get_db)
):
    """An explicit, rate-limited test to the saved and opted-in destination only."""
    with dispatch_lock:
        db.refresh(user)
        prefs = Preferences.model_validate(user.preferences)
        if channel == "telegram":
            if not prefs.telegram_enabled or not telegram.linked_chat(db, user.id):
                raise HTTPException(422, "Connect and enable Telegram, then save preferences first")
            if not telegram.setup_status(db, user.id)["configured"]:
                raise HTTPException(409, "Configure TELEGRAM_BOT_TOKEN in the backend environment first")
        else:
            if not prefs.whatsapp_enabled or not prefs.whatsapp_number:
                raise HTTPException(422, "Save a WhatsApp number and enable notifications first")
            if not setup_status()["configured"]:
                raise HTTPException(409, "Configure Twilio in the backend environment and restart first")
        recent = db.scalar(
            select(Notification.id)
            .where(
                Notification.user_id == user.id,
                Notification.kind == "test",
                Notification.channel == channel,
                Notification.created_at >= now() - timedelta(minutes=1),
            )
            .limit(1)
        )
        if recent:
            raise HTTPException(429, "Wait one minute before sending another test")
        test_body = (
            "Twilio trial connection test (preset template; actual text is provided by Twilio)."
            if channel == "whatsapp" and setup_status()["mode"] == "trial"
            else "LifeGuard AI test message. Your WhatsApp notification connection is being checked."
        )
        notice = enqueue(
            db,
            user,
            "test:" + now().isoformat(),
            "test",
            test_body,
            channel,
        )
        db.commit()
        dispatch(db, user_id=user.id, notification_id=notice.id)
        return {
            "id": notice.id,
            "status": notice.status,
            "channel": channel,
            "error_hint": telegram.error_hint(notice.error_code)
            if channel == "telegram"
            else error_hint(notice.error_code),
        }


@app.post("/api/notifications/reconcile")
def refresh_delivery(user=Depends(current_user), db=Depends(get_db)):
    return {"checked": reconcile_delivery(db, user_id=user.id)}


def event_bounds(event):
    def parse(value):
        raw = value.get("dateTime") or value.get("date")
        result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return utc(result)

    return parse(event["start"]), parse(event["end"])


@app.get("/api/calendar")
def calendar(user=Depends(current_user), db=Depends(get_db)):
    if settings().demo_mode:
        start = (now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        events = [
            {
                "id": "demo-meeting",
                "summary": "Product team catch-up",
                "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": (start + timedelta(hours=1)).isoformat()},
            },
            {
                "id": "demo-review",
                "summary": "Design review",
                "start": {"dateTime": (start + timedelta(minutes=30)).isoformat()},
                "end": {"dateTime": (start + timedelta(hours=1, minutes=30)).isoformat()},
            },
        ]
        for item in db.scalars(select(Item).where(Item.user_id == user.id, Item.calendar_id.is_not(None))):
            if item.deadline:
                events.append(
                    {
                        "id": item.calendar_id,
                        "summary": item.title,
                        "start": {"dateTime": utc(item.deadline).isoformat()},
                        "end": {"dateTime": (utc(item.deadline) + timedelta(minutes=30)).isoformat()},
                    }
                )
    else:
        events = Google(db, user).events()
    conflicts = []
    busy = [e for e in events if e.get("status") != "cancelled" and e.get("transparency") != "transparent"]
    for index, first in enumerate(busy):
        a, b = event_bounds(first)
        for second in busy[index + 1 :]:
            c, d = event_bounds(second)
            if a < d and c < b:
                conflicts.append(
                    {"first": first.get("summary", "Untitled"), "second": second.get("summary", "Untitled")}
                )
    return {"events": events, "conflicts": conflicts, "demo": settings().demo_mode}


@app.post("/api/items/{item_id}/calendar")
def approve_calendar(item_id: str, payload: Approval, user=Depends(current_user), db=Depends(get_db)):
    item = owned_item(db, user, item_id)
    if not item.deadline:
        raise HTTPException(400, "A deadline is required")
    if item.calendar_id:
        return {"id": item.calendar_id, "demo": settings().demo_mode}
    event_id = hashlib.sha256((user.id + item.id).encode()).hexdigest()
    event = {
        "id": event_id,
        "summary": item.title,
        "description": "Approved LifeGuard AI deadline reminder",
        "start": {"dateTime": utc(item.deadline).isoformat()},
        "end": {"dateTime": (utc(item.deadline) + timedelta(minutes=30)).isoformat()},
    }
    result = event if settings().demo_mode else Google(db, user).create_event(event)
    item.calendar_id = result["id"]
    item.history = item.history + [
        {"at": now().isoformat(), "event": "calendar_approved", "demo": settings().demo_mode}
    ]
    db.commit()
    return {"id": item.calendar_id, "demo": settings().demo_mode}


@app.post("/api/documents")
def document(file: UploadFile = File(...), user=Depends(current_user), db=Depends(get_db)):
    extension = Path(file.filename or "").suffix.lower()
    if extension not in {".pdf", ".txt"}:
        raise HTTPException(415, "Upload a PDF or UTF-8 text file")
    content = file.file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Maximum document size is 10 MB")
    source = "document:" + hashlib.sha256(content).hexdigest()
    existing = db.scalar(select(Email).where(Email.user_id == user.id, Email.provider_id == source))
    if existing:
        return {"id": existing.id, "duplicate": True, "analysis": existing.analysis}
    try:
        if extension == ".pdf":
            import pymupdf

            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                if pdf.needs_pass or len(pdf) > 100:
                    raise ValueError("Encrypted or oversized PDF")
                text = "\n".join(page.get_text() for page in pdf)
        else:
            text = content.decode("utf-8")
    except Exception:
        raise HTTPException(
            422, "Cannot read this document; use an unencrypted PDF (up to 100 pages) or UTF-8 text"
        )
    if not text.strip():
        raise HTTPException(
            422, "No extractable text found. Scanned PDFs require OCR, which is not included."
        )
    if len(text) > 60000:
        raise HTTPException(413, "Document exceeds 60,000 extracted characters; split it into smaller files")
    result = analyze(db, user, file.filename, text, source, user.email, "document")
    data = result.model_dump(mode="json") | {"category": category(result.score), "base_score": result.score}
    email = Email(
        user_id=user.id,
        provider_id=source,
        thread_id=source,
        subject=file.filename,
        sender="Uploaded document",
        direction="document",
        body=text,
        received_at=now(),
        analysis=data,
    )
    db.add(email)
    db.flush()
    persist_analysis(db, user, email.id, source, result)
    db.commit()
    return {"id": email.id, "duplicate": False, "analysis": data}


@app.delete("/api/account")
def delete_account(payload: Approval, user=Depends(current_user), db=Depends(get_db)):
    with dispatch_lock:
        for table in (Notification, TelegramConnection, Item, Email, Session):
            db.execute(delete(table).where(table.user_id == user.id))
        db.delete(user)
        db.commit()
    from fastapi.responses import JSONResponse

    response = JSONResponse({"ok": True})
    response.delete_cookie("lg_session")
    return response
