import { useRef, useState } from "react";
import { ArrowUpRight, Clipboard, FileText, RefreshCw } from "lucide-react";
import { api, type CalendarData, type Dashboard, type User } from "./api";
import {
  buildWhatsAppDigest,
  digestHours,
  whatsappDraftUrl,
} from "./whatsappDigest";

export default function WhatsAppDigest({ user }: { user: User }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const preview = useRef<HTMLTextAreaElement>(null);
  const number = user.preferences.whatsapp_number;
  const chat = whatsappDraftUrl(number);
  const prefilled = draft?.trim()
    ? whatsappDraftUrl(number, draft.trim())
    : null;

  async function generate() {
    setLoading(true);
    setNotice("");
    try {
      const [dashboard, calendar, identity] = await Promise.allSettled([
        api<Dashboard>("/dashboard"),
        api<CalendarData>("/calendar"),
        api<User>("/me"),
      ]);
      if (
        dashboard.status !== "fulfilled" ||
        identity.status !== "fulfilled" ||
        identity.value.id !== user.id
      ) {
        throw new Error("Unable to load your workspace.");
      }
      setDraft(
        buildWhatsAppDigest(
          dashboard.value,
          calendar.status === "fulfilled" ? calendar.value : null,
          identity.value.preferences.timezone,
          identity.value.synced_at,
        ),
      );
      setNotice(
        calendar.status === "fulfilled"
          ? ""
          : "Calendar could not be loaded; the digest labels it unavailable.",
      );
    } catch {
      setNotice(
        "Couldn't generate your digest. Please try again. Any existing draft is preserved.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function copy() {
    if (!draft?.trim()) return;
    try {
      await navigator.clipboard.writeText(draft);
      setNotice(
        "Digest copied. Paste into your WhatsApp chat and review before sending.",
      );
    } catch {
      preview.current?.focus();
      preview.current?.select();
      setNotice(
        "Text selected. Press Ctrl+C (or use your device's Copy command).",
      );
    }
  }

  return (
    <section className="panel whatsapp-digest">
      <div className="section-heading">
        <div>
          <FileText size={18} />
          <h2>Manual WhatsApp digest</h2>
        </div>
        <span className="badge green">No Twilio usage</span>
      </div>
      <div className="digest-content">
        <p className="footnote">
          Combine your most critical email, important messages, pending tasks
          and upcoming events into one report. Suggested manual check-ins:{" "}
          {digestHours(user.preferences.daily_hour)} (
          {user.preferences.timezone}). Nothing is sent automatically.
        </p>
        <button
          className="secondary"
          disabled={loading}
          onClick={() => void generate()}
        >
          <RefreshCw size={15} className={loading ? "spin" : ""} />
          {loading
            ? "Preparing digest…"
            : draft !== null
              ? "Refresh digest"
              : "Generate 12-hour digest"}
        </button>
        {draft !== null && (
          <>
            <label className="digest-label" htmlFor="whatsapp-digest-preview">
              Review or edit your message
            </label>
            <textarea
              id="whatsapp-digest-preview"
              className="digest-preview"
              ref={preview}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={14}
            />
            <div className="digest-actions">
              <button
                className="secondary"
                disabled={!draft.trim()}
                onClick={() => void copy()}
              >
                <Clipboard size={15} /> Copy digest
              </button>
              {!user.demo && chat && (
                <a
                  className="secondary digest-link"
                  href={chat}
                  target="_blank"
                  rel="noopener noreferrer"
                  referrerPolicy="no-referrer"
                >
                  Open WhatsApp chat <ArrowUpRight size={15} />
                </a>
              )}
              {!user.demo && prefilled && (
                <button
                  className="primary"
                  onClick={() =>
                    window.open(prefilled, "_blank", "noopener,noreferrer")
                  }
                >
                  Share digest on WhatsApp <ArrowUpRight size={15} />
                </button>
              )}
            </div>
            {user.demo ? (
              <p className="footnote">
                Demo uses sample data. You can copy the draft; no WhatsApp chat
                is opened.
              </p>
            ) : !chat ? (
              <p className="footnote">
                Save your own WhatsApp number in Settings to open its chat, or
                copy the draft and select a recipient manually.
              </p>
            ) : draft.trim() && !prefilled ? (
              <p className="footnote">
                This message is too long for a reliable prefilled link. Copy it,
                open your saved WhatsApp chat ({number}), paste and send.
              </p>
            ) : (
              <p className="footnote">
                Sharing opens a draft for your saved number ({number}). The
                prefilled link contains your digest; for sensitive information,
                copy it and open the chat separately. You must press Send
                yourself.
              </p>
            )}
          </>
        )}
        {notice && (
          <p className="footnote" role="status">
            {notice}
          </p>
        )}
      </div>
    </section>
  );
}
