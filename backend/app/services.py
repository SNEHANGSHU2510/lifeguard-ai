import logging
import threading
from datetime import timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from .config import settings
from .db import Email, Item, Notification, SessionLocal, User, now
from .intelligence import adjusted_score, analyze, persist_analysis
from .planning import daily_plan
from .providers import Google, whatsapp
from .schemas import Preferences, category
from .security import utc

log = logging.getLogger(__name__)
# One API process is supported. Deployment docs prohibit multiple scheduler workers.
sync_lock = threading.Lock()
dispatch_lock = threading.Lock()


def enqueue(db, user, key, kind, body):
    old = db.scalar(
        select(Notification).where(Notification.user_id == user.id, Notification.dedupe_key == key)
    )
    if old:
        return old
    notification = Notification(user_id=user.id, dedupe_key=key, kind=kind, body=body)
    db.add(notification)
    db.flush()
    return notification


def ingest(db, user, message):
    if db.scalar(
        select(Email.id).where(Email.user_id == user.id, Email.provider_id == message["provider_id"])
    ):
        return False
    result = analyze(
        db,
        user,
        message["subject"],
        message["body"],
        message["thread_id"],
        message["sender"],
        message["direction"],
    )
    score = adjusted_score(db, user, message["sender"], result.score)
    data = result.model_dump(mode="json") | {
        "base_score": result.score,
        "score": score,
        "category": category(score),
    }
    email = Email(user_id=user.id, **message, analysis=data)
    db.add(email)
    db.flush()
    persist_analysis(db, user, email.id, email.thread_id, result)
    prefs = Preferences.model_validate(user.preferences)
    if score >= 85 and prefs.whatsapp_enabled and prefs.critical_alerts:
        enqueue(
            db,
            user,
            "critical:" + email.id,
            "critical",
            "Critical email: " + email.subject + "\n" + result.summary,
        )
    db.commit()
    return True


def sync_user(db, user):
    if settings().demo_mode:
        user.synced_at = now()
        db.commit()
        return 0
    with sync_lock:
        try:
            # A queued request must use the checkpoint committed by the previous sync.
            db.refresh(user)
            google = Google(db, user)
            ids, cursor = google.messages(user.history_id)
            if user.history_id:
                # Reconcile the recent window too, so new arrivals and interrupted
                # initial scans are picked up without replaying the whole mailbox.
                recent_ids, _ = google.message_ids()
                ids = list(dict.fromkeys(recent_ids + ids))
            count = 0
            messages = []
            for message_id in ids:
                if not db.scalar(
                    select(Email.id).where(Email.user_id == user.id, Email.provider_id == message_id)
                ):
                    try:
                        messages.append(google.message(message_id))
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code != 404:
                            raise
            # Prioritize recently active threads while preserving the order of
            # promises and completion evidence within each thread.
            threads = {}
            for message in messages:
                threads.setdefault(message["thread_id"], []).append(message)
            ordered_threads = sorted(
                threads.values(), key=lambda group: max(m["received_at"] for m in group), reverse=True
            )
            for group in ordered_threads:
                for message in sorted(group, key=lambda m: m["received_at"]):
                    count += ingest(db, user, message)
            if count:
                user.daily_plan = {}
            user.history_id, user.synced_at, user.sync_error = cursor, now(), None
            db.commit()
            return count
        except Exception:
            db.rollback()
            user.sync_error = "Sync failed; check provider configuration and reconnect if access was revoked."
            db.commit()
            log.warning("Sync failed for user %s; private provider response omitted", user.id)
            raise


def schedule_notifications(db, user):
    prefs = Preferences.model_validate(user.preferences)
    if not prefs.whatsapp_enabled:
        return
    local = now().astimezone(ZoneInfo(prefs.timezone))
    items = db.scalars(select(Item).where(Item.user_id == user.id)).all()
    if local.hour >= prefs.daily_hour:
        plan = daily_plan(db, user, items)
        body = "LifeGuard daily plan\n" + (
            "\n".join(f"{n + 1}. {p['title']}: {p['reason']}" for n, p in enumerate(plan))
            or "No pending responsibilities. Enjoy your day."
        )
        enqueue(db, user, "daily:" + local.date().isoformat(), "daily", body)
    if prefs.deadline_reminders:
        for item in items:
            if item.status == "completed" or not item.deadline:
                continue
            hours = (utc(item.deadline) - now()).total_seconds() / 3600
            if hours <= 24:
                kind = "overdue" if hours < 0 else "deadline"
                key = f"{kind}:{item.id}:{local.date()}:{utc(item.deadline).isoformat()}"
                enqueue(
                    db,
                    user,
                    key,
                    kind,
                    f"{kind.title()}: {item.title}\nDue {utc(item.deadline).astimezone(ZoneInfo(prefs.timezone)).isoformat()}",
                )
    db.commit()


