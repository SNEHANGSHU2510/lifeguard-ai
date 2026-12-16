import type { CalendarData, Dashboard, Email } from "./api";

const HOUR = 60 * 60 * 1000;
const MAX_DRAFT_URL = 2000;

function snippet(value: string | null | undefined, max: number) {
  const text = (value || "")
    .replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const chars = Array.from(text);
  return chars.length > max ? chars.slice(0, max - 1).join("") + "…" : text;
}

function formatDate(value: string | Date, timezone: string) {
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: timezone,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function score(email: Email) {
  const value = email.analysis?.score;
  return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
}

function rankedEmails(emails: Email[]) {
  return [...emails].sort(
    (a, b) =>
      score(b) - score(a) ||
      Date.parse(b.received_at) - Date.parse(a.received_at),
  );
}

function remaining(count: number, shown: number) {
  return count > shown
    ? ["+" + (count - shown) + " more in LifeGuard AI."]
    : [];
}

export function digestHours(hour: number) {
  const hours = [hour, (hour + 12) % 24].sort((a, b) => a - b);
  return hours.map((h) => String(h).padStart(2, "0") + ":00").join(" and ");
}

export function buildWhatsAppDigest(
  data: Dashboard,
  calendar: CalendarData | null,
  timezone: string,
  syncedAt: string | null,
  at = new Date(),
) {
  const end = at.getTime();
  const start = end - 12 * HOUR;
  const incoming = data.emails.filter(
    (e) => e.direction === "received" && Date.parse(e.received_at) <= end,
  );
  const recent = rankedEmails(
    incoming.filter((e) => Date.parse(e.received_at) >= start),
  );
  const critical = recent.filter((e) => score(e) >= 85);
  const high = recent.filter((e) => score(e) >= 65 && score(e) < 85);
  // If none arrived recently, highlight the highest critical message already synced,
  // explicitly labeling it older. Do not claim it is new, unread or unresolved.
  const top =
    critical[0] ||
    rankedEmails(incoming.filter((e) => score(e) >= 85))[0] ||
    high[0];
  const other = recent.filter((e) => e.id !== top?.id && score(e) >= 65);
  const pending = data.items
    .filter((item) => item.status !== "completed")
    .sort(
      (a, b) =>
        (a.deadline ? Date.parse(a.deadline) : Infinity) -
          (b.deadline ? Date.parse(b.deadline) : Infinity) ||
        a.title.localeCompare(b.title),
    );
  const overdue = pending.filter(
    (item) => item.deadline && Date.parse(item.deadline) < end,
  );
  const dueSoon = pending.filter((item) => {
    const due = item.deadline ? Date.parse(item.deadline) : Infinity;
    return due >= end && due <= end + 24 * HOUR;
  });
  const lines = [
    "LifeGuard AI | 12-hour digest",
    formatDate(at, timezone) + " (" + timezone + ")",
    syncedAt
      ? "Mailbox last synced: " + formatDate(syncedAt, timezone)
      : "Mailbox sync time unavailable.",
    "",
    "INBOX (last 12 hours)",
    recent.length +
      " received | " +
      critical.length +
      " critical | " +
      high.length +
      " high priority | " +
      (recent.length - critical.length - high.length) +
      " other",
    "",
    top
      ? score(top) >= 85
        ? "MOST CRITICAL EMAIL"
        : "TOP HIGH-PRIORITY EMAIL"
      : "PRIORITY EMAIL",
  ];
  if (top) {
    lines.push(
      snippet(top.subject, 125) || "(No subject)",
      "From: " + (snippet(top.sender, 100) || "Unknown sender"),
      "Score: " +
        score(top) +
        "/100 | " +
        formatDate(top.received_at, timezone),
    );
    if (Date.parse(top.received_at) < start)
      lines.push("Older synced email (outside this 12-hour window).");
    if (top.analysis?.summary)
      lines.push("Summary: " + snippet(top.analysis.summary, 250));
  } else {
    lines.push(
      "No critical synced email or high-priority email in the last 12 hours.",
    );
  }
  lines.push("", "OTHER IMPORTANT EMAILS");
  if (!other.length) lines.push("None in the last 12 hours.");
  for (const email of other.slice(0, 3)) {
    lines.push(
      "- [" +
        score(email) +
        "] " +
        (snippet(email.subject, 110) || "(No subject)"),
    );
  }
  lines.push(...remaining(other.length, 3), "", "TASKS & DEADLINES");
  lines.push(
    pending.length +
      " pending | " +
      overdue.length +
      " overdue | " +
      dueSoon.length +
      " due within 24h",
  );
  for (const task of pending.slice(0, 6)) {
    const due = task.deadline ? Date.parse(task.deadline) : Infinity;
    const label = due < end ? "OVERDUE: " : "";
    lines.push(
      "- " +
        label +
        snippet(task.title, 120) +
        (task.deadline
          ? " — " + formatDate(task.deadline, timezone)
          : " — no deadline"),
    );
  }
  if (!pending.length) lines.push("No pending tasks.");
  lines.push(
    ...remaining(pending.length, 6),
    "",
    "UPCOMING CALENDAR (next 24 hours)",
  );
  if (calendar === null) {
    lines.push("Calendar unavailable; check LifeGuard Calendar separately.");
  } else {
    const events = calendar.events
      .flatMap((event) => {
        if (event.status === "cancelled" || !event.start || !event.end)
          return [];
        const startTime = event.start.dateTime
          ? Date.parse(event.start.dateTime)
          : event.start.date
            ? Date.parse(event.start.date + "T00:00:00Z")
            : NaN;
        const endTime = event.end.dateTime
          ? Date.parse(event.end.dateTime)
          : event.end.date
            ? Date.parse(event.end.date + "T00:00:00Z")
            : startTime;
        // All-day dates are calendar dates, not UTC instants. Compare the local
        // date range and use the original date for display.
        const localDay = (ms: number) =>
          new Intl.DateTimeFormat("en-CA", {
            timeZone: timezone,
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
          }).format(new Date(ms));
        const included = event.start.date
          ? event.start.date <= localDay(end + 24 * HOUR) &&
            (event.end.date
              ? event.end.date > localDay(end)
              : event.start.date >= localDay(end))
          : Number.isFinite(startTime) &&
            endTime >= end &&
            startTime <= end + 24 * HOUR;
        if (!included) return [];
        return [
          {
            time: startTime,
            label: event.start.date
              ? event.start.date + " (all day)"
              : formatDate(event.start.dateTime!, timezone),
            summary: snippet(event.summary, 105) || "Untitled event",
          },
        ];
      })
      .sort((a, b) => a.time - b.time);
    for (const event of events.slice(0, 4))
      lines.push("- " + event.label + " — " + event.summary);
    if (!events.length) lines.push("No upcoming events in this window.");
    lines.push(...remaining(events.length, 4));
  }
  lines.push("", "Open LifeGuard AI for full details. Review before sharing.");
  return lines.join("\n");
}

export function whatsappDraftUrl(number: string, text?: string): string | null {
  if (!/^\+[1-9]\d{7,14}$/.test(number)) return null;
  const base = "https://wa.me/" + number.slice(1);
  if (!text) return base;
  const url =
    base +
    "?text=" +
    encodeURIComponent(text.replace(/[\uD800-\uDFFF]/gu, "\uFFFD"));
  return url.length <= MAX_DRAFT_URL ? url : null;
}
