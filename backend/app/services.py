import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, or_, select

from . import telegram
from .config import settings
from .db import Email, Item, Notification, SessionLocal, User, now
from .intelligence import adjusted_score, analyze, persist_analysis
from .planning import daily_plan
from .providers import Google, whatsapp
from .schemas import Preferences, category
from .security import utc
from .whatsapp import message_status, response_error_code, setup_status

log = logging.getLogger(__name__)
# One API process is supported. Deployment docs prohibit multiple scheduler workers.
sync_lock = threading.Lock()
dispatch_lock = threading.RLock()
reconcile_lock = threading.Lock()
progress_lock = threading.Lock()
sync_progress = {}
sync_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lifeguard-sync")


def set_progress(user_id, **changes):
    with progress_lock:
        sync_progress[user_id] = sync_progress.get(user_id, {}) | changes


def get_sync_progress(user_id):
    with progress_lock:
        return {"status": "idle", "stage": "idle", "processed": 0, "total": 0, "remaining": 0} | dict(
            sync_progress.get(user_id, {})
        )


def start_sync(user_id):
    with progress_lock:
        if sync_progress.get(user_id, {}).get("status") in {"queued", "running"}:
            return False
        sync_progress[user_id] = {
            "status": "queued",
            "stage": "queued",
            "processed": 0,
            "total": 0,
            "remaining": 0,
            "started_at": now().isoformat(),
        }
    try:
        sync_executor.submit(run_sync_job, user_id)
    except RuntimeError:
        set_progress(user_id, status="failed", stage="failed")
        raise
    return True


def run_sync_job(user_id):
    try:
        with SessionLocal() as db:
            user = db.get(User, user_id)
            if not user:
                set_progress(user_id, status="idle", stage="idle")
                return
            sync_user(db, user)
    except Exception:
        set_progress(user_id, status="failed", finished_at=now().isoformat())
        log.warning("Background sync failed for user %s", user_id)


def safe_sync_error(exc, stage):
    status = getattr(exc, "code", None)
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
    if stage == "analyzing":
        if status == 429:
            return "Gemini quota or rate limit reached. Check your AI Studio quota/billing, then retry sync. Already analyzed emails are saved."
        if status in {401, 403}:
            return "Gemini rejected access. Check GEMINI_API_KEY and project permissions."
        if status == 404:
            return "The configured Gemini model is unavailable. Check GEMINI_MODEL for your project."
        if status == 400:
            return "Gemini rejected the analysis request. Check model compatibility and configuration."
        return "Gemini analysis failed or timed out. Retry sync; already analyzed emails are saved."
    if stage == "saving":
        return "Could not save the analysis to the database. Check the database connection and migrations, then retry sync."
    if status in {401, 403}:
        return "Gmail access was rejected. Enable Gmail API and reconnect Google with Gmail permission."
    return "Gmail retrieval failed or timed out. Retry sync; your last completed checkpoint is preserved."


def enqueue(db, user, key, kind, body, channel="whatsapp"):
    if channel == "telegram":
        key = "telegram:" + key
        body = telegram.notification_text(kind)
    old = db.scalar(
        select(Notification).where(Notification.user_id == user.id, Notification.dedupe_key == key)
    )
    if old:
        return old
    notification = Notification(user_id=user.id, dedupe_key=key, kind=kind, body=body, channel=channel)
    db.add(notification)
    db.flush()
    return notification


def enabled_channels(db, user, prefs, *, kind=None):
    channels = []
    cfg = settings()
    if kind == "trial_reminder":
        return (
            ["whatsapp"]
            if (
                not cfg.demo_mode
                and cfg.twilio_trial_mode
                and prefs.whatsapp_enabled
                and prefs.whatsapp_number
                and prefs.whatsapp_trial_reminders_enabled
                and setup_status()["configured"]
            )
            else []
        )
    whatsapp_allowed = cfg.demo_mode or not cfg.twilio_trial_mode or kind == "test"
    if prefs.whatsapp_enabled and prefs.whatsapp_number and whatsapp_allowed:
        channels.append("whatsapp")
    if prefs.telegram_enabled and telegram.linked_chat(db, user.id):
        channels.append("telegram")
    return channels