def dispatch(db):
    with dispatch_lock:
        messages = db.scalars(
            select(Notification).where(Notification.status == "pending", Notification.attempts < 4)
        ).all()
        for message in messages:
            user = db.get(User, message.user_id)
            prefs = Preferences.model_validate(user.preferences)
            if not prefs.whatsapp_enabled or not prefs.whatsapp_number:
                continue
            message.status, message.attempts = "sending", message.attempts + 1
            db.commit()
            if settings().demo_mode:
                message.status = "simulated"
            else:
                try:
                    message.provider_id = whatsapp(prefs.whatsapp_number, message.body, message.kind)
                    message.status = "accepted"
                except httpx.HTTPStatusError as exc:
                    # Only a definitive rejection (429) can be retried automatically.
                    message.status = (
                        "pending" if exc.response.status_code == 429 and message.attempts < 4 else "failed"
                    )
                except ValueError:
                    message.status = "configuration_required"
                except Exception:
                    message.status = "delivery_unknown"
            db.commit()


def tick():
    with SessionLocal() as db:
        users = db.scalars(select(User)).all()
        for user in users:
            try:
                if user.tokens and (
                    not user.synced_at
                    or now() - utc(user.synced_at) >= timedelta(minutes=settings().sync_interval_minutes)
                ):
                    sync_user(db, user)
                schedule_notifications(db, user)
            except Exception:
                db.rollback()
                log.warning("Scheduled job failed for user %s", user.id)
        dispatch(db)


def seed_demo(db, user):
    if db.scalar(select(Email.id).where(Email.user_id == user.id)):
        return
    tomorrow = (now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    rows = [
        (
            "demo-1",
            "Design review — final approval",
            "Maya Chen <maya@example.com>",
            "received",
            94,
            "Please approve the final designs before tomorrow’s handoff. The team is waiting on your decision.",
            "responsibility",
            tomorrow,
        ),
        (
            "demo-2",
            "Interview with Northstar",
            "Talent team <careers@example.com>",
            "received",
            82,
            "Your product interview is confirmed. Please send your portfolio before the call.",
            "responsibility",
            tomorrow + timedelta(days=1),
        ),
        (
            "demo-3",
            "I’ll share the project proposal",
            user.email,
            "sent",
            74,
            "I will send you the updated project proposal by Friday.",
            "commitment",
            tomorrow + timedelta(days=3),
        ),
        (
            "demo-4",
            "Invoice payment reminder",
            "Studio billing <billing@example.com>",
            "received",
            88,
            "Please settle invoice INV-1042. Payment was due yesterday.",
            "responsibility",
            now() - timedelta(days=1),
        ),
        (
            "demo-5",
            "Research notes are on their way",
            "Alex Rivera <alex@example.com>",
            "received",
            60,
            "I will share the research notes with you tomorrow afternoon.",
            "commitment",
            tomorrow,
        ),
        (
            "demo-6",
            "Your weekly design inspiration",
            "Design Weekly <digest@example.com>",
            "received",
            12,
            "A collection of interesting reads for your weekend. Unsubscribe anytime.",
            None,
            None,
        ),
        (
            "demo-7",
            "Proposal received — thank you",
            "Maya Chen <maya@example.com>",
            "received",
            45,
            "The proposal arrived and looks good. Thanks for sending it over.",
            None,
            None,
        ),
    ]
    for index, (provider_id, subject, sender, direction, score, body, kind, deadline) in enumerate(rows):
        email = Email(
            user_id=user.id,
            provider_id=provider_id,
            thread_id=provider_id,
            sender=sender,
            subject=subject,
            body=body,
            direction=direction,
            received_at=now() - timedelta(hours=index * 3),
            analysis={
                "score": score,
                "base_score": score,
                "category": category(score),
                "summary": body,
                "reason": "Demo example: "
                + (
                    "time-sensitive responsibility with consequences for delay."
                    if score >= 65
                    else "informational update with no immediate action."
                ),
                "promotional": score < 20,
            },
        )
        db.add(email)
        db.flush()
        if kind:
            db.add(
                Item(
                    user_id=user.id,
                    source_id=email.id,
                    thread_id=provider_id,
                    key=provider_id,
                    kind=kind,
                    title=subject,
                    owner=sender if provider_id == "demo-5" else user.email,
                    deadline=deadline,
                    confidence=0.94,
                    evidence=body,
                    status="pending",
                    history=[{"at": now().isoformat(), "event": "extracted", "source": email.id}],
                )
            )
    db.commit()
