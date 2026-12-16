export type Preferences = {
  timezone: string;
  daily_hour: number;
  telegram_enabled: boolean;
  whatsapp_enabled: boolean;
  whatsapp_trial_reminders_enabled?: boolean;
  whatsapp_number: string;
  critical_alerts: boolean;
  deadline_reminders: boolean;
};
export type SyncStatus = {
  synced_at: string | null;
  error: string | null;
  email_count: number;
  progress: {
    status: string;
    stage: string;
    processed: number;
    total: number;
    remaining: number;
    fetched?: number;
  };
};
export type User = {
  id: string;
  name: string;
  email: string;
  demo: boolean;
  preferences: Preferences;
  synced_at: string | null;
  sync_error: string | null;
  integrations: Record<string, string>;
  telegram_setup: {
    configured: boolean;
    linked: boolean;
    pending: boolean;
    missing: string[];
    mode: "demo" | "live";
  };
  whatsapp_setup: {
    mode: "demo" | "trial" | "sandbox" | "production";
    configured: boolean;
    missing: string[];
    sender: string | null;
  };
};
export type Email = {
  id: string;
  subject: string;
  sender: string;
  direction: string;
  received_at: string;
  feedback: number | null;
  analysis: {
    score: number;
    base_score: number;
    category: string;
    summary: string;
    reason: string;
    promotional: boolean;
  };
};
export type Item = {
  id: string;
  kind: string;
  title: string;
  owner: string;
  deadline: string | null;
  status: string;
  risk: string;
  evidence: string;
  confidence: number;
  history: Record<string, unknown>[];
  source_id: string;
  calendar_id: string | null;
};
export type Notice = {
  id: string;
  channel: "telegram" | "whatsapp";
  kind: string;
  body: string;
  status: string;
  created_at: string;
  attempts: number;
  error_code: string | null;
  error_hint: string | null;
  status_checked_at: string | null;
};
export type Dashboard = {
  emails: Email[];
  items: Item[];
  plan: { id: string; title: string; reason: string }[];
  plan_source: string;
  notifications: Notice[];
  stats: Record<string, number>;
  activity: { day: string; emails: number }[];
};
export type CalendarData = {
  events: {
    id: string;
    summary: string;
    status?: string;
    start: { dateTime?: string; date?: string };
    end: { dateTime?: string; date?: string };
  }[];
  conflicts: { first: string; second: string }[];
  demo: boolean;
};
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch("/api" + path, {
    method,
    credentials: "include",
    headers:
      body instanceof FormData
        ? {}
        : body
          ? { "Content-Type": "application/json" }
          : {},
    body:
      body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(
      response.status,
      typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status}). Check your input and try again.`,
    );
  }
  return response.json();
}