def enqueue_channels(db, user, prefs, key, kind, body):
    for channel in enabled_channels(db, user, prefs, kind=kind):
        enqueue(db, user, key, kind, body, channel)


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
    set_progress(user.id, stage="saving")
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
    with dispatch_lock:
        db.refresh(user)
        prefs = Preferences.model_validate(user.preferences)
        if score >= 85 and prefs.critical_alerts:
            enqueue_channels(
                db,
                user,
                prefs,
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
        set_progress(
            user.id,
            status="completed",
            stage="completed",
            processed=0,
            total=0,
            remaining=0,
            finished_at=now().isoformat(),
        )
        return 0
    with sync_lock:
        try:
            # A queued request must use the checkpoint committed by the previous sync.
            db.refresh(user)
            user.sync_error = None
            db.commit()
            set_progress(
                user.id,
                status="running",
                stage="listing",
                processed=0,
                total=0,
                remaining=0,
                started_at=now().isoformat(),
            )
            google = Google(db, user)
            ids, cursor = google.messages(user.history_id)
            if user.history_id:
                # Reconcile the recent window too, so new arrivals and interrupted
                # initial scans are picked up without replaying the whole mailbox.
                recent_ids, _ = google.message_ids()
                ids = list(dict.fromkeys(recent_ids + ids))
            count = 0
            existing = set(db.scalars(select(Email.provider_id).where(Email.user_id == user.id)).all())
            pending_ids = [message_id for message_id in ids if message_id not in existing]
            batch_ids = pending_ids[: settings().sync_batch_size]
            remaining = len(pending_ids) - len(batch_ids)
            set_progress(user.id, stage="fetching", total=len(batch_ids), remaining=remaining, fetched=0)
            db.commit()
            messages = []
            for index, message_id in enumerate(batch_ids):
                try:
                    messages.append(google.message(message_id))
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 404:
                        raise
                set_progress(user.id, fetched=index + 1)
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
                    set_progress(user.id, stage="analyzing")
                    count += ingest(db, user, message)
                    set_progress(user.id, processed=count)
            if count:
                user.daily_plan = {}
            # Never checkpoint past messages left for another batch.
            if not remaining:
                user.history_id = cursor
            user.synced_at, user.sync_error = now(), None
            db.commit()
            set_progress(
                user.id,
                status="partial" if remaining else "completed",
                stage="completed",
                remaining=remaining,
                finished_at=now().isoformat(),
            )
            return count
        except Exception as exc:
            stage = get_sync_progress(user.id).get("stage", "listing")
            db.rollback()
            user.sync_error = safe_sync_error(exc, stage)
            db.commit()
            set_progress(user.id, status="failed", stage=stage, finished_at=now().isoformat())
            log.warning(
                "Sync failed for user %s at %s (%s); private details omitted",
                user.id,
                stage,
                type(exc).__name__,
            )
            raise


def schedule_notifications(db, user):
    with dispatch_lock:
        db.refresh(user)
        _schedule_notifications(db, user)


def trial_reminder_slot(prefs, checked):
    local = checked.astimezone(ZoneInfo(prefs.timezone))
    if local.hour not in {prefs.daily_hour, (prefs.daily_hour + 12) % 24}:
        return None
    return f"trial-reminder:{local.date().isoformat()}:{local.hour:02d}"


def trial_reminder_recent_attempt(db, checked):
    # The installation uses a shared Twilio account. Only aggregate attempt
    # metadata is inspected; no other user's content or identity is exposed.
    return bool(
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.channel == "whatsapp",
                Notification.kind == "trial_reminder",
                Notification.attempts > 0,
                Notification.created_at > checked - timedelta(hours=12),
            )
        )
    )


def schedule_trial_reminder(db, user, prefs):
    if "whatsapp" not in enabled_channels(db, user, prefs, kind="trial_reminder"):
        return
    checked = now()
    slot = trial_reminder_slot(prefs, checked)
    if slot and not trial_reminder_recent_attempt(db, checked):
        enqueue(
            db,
            user,
            slot,
            "trial_reminder",
            "Twilio trial check-in (fixed sample template, not an actual email or event). Open LifeGuard AI for your digest.",
        )


def _schedule_notifications(db, user):
    prefs = Preferences.model_validate(user.preferences)
    schedule_trial_reminder(db, user, prefs)
    if not enabled_channels(db, user, prefs):
        db.commit()
        return
    local = now().astimezone(ZoneInfo(prefs.timezone))
    items = db.scalars(select(Item).where(Item.user_id == user.id)).all()
    if local.hour >= prefs.daily_hour:
        plan = daily_plan(db, user, items)
        body = "LifeGuard daily plan\n" + (
            "\n".join(f"{n + 1}. {p['title']}: {p['reason']}" for n, p in enumerate(plan))
            or "No pending responsibilities. Enjoy your day."
        )
        enqueue_channels(db, user, prefs, "daily:" + local.date().isoformat(), "daily", body)
    if prefs.deadline_reminders:
        for item in items:
            if item.status == "completed" or not item.deadline:
                continue
            hours = (utc(item.deadline) - now()).total_seconds() / 3600
            if hours <= 24:
                kind = "overdue" if hours < 0 else "deadline"
                key = f"{kind}:{item.id}:{local.date()}:{utc(item.deadline).isoformat()}"
                enqueue_channels(
                    db,
                    user,
                    prefs,
                    key,
                    kind,
                    f"{kind.title()}: {item.title}\nDue {utc(item.deadline).astimezone(ZoneInfo(prefs.timezone)).isoformat()}",
                )
    db.commit()


