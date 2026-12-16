import base64
from datetime import timedelta

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from .config import settings
from .db import now
from .security import decrypt, encrypt


def transient(exc):
    return isinstance(exc, httpx.RequestError) or (
        isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {429, 500, 502, 503, 504}
    )


@retry(
    retry=retry_if_exception(transient),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, max=20),
    reraise=True,
)
def request(method, url, **kwargs):
    with httpx.Client(timeout=30) as client:
        response = client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else {}


class Google:
    def __init__(self, db, user):
        self.db, self.user = db, user

    def access_token(self):
        tokens = decrypt(self.user.tokens)
        if tokens.get("expires", 0) < now().timestamp() + 60:
            result = request(
                "POST",
                "https://oauth2.googleapis.com/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": tokens["refresh_token"],
                    "client_id": settings().google_client_id,
                    "client_secret": settings().google_client_secret,
                },
            )
            tokens.update(result)
            tokens["expires"] = now().timestamp() + result.get("expires_in", 3600)
            self.user.tokens = encrypt(tokens)
            self.db.commit()
        return tokens["access_token"]

    def call(self, path, method="GET", **kwargs):
        return request(
            method,
            "https://www.googleapis.com/" + path,
            headers={"Authorization": "Bearer " + self.access_token()},
            **kwargs,
        )

    def message_ids(self, history_id=None):
        ids, page, cursor = {}, None, history_id
        while True:
            if history_id:
                params = {"startHistoryId": history_id, "historyTypes": "messageAdded", "maxResults": 100}
                path = "gmail/v1/users/me/history"
            else:
                params = {
                    "maxResults": 100,
                    "q": f"in:anywhere -in:spam -in:trash -in:drafts newer_than:{settings().sync_recent_days}d",
                }
                path = "gmail/v1/users/me/messages"
            if page:
                params["pageToken"] = page
            data = self.call(path, params=params)
            if history_id:
                cursor = data.get("historyId", cursor)
                for entry in data.get("history", []):
                    ids.update((m["message"]["id"], None) for m in entry.get("messagesAdded", []))
            else:
                ids.update((m["id"], None) for m in data.get("messages", []))
            page = data.get("nextPageToken")
            if not page:
                return list(ids), cursor

    def messages(self, history_id):
        # Capture high-water mark before the full scan, so concurrent arrivals are not skipped.
        baseline = self.call("gmail/v1/users/me/profile")["historyId"]
        try:
            ids, cursor = self.message_ids(history_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404 or not history_id:
                raise
            ids, cursor = self.message_ids()
        return ids, cursor if history_id and cursor else baseline

    def message(self, message_id):
        data = self.call(f"gmail/v1/users/me/messages/{message_id}", params={"format": "full"})
        payload = data.get("payload", {})
        headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}

        def extract(part):
            if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                return base64.urlsafe_b64decode(part["body"]["data"] + "===").decode(
                    "utf-8", errors="replace"
                )
            return "\n".join(extract(p) for p in part.get("parts", []))

        return {
            "provider_id": data["id"],
            "thread_id": data["threadId"],
            "sender": headers.get("from", "Unknown"),
            "subject": headers.get("subject", "(No subject)"),
            "body": (extract(payload) or data.get("snippet", ""))[:60000],
            "direction": "sent" if "SENT" in data.get("labelIds", []) else "received",
            "received_at": now().fromtimestamp(int(data["internalDate"]) / 1000, tz=now().tzinfo),
        }

    def events(self):
        result, page = [], None
        while True:
            params = {
                "timeMin": now().isoformat(),
                "timeMax": (now() + timedelta(days=30)).isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": 250,
            }
            if page:
                params["pageToken"] = page
            data = self.call("calendar/v3/calendars/primary/events", params=params)
            result.extend(data.get("items", []))
            page = data.get("nextPageToken")
            if not page:
                return result

    def create_event(self, event):
        # Provider event ID makes approval retries idempotent.
        try:
            return self.call("calendar/v3/calendars/primary/events", "POST", json=event)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                return self.call("calendar/v3/calendars/primary/events/" + event["id"])
            raise


def whatsapp(number, body, kind):
    cfg = settings()
    template = cfg.twilio_daily_template_sid if kind == "daily" else cfg.twilio_alert_template_sid
    if not all([cfg.twilio_account_sid, cfg.twilio_auth_token, cfg.twilio_whatsapp_from, template]):
        raise ValueError("Twilio credentials and approved content templates are required")
    import json

    # Do not automatically retry ambiguous message submissions: Twilio may have accepted them.
    with httpx.Client(timeout=30) as client:
        response = client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Messages.json",
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
            data={
                "From": cfg.twilio_whatsapp_from,
                "To": "whatsapp:" + number,
                "ContentSid": template,
                "ContentVariables": json.dumps({"1": body[:1500]}),
            },
        )
        response.raise_for_status()
        return response.json()["sid"]
