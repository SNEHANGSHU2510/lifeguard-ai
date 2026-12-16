import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(
  new URL("../src/whatsappDigest.ts", import.meta.url),
  "utf8",
);
const output = ts.transpileModule(source, {
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ESNext,
  },
}).outputText;
const { buildWhatsAppDigest, digestHours, whatsappDraftUrl } = await import(
  "data:text/javascript;base64," + Buffer.from(output).toString("base64")
);

const at = new Date("2026-12-17T12:00:00+05:30");
const zone = "Asia/Kolkata";
const email = (id, subject, score, received_at, direction = "received") => ({
  id,
  subject,
  received_at,
  direction,
  sender: "Example Sender",
  analysis: { score, summary: "Summary " + subject },
  body: "do not include full raw bodies",
});
const item = (title, deadline, status = "pending") => ({
  title,
  deadline,
  status,
});
const dashboard = {
  emails: [
    email("1", "Less critical", 90, "2026-12-17T05:00:00+05:30"),
    email("2", "Most urgent", 99, "2026-12-17T04:30:00+05:30"),
    email("3", "Important", 70, "2026-12-17T06:00:00+05:30"),
    email("4", "Old notice", 99, "2026-12-15T00:00:00+05:30"),
    email("5", "Sent message", 100, "2026-12-17T06:00:00+05:30", "sent"),
    email("6", "Document", 100, "2026-12-17T06:00:00+05:30", "document"),
    email("7", "Future event", 100, "2026-12-17T15:00:00+05:30"),
  ],
  items: [
    item("Finished task", "2026-12-16T12:00:00+05:30", "completed"),
    item("Later task", null),
    item("Next task", "2026-12-17T20:00:00+05:30"),
    item("Overdue task", "2026-12-17T11:00:00+05:30"),
  ],
};
const calendar = {
  events: [
    {
      summary: "Project review",
      start: { dateTime: "2026-12-17T16:00:00+05:30" },
      end: { dateTime: "2026-12-17T17:00:00+05:30" },
    },
    {
      summary: "Cancelled event",
      status: "cancelled",
      start: { dateTime: "2026-12-17T16:00:00+05:30" },
      end: { dateTime: "2026-12-17T17:00:00+05:30" },
    },
    {
      summary: "Holiday tomorrow",
      start: { date: "2026-12-18" },
      end: { date: "2026-12-19" },
    },
    {
      summary: "Yesterday all day",
      start: { date: "2026-12-16" },
      end: { date: "2026-12-17" },
    },
    {
      summary: "Far away event",
      start: { date: "2026-12-20" },
      end: { date: "2026-12-21" },
    },
  ],
};
test("digest prioritizes recent critical email, actionable tasks and next-day calendar", () => {
  const digest = buildWhatsAppDigest(
    dashboard,
    calendar,
    zone,
    at.toISOString(),
    at,
  );
  assert.match(digest, /3 received \| 2 critical \| 1 high priority/);
  assert.match(digest, /MOST CRITICAL EMAIL\nMost urgent/);
  assert.match(digest, /\[90\] Less critical/);
  assert.match(digest, /\[70\] Important/);
  assert.match(digest, /3 pending \| 1 overdue \| 1 due within 24h/);
  assert(digest.indexOf("Overdue task") < digest.indexOf("Next task"));
  assert(digest.indexOf("Next task") < digest.indexOf("Later task"));
  assert.match(digest, /Project review/);
  assert.match(digest, /Holiday tomorrow/);
  for (const excluded of [
    "Old notice",
    "Sent message",
    "Document",
    "Future event",
    "Finished task",
    "Cancelled event",
    "Yesterday all day",
    "Far away event",
    "do not include full raw bodies",
  ]) {
    assert(!digest.includes(excluded), excluded);
  }
});
test("older critical email is labelled, unavailable calendar and sync time are explicit", () => {
  const digest = buildWhatsAppDigest(
    { emails: [dashboard.emails[3]], items: [] },
    null,
    zone,
    null,
    at,
  );
  assert.match(digest, /0 received \| 0 critical/);
  assert.match(digest, /Older synced email/);
  assert.match(digest, /Calendar unavailable/);
  assert.match(digest, /Mailbox sync time unavailable/);
  assert.match(digest, /No pending tasks/);
});
test("bounded sections report omitted items without falsely claiming all details", () => {
  const items = Array.from({ length: 9 }, (_, n) => item("Task " + n, null));
  const digest = buildWhatsAppDigest(
    { emails: [], items },
    { events: [] },
    zone,
    null,
    at,
  );
  assert.match(digest, /9 pending/);
  assert.match(digest, /\+3 more in LifeGuard AI/);
  assert.match(digest, /No upcoming events/);
});
test("WhatsApp opens only a valid saved number and safely encodes a short draft", () => {
  const number = "+919876543210";
  assert.equal(whatsappDraftUrl(number), "https://wa.me/919876543210");
  const draft = "Priority: A&B? #1\nNext line 😃";
  const url = new URL(whatsappDraftUrl(number, draft));
  assert.equal(url.origin, "https://wa.me");
  assert.equal(url.searchParams.get("text"), draft);
  assert.equal(whatsappDraftUrl("https://evil.example", "test"), null);
  assert.equal(whatsappDraftUrl(number, "x".repeat(2500)), null);
  assert.equal(
    new URL(whatsappDraftUrl(number, "\ud800")).searchParams.get("text"),
    "\ufffd",
  );
  assert.equal(digestHours(8), "08:00 and 20:00");
  assert.equal(digestHours(23), "11:00 and 23:00");
});