def dispatch(db, *, user_id=None, notification_id=None):
    with dispatch_lock:
        query = select(Notification).where(Notification.status == "pending", Notification.attempts < 4)
        if user_id is not None:
            query = query.where(Notification.user_id == user_id)
        if notification_id is not None:
            query = query.where(Notification.id == notification_id)
        messages = db.scalars(query.order_by(Notification.created_at)).all()
        for message in messages:
            user = db.get(User, message.user_id)
            if not user:
                continue
            db.refresh(user)
            prefs = Preferences.model_validate(user.preferences)
            if message.channel not in enabled_channels(db, user, prefs, kind=message.kind):
                message.status = "canceled"
                db.commit()
                continue
            if (message.kind == "critical" and not prefs.critical_alerts) or (
                message.kind in {"deadline", "overdue"} and not prefs.deadline_reminders
            ):
                message.status = "canceled"
                db.commit()
                continue
            if message.kind == "trial_reminder":
                checked = now()
                if (
                    message.dedupe_key != trial_reminder_slot(prefs, checked)
                    or message.attempts
                    or trial_reminder_recent_attempt(db, checked)
                ):
                    message.status = "canceled"
                    db.commit()
                    continue
                # For this kind, created_at tracks the first submission time so
                # delayed scheduler runs cannot violate the rolling quota cap.
                message.created_at = checked
            message.status, message.attempts = "sending", message.attempts + 1
            message.error_code = None
            db.commit()
            if settings().demo_mode:
                message.status = "simulated"
            else:
                try:
                    if message.channel == "telegram":
                        message.provider_id = telegram.send_message(
                            telegram.linked_chat(db, user.id), message.kind
                        )
                    else:
                        message.provider_id = whatsapp(prefs.whatsapp_number, message.body, message.kind)
                    message.status = "accepted"
                except telegram.TelegramError as exc:
                    code = exc.code
                    message.error_code = str(code) if code else None
                    # Honor a long Retry-After without an early retry. Only clear
                    # rate-limit rejections are safe to retry on the next tick.
                    if code == 429 and (exc.retry_after or 0) <= 60 and message.attempts < 4:
                        message.status = "pending"
                    elif code == 401:
                        message.status = "configuration_required"
                    elif code and 400 <= code < 500 and code != 408:
                        message.status = "failed"
                    else:
                        message.status = "delivery_unknown"
                except httpx.HTTPStatusError as exc:
                    message.error_code = response_error_code(exc.response)
                    status = exc.response.status_code
                    if status == 429 and message.kind != "trial_reminder" and message.attempts < 4:
                        message.status = "pending"
                    elif status in {401, 403}:
                        message.status = "configuration_required"
                    elif 400 <= status < 500 and status != 408:
                        message.status = "failed"
                    else:
                        # Server failures and request timeouts can be ambiguous.
                        message.status = "delivery_unknown"
                except ValueError:
                    message.status = "configuration_required"
                except Exception:
                    message.status = "delivery_unknown"
            db.commit()


def reconcile_delivery(db, *, user_id=None):
    """Read-only provider checks: never submit another message to learn its status."""
    if settings().demo_mode or not setup_status()["configured"]:
        return 0
    with reconcile_lock:
        checked = now()
        query = select(Notification).where(
            Notification.channel == "whatsapp",
            Notification.provider_id.is_not(None),
            Notification.status.in_(["accepted", "queued", "sending", "sent", "delivered"]),
            Notification.created_at >= checked - timedelta(days=7),
            or_(
                Notification.status_checked_at.is_(None),
                Notification.status_checked_at < checked - timedelta(minutes=1),
            ),
        )
        if user_id is not None:
            query = query.where(Notification.user_id == user_id)
        candidates = db.scalars(
            query.order_by(Notification.status_checked_at.asc().nulls_first(), Notification.created_at).limit(
                10
            )
        ).all()
        # A failed lookup changes neither the delivery status nor the message reference.
        for notice in candidates:
            notice.status_checked_at = checked
            try:
                notice.status, notice.error_code = message_status(notice.provider_id)
            except Exception:
                log.warning("Twilio delivery lookup failed; private provider details omitted")
            db.commit()
        return len(candidates)


def tick():
    with SessionLocal() as db:
        users = db.scalars(select(User)).all()
        for user in users:
            try:
                if user.tokens and (
                    not user.synced_at
                    or now() - utc(user.synced_at) >= timedelta(minutes=settings().sync_interval_minutes)
                ):
                    progress = get_sync_progress(user.id)
                    attempted = progress.get("finished_at") or progress.get("started_at")
                    if not attempted or now() - datetime.fromisoformat(attempted) >= timedelta(
                        minutes=settings().sync_interval_minutes
                    ):
                        start_sync(user.id)
                schedule_notifications(db, user)
            except Exception:
                db.rollback()
                log.warning("Scheduled job failed for user %s", user.id)
        dispatch(db)
        reconcile_delivery(db)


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
