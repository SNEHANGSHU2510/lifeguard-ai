import {
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Activity,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Bell,
  CalendarDays,
  Check,
  CheckCheck,
  ChevronRight,
  CircleCheck,
  Clock3,
  FileText,
  Inbox,
  LayoutDashboard,
  Link2,
  ListTodo,
  LoaderCircle,
  LogOut,
  Menu,
  Moon,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Sun,
  Upload,
  X,
} from "lucide-react";
import HeroLogin, { Copyright } from "./HeroLogin";
import WhatsAppDigest from "./ManualWhatsAppDigest";
import { digestHours } from "./whatsappDigest";
const ActivityChart = lazy(() => import("./ActivityChart"));
import {
  api,
  ApiError,
  type CalendarData,
  type Dashboard,
  type Email,
  type Item,
  type Preferences,
  type User,
  type SyncStatus,
} from "./api";

const nav = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Intelligent inbox", icon: Inbox },
  { name: "Responsibilities", icon: ListTodo },
  { name: "PromiseKeeper", icon: Link2 },
  { name: "Calendar", icon: CalendarDays },
  { name: "Documents", icon: FileText },
  { name: "Notifications", icon: Bell },
  { name: "Analytics", icon: Activity },
];
function Badge({
  children,
  tone = "muted",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <CircleCheck size={30} />
      <p>{children}</p>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null),
    [data, setData] = useState<Dashboard | null>(null),
    [page, setPage] = useState("Overview");
  const [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState(""),
    [error, setError] = useState("");
  const [query, setQuery] = useState(""),
    [category, setCategory] = useState("All"),
    [selected, setSelected] = useState<Email | null>(null),
    [body, setBody] = useState(""),
    [detail, setDetail] = useState<Item | null>(null);
  const [calendar, setCalendar] = useState<CalendarData | null>(null),
    [prefs, setPrefs] = useState<Preferences | null>(null),
    [draft, setDraft] = useState(""),
    [approval, setApproval] = useState<Item | null>(null);
  const [dark, setDark] = useState(
      () => document.documentElement.dataset.theme === "dark",
    ),
    [mobile, setMobile] = useState(false),
    [demo, setDemo] = useState(false),
    [feedback, setFeedback] = useState(50);
  const upload = useRef<HTMLInputElement>(null);
  const [telegramLink, setTelegramLink] = useState<string | null>(null);
  useEffect(() => {
    setTelegramLink(null);
  }, [user?.id]);
  const [missingConfig, setMissingConfig] = useState<string[]>([]);
  const [startupIssue, setStartupIssue] = useState<{
    title: string;
    detail: string;
    migration?: boolean;
    signIn?: boolean;
  } | null>(null);
  const [syncStatus, setSyncStatus] = useState<SyncStatus | null>(null);
  const [syncStarting, setSyncStarting] = useState(false);
  const syncActive =
    syncStarting ||
    ["queued", "running"].includes(syncStatus?.progress.status || "");
  const refreshContext = useRef({ page, busy });
  refreshContext.current = { page, busy };
  const zone = user?.preferences.timezone || "Asia/Kolkata";
  const date = (
    value: string | null,
    options: Intl.DateTimeFormatOptions = {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    },
  ) =>
    value
      ? new Date(value).toLocaleString("en-US", { ...options, timeZone: zone })
      : "No deadline";
  async function refresh() {
    const [u, d] = await Promise.all([
      api<User>("/me"),
      api<Dashboard>("/dashboard"),
    ]);
    setUser(u);
    setPrefs(u.preferences);
    setData(d);
  }
  useEffect(() => {
    let active = true;
    const returnedFromGoogle = window.location.hash === "#signed-in";
    async function openWorkspace() {
      try {
        const health = await api<{
          demo: boolean;
          status?: string;
          missing?: string[];
          detail?: string;
        }>("/health");
        if (!active) return;
        setDemo(health.demo);
        setMissingConfig(health.missing || []);
        if (health.missing?.length) return;
        if (health.status && health.status !== "ok") {
          setStartupIssue({
            title:
              health.status === "database_migration_required"
                ? "Database update required"
                : "LifeGuard setup needs attention",
            detail:
              health.detail ||
              "Check your backend configuration, then restart LifeGuard.",
            migration: health.status === "database_migration_required",
          });
          return;
        }
        let account: User;
        try {
          account = await api<User>("/me");
        } catch (e) {
          if (e instanceof ApiError && e.status === 401) {
            if (active && returnedFromGoogle) {
              setStartupIssue({
                title: "Your Google sign-in session could not be opened",
                detail:
                  "Use the same hostname for your frontend and OAuth callback. For local development, open http://localhost:5173, allow cookies, and check FRONTEND_URL, PUBLIC_API_URL and COOKIE_SECURE in your local .env file.",
                signIn: true,
              });
            }
            return;
          }
          throw e;
        }
        const dashboard = await api<Dashboard>("/dashboard");
        if (!active) return;
        setUser(account);
        setPrefs(account.preferences);
        setData(dashboard);
        if (returnedFromGoogle) {
          window.history.replaceState(
            null,
            "",
            window.location.pathname + window.location.search,
          );
        }
      } catch (e) {
        if (!active) return;
        setStartupIssue({
          title: "Unable to load your workspace",
          detail:
            e instanceof ApiError
              ? e.message
              : "The backend did not return a valid response. Check that it is running and inspect the backend error log.",
        });
      } finally {
        if (active) setLoading(false);
      }
    }
    void openWorkspace();
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!user?.id) return;
    let stopped = false;
    let inFlight = false;
    const timer = window.setInterval(
      async () => {
        if (inFlight || refreshContext.current.busy) return;
        inFlight = true;
        try {
          const [updatedUser, updatedData, updatedCalendar] = await Promise.all(
            [
              api<User>("/me"),
              api<Dashboard>("/dashboard"),
              refreshContext.current.page === "Calendar"
                ? api<CalendarData>("/calendar")
                : Promise.resolve(null),
            ],
          );
          if (stopped || refreshContext.current.busy) return;
          setUser(updatedUser);
          setData(updatedData);
          if (updatedCalendar && refreshContext.current.page === "Calendar")
            setCalendar(updatedCalendar);
          // Preserve unsaved settings, drafts, filters and open dialogs.
        } catch {
          if (!stopped)
            setError(
              "Automatic refresh failed. Your current view is preserved; retrying in five minutes.",
            );
        } finally {
          inFlight = false;
        }
      },
      5 * 60 * 1000,
    );
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [user?.id]);
  useEffect(() => {
    if (!user?.id) return;
    let stopped = false;
    let inFlight = false;
    let previous = "";
    const checkSync = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const status = await api<SyncStatus>("/sync/status");
        if (!stopped) setSyncStatus(status);
        const signature = JSON.stringify(status);
        if (signature !== previous) {
          const [updatedUser, updatedData] = await Promise.all([
            api<User>("/me"),
            api<Dashboard>("/dashboard"),
          ]);
          if (!stopped && !refreshContext.current.busy) {
            setUser(updatedUser);
            setData(updatedData);
            previous = signature;
          }
        }
      } catch {
        // A transient status failure is retried; keep the current view intact.
      } finally {
        inFlight = false;
      }
    };
    void checkSync();
    const timer = window.setInterval(checkSync, 3000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [user?.id]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", dark ? "#101113" : "#f5f5f7");
  }, [dark]);
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const followSystem = () => {
      try {
        if (!localStorage.getItem("lg-theme")) setDark(media.matches);
      } catch {
        setDark(media.matches);
      }
    };
    media.addEventListener("change", followSystem);
    return () => media.removeEventListener("change", followSystem);
  }, []);
  function toggleTheme() {
    const next = !dark;
    setDark(next);
    try {
      localStorage.setItem("lg-theme", next ? "dark" : "light");
    } catch {
      /* Theme still works when storage is unavailable. */
    }
  }
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(""), 5000);
    return () => clearTimeout(timer);
  }, [message]);
  useEffect(() => {
    if (page === "Calendar" && user) {
      setCalendar(null);
      api<CalendarData>("/calendar")
        .then(setCalendar)
        .catch((e) => setError(e.message));
    }
  }, [page, user?.id]);
  async function act(fn: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await refresh();
      if (page === "Calendar")
        setCalendar(await api<CalendarData>("/calendar"));
      setMessage(success);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function syncInbox() {
    setSyncStarting(true);
    setError("");
    try {
      await api("/sync", "POST");
      setSyncStatus(await api<SyncStatus>("/sync/status"));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncStarting(false);
    }
  }
  function go(name: string) {
    setPage(name);
    setMobile(false);
    setQuery("");
  }
  async function openEmail(email: Email) {
    setSelected(email);
    setFeedback(email.feedback ?? email.analysis.score);
    setBody("Loading original message…");
    try {
      setBody((await api<{ body: string }>("/emails/" + email.id)).body);
    } catch (e) {
      setBody((e as Error).message);
    }
  }
  async function uploadFile(file: File) {
    const form = new FormData();
    form.append("file", file);
    await act(
      () => api("/documents", "POST", form),
      "Document analyzed. Extracted actions are in your trackers.",
    );
  }
  const pending = data?.items.filter((i) => i.status !== "completed") || [];
  const filtered =
    data?.emails.filter(
      (e) =>
        (category === "All" || e.analysis.category === category) &&
        `${e.subject} ${e.sender} ${e.analysis.summary}`
          .toLowerCase()
          .includes(query.toLowerCase()),
    ) || [];
  const categories = [
    "All",
    "Critical",
    "High",
    "Moderate",
    "Low",
    "Negligible",
  ];

  if (loading)
    return (
      <div className="startup">
        <img
          className="lifeguard-mark"
          src="/brand/lifeguard-3d.png"
          alt=""
          width="64"
          height="64"
        />
        <h2>LifeGuard AI</h2>
        <LoaderCircle className="spin" />
      </div>
    );
  if (missingConfig.length)
    return (
      <div className="login">
        <button
          className="icon-button login-theme"
          aria-label="Toggle dark mode"
          aria-pressed={dark}
          title={dark ? "Switch to day mode" : "Switch to night mode"}
          onClick={toggleTheme}
        >
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
        <div className="login-card">
          <div className="brand-symbol">
            <img
              className="lifeguard-mark"
              src="/brand/lifeguard-3d.png"
              alt=""
              width="64"
              height="64"
            />
          </div>
          <Badge tone="green">LIVE MODE</Badge>
          <h1>Connect your services.</h1>
          <p>
            LifeGuard is set to use real accounts. No sample data is loaded.
          </p>
          <p className="muted">
            Add these settings to the local .env file, then restart the backend:
          </p>
          <ul>
            {missingConfig.map((key) => (
              <li key={key}>
                <code>{key}</code>
              </li>
            ))}
          </ul>
          <p className="footnote">
            Google redirect URI: http://localhost:8000/api/auth/callback. Follow
            the live setup steps in README.md. Keep credentials out of chat and
            GitHub.
          </p>
          <button className="primary" onClick={() => window.location.reload()}>
            Check setup again
          </button>
        </div>
      </div>
    );

  if (startupIssue)
    return (
      <div className="login">
        <div className="login-card" role="alert">
          <div className="brand-symbol">
            <img
              className="lifeguard-mark"
              src="/brand/lifeguard-3d.png"
              alt=""
              width="64"
              height="64"
            />
          </div>
          <h1>{startupIssue.title}</h1>
          <p>{startupIssue.detail}</p>
          {startupIssue.migration && (
            <>
              <p className="muted">
                After backing up your database, run from the project folder in
                PowerShell:
              </p>
              <p>
                <code>cd backend</code>
              </p>
              <p>
                <code>
                  {String.raw` .\.venv\Scripts\python.exe -m alembic upgrade head`.trim()}
                </code>
              </p>
              <p>Restart the backend after the migration completes.</p>
            </>
          )}
          <button className="primary" onClick={() => window.location.reload()}>
            Retry opening LifeGuard
          </button>
          {startupIssue.signIn && (
            <button
              className="primary"
              onClick={() => window.location.assign("/api/auth/google")}
            >
              Sign in again
            </button>
          )}
          <p className="footnote">
            Your existing data is not reset. If this continues, check the
            backend logs without sharing credentials.
          </p>
        </div>
      </div>
    );

  if (!user || !data)
    return (
      <HeroLogin
        dark={dark}
        toggleTheme={toggleTheme}
        busy={busy}
        demo={demo}
        error={error}
        onSignIn={() =>
          demo
            ? void act(
                () => api("/auth/demo", "POST"),
                "Your demo workspace is ready.",
              )
            : window.location.assign("/api/auth/google")
        }
      />
    );

  const title =
    page === "Overview"
      ? "A little clarity for your day."
      : page === "Intelligent inbox"
        ? "Your inbox, with perspective."
        : page === "Responsibilities"
          ? "Every next step, in one place."
          : page === "PromiseKeeper"
            ? "Good intentions. Kept promises."
            : page === "Calendar"
              ? "Make room for what matters."
              : page === "Documents"
                ? "Turn pages into next steps."
                : page === "Notifications"
                  ? "The right nudge, at the right time."
                  : page === "Analytics"
                    ? "See the bigger picture."
                    : "Make LifeGuard your own.";
  const emailList = (emails: Email[], compact = false) => (
    <div className="email-list">
      {emails.length ? (
        emails.map((email) => (
          <button
            className="email-row"
            key={email.id}
            onClick={() => openEmail(email)}
          >
            <span
              className={
                "sender-avatar " + (email.analysis.score >= 85 ? "warm" : "")
              }
            >
              {email.sender
                .replace(/[^a-zA-Z]/g, "")
                .slice(0, 2)
                .toUpperCase()}
            </span>
            <span className="email-main">
              <span className="email-sender">
                {email.sender.split("<")[0]}
                {email.direction === "sent" && <ArrowUpRight size={12} />}
              </span>
              <strong>{email.subject}</strong>
              {!compact && (
                <span className="email-summary">{email.analysis.summary}</span>
              )}
            </span>
            <span className="email-meta">
              <span
                className={"score " + email.analysis.category.toLowerCase()}
              >
                {email.analysis.score}
                <span>/100</span>
              </span>
              <small>
                {date(email.received_at, { month: "short", day: "numeric" })}
              </small>
            </span>
            <ChevronRight size={15} />
          </button>
        ))
      ) : (
        <Empty>No emails match this view.</Empty>
      )}
    </div>
  );
  const itemCard = (item: Item) => (
    <div
      className={"task-card " + (item.status === "completed" ? "done" : "")}
      key={item.id}
    >
      <button
        className="check-button"
        aria-label={
          item.status === "completed"
            ? "Reopen " + item.title
            : "Complete " + item.title
        }
        disabled={busy}
        onClick={() =>
          act(
            () =>
              api("/items/" + item.id, "PATCH", {
                status: item.status === "completed" ? "pending" : "completed",
              }),
            "Responsibility updated.",
          )
        }
      >
        {item.status === "completed" && <Check size={14} />}
      </button>
      <button className="task-main" onClick={() => setDetail(item)}>
        <strong>{item.title}</strong>
        <span>
          {item.kind === "commitment" ? (
            <Link2 size={12} />
          ) : (
            <Inbox size={12} />
          )}{" "}
          {item.owner} <span className="dot">·</span>{" "}
          {date(item.deadline, { month: "short", day: "numeric" })}
        </span>
      </button>
      <Badge
        tone={
          item.risk === "overdue"
            ? "red"
            : item.status === "needs_confirmation"
              ? "amber"
              : item.status === "completed"
                ? "green"
                : "muted"
        }
      >
        {item.status === "needs_confirmation"
          ? "Confirm completion"
          : item.status === "completed"
            ? "Completed"
            : item.risk === "overdue"
              ? "Overdue"
              : item.risk === "high"
                ? "Due soon"
                : "On track"}
      </Badge>
      <button
        className="icon-button"
        aria-label={"Details for " + item.title}
        onClick={() => setDetail(item)}
      >
        <MoreHorizontal size={18} />
      </button>
    </div>
  );
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (mobile ? "open" : "")}>
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            go("Overview");
          }}
        >
          <span className="brand-symbol">
            <img
              className="lifeguard-mark"
              src="/brand/lifeguard-3d.png"
              alt=""
              width="64"
              height="64"
            />
          </span>
          <span>
            LifeGuard<span className="brand-ai"> AI</span>
            <small>YOUR PERSONAL INTELLIGENCE</small>
          </span>
        </a>
        <div className="workspace">
          <span className="workspace-avatar">A</span>
          <span>
            Personal workspace
            <small>{user.demo ? "Demo account" : "Google connected"}</small>
          </span>
          <Badge>PRO</Badge>
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {nav.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={page === name ? "active" : ""}
              onClick={() => go(name)}
            >
              <Icon size={18} />
              {name}
              {name === "Intelligent inbox" && (
                <span className="nav-count">{data.stats.emails}</span>
              )}
              {name === "PromiseKeeper" && <span className="new-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="guardian">
            <span className="guardian-icon">
              <ShieldCheck size={20} />
            </span>
            <strong>
              {user.demo ? "Your demo is ready" : "Your priorities, protected"}
            </strong>
            <p>
              {user.demo
                ? "Explore with sample data. No emails or messages are sent."
                : "LifeGuard checks your inbox in the background."}
            </p>
            <span>
              <i />
              {user.demo ? "DEMO MODE" : "MONITORING ENABLED"}
            </span>
          </div>
          <button
            className={"settings-link " + (page === "Settings" ? "active" : "")}
            onClick={() => go("Settings")}
          >
            <Settings2 size={18} />
            Settings & integrations
          </button>
          <div className="profile">
            <span className="profile-avatar">
              {user.name
                .split(" ")
                .map((n) => n[0])
                .slice(0, 2)
                .join("")}
            </span>
            <span>
              <strong>{user.name}</strong>
              <small>{user.email}</small>
            </span>
            <button
              className="icon-button"
              title="Sign out"
              onClick={async () => {
                try {
                  await api("/auth/logout", "POST");
                  setUser(null);
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
      {mobile && <div className="scrim" onClick={() => setMobile(false)} />}
      <main>
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="icon-button mobile-menu"
              aria-label="Open menu"
              onClick={() => setMobile(!mobile)}
            >
              <Menu size={20} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{page}</strong>
          </div>
          <div className="topbar-actions">
            <span className="today">
              {date(new Date().toISOString(), {
                weekday: "short",
                month: "short",
                day: "numeric",
              })}
            </span>
            <button
              className="icon-button"
              aria-label="Toggle dark mode"
              aria-pressed={dark}
              title={dark ? "Switch to day mode" : "Switch to night mode"}
              onClick={toggleTheme}
            >
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <button
              className="icon-button notification-bell"
              aria-label="View notifications"
              onClick={() => go("Notifications")}
            >
              <Bell size={18} />
              {data.notifications.length > 0 && <i />}
            </button>
            <span className="tiny-avatar">{user.name[0]}</span>
          </div>
        </header>
        <div className="content" data-page={page} key={page}>
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                {page === "Overview"
                  ? "YOUR DAY, AT A GLANCE"
                  : page.toUpperCase()}
              </div>
              <h1>{title}</h1>
              <p>
                {page === "Overview"
                  ? `Welcome back, ${user.name.split(" ")[0]}. Here’s what deserves your attention.`
                  : (
                      {
                        "Intelligent inbox": "Less noise. More perspective.",
                        Responsibilities:
                          "Give every next step a place to land.",
                        PromiseKeeper:
                          "Good intentions deserve follow-through.",
                        Calendar: "A little breathing room for your day.",
                        Documents: "Find the actions inside the information.",
                        Notifications:
                          "Stay informed, without the distraction.",
                        Analytics: "Understand the shape of your workload.",
                        Settings: "Thoughtful defaults. Personal choices.",
                      } as Record<string, string>
                    )[page]}
              </p>
            </div>
            <button
              className="secondary"
              disabled={syncActive}
              onClick={syncInbox}
            >
              <RefreshCw size={15} className={syncActive ? "spin" : ""} />
              {syncActive ? "Syncing…" : "Sync inbox"}
            </button>
          </div>
          {!user.demo && (
            <div className="demo-strip" role="status" aria-live="polite">
              {syncActive ? (
                <span>
                  <LoaderCircle size={14} className="spin" />{" "}
                  {syncStatus?.progress.stage === "listing"
                    ? "Finding recent emails…"
                    : syncStatus?.progress.stage === "fetching"
                      ? `Downloading ${syncStatus.progress.fetched || 0} of ${syncStatus.progress.total} emails…`
                      : syncStatus?.progress.stage === "analyzing" ||
                          syncStatus?.progress.stage === "saving"
                        ? `Analyzing emails: ${syncStatus.progress.processed} of ${syncStatus.progress.total} saved. New results appear as they finish.`
                        : "Sync queued…"}
                </span>
              ) : syncStatus?.error ? (
                <span>
                  Sync needs attention. See the error below; your saved results
                  are preserved.
                </span>
              ) : syncStatus?.progress.status === "partial" ? (
                <span>
                  {syncStatus.progress.processed} emails analyzed in this batch.{" "}
                  {syncStatus.progress.remaining} remain; the next scheduled
                  sync will continue.
                </span>
              ) : !user.synced_at ? (
                <span>
                  Your first inbox sync has not completed. Click Sync inbox to
                  start.
                </span>
              ) : (
                <span>
                  Last synced: {date(user.synced_at)} · {data.stats.emails}{" "}
                  emails analyzed.
                </span>
              )}
            </div>
          )}
          {user.demo && (
            <div className="demo-strip">
              <span>
                <span className="demo-dot" />
                Demo workspace <span className="separator">/</span> You’re
                exploring sample data. External actions are simulated.
              </span>
              <button onClick={() => go("Settings")}>
                Connect your world <ArrowRight size={13} />
              </button>
            </div>
          )}
          {error && (
            <div role="alert" className="error">
              {error}
              <button
                className="icon-button"
                aria-label="Dismiss error"
                onClick={() => setError("")}
              >
                <X size={15} />
              </button>
            </div>
          )}
          {user.sync_error && <div className="error">{user.sync_error}</div>}

          {page !== "Overview" && (
            <section className="page-insight" aria-label="Page summary">
              <span className="insight-symbol">
                {page === "Calendar" ? (
                  <CalendarDays />
                ) : page === "Documents" ? (
                  <FileText />
                ) : page === "Notifications" ? (
                  <Bell />
                ) : page === "Settings" ? (
                  <Settings2 />
                ) : page === "Analytics" ? (
                  <Activity />
                ) : page === "PromiseKeeper" ? (
                  <Link2 />
                ) : page === "Responsibilities" ? (
                  <ListTodo />
                ) : (
                  <Inbox />
                )}
              </span>
              <div>
                <strong>
                  {
                    (
                      {
                        "Intelligent inbox": "A considered view of your inbox",
                        Responsibilities: "From intention to completion",
                        PromiseKeeper: "Keep the small things that build trust",
                        Calendar: "Make time with intention",
                        Documents: "From information to action",
                        Notifications: "The updates that keep you on track",
                        Analytics: "Perspective, grounded in your data",
                        Settings: "A workspace that works your way",
                      } as Record<string, string>
                    )[page]
                  }
                </strong>
                <p>
                  {
                    (
                      {
                        "Intelligent inbox": `${data.emails.length} analyzed messages. Search or filter to find what matters.`,
                        Responsibilities: `${data.items.filter((i) => i.kind === "responsibility" && i.status !== "completed").length} open responsibilities. Review overdue and uncertain items first.`,
                        PromiseKeeper: `${data.items.filter((i) => i.kind === "commitment" && i.status !== "completed").length} active promises. Follow-ups remain drafts.`,
                        Calendar: `${zone} ? Every new calendar event needs your approval.`,
                        Documents:
                          "Upload a PDF or text file. Review the extracted actions in your trackers.",
                        Notifications: `${data.notifications.length} notifications ? Delivery status is shown for each update.`,
                        Analytics:
                          "Current workspace totals and seven days of email activity.",
                        Settings:
                          "Manage your preferences, connections and stored data.",
                      } as Record<string, string>
                    )[page]
                  }
                </p>
              </div>
            </section>
          )}

          {page === "Overview" && (
            <>
              <div className="stats-grid">
                {[
                  {
                    label: "Emails analyzed",
                    value: data.stats.emails,
                    icon: Inbox,
                    caption: "A quieter, smarter inbox",
                    color: "blue",
                  },
                  {
                    label: "Needs your attention",
                    value: data.stats.critical,
                    icon: Sparkles,
                    caption: "High-impact messages",
                    color: "amber",
                  },
                  {
                    label: "Open responsibilities",
                    value: data.stats.pending,
                    icon: ListTodo,
                    caption: `${data.stats.overdue} overdue · let’s get ahead`,
                    color: "purple",
                  },
                  {
                    label: "Promises in progress",
                    value: pending.filter((i) => i.kind === "commitment")
                      .length,
                    icon: Link2,
                    caption: "Small commitments, big trust",
                    color: "green",
                  },
                ].map(({ label, value, icon: Icon, caption, color }) => (
                  <div className="stat" key={label}>
                    <span>
                      {label}
                      <span className={"stat-icon " + color}>
                        <Icon size={17} />
                      </span>
                    </span>
                    <strong>{String(value).padStart(2, "0")}</strong>
                    <small>{caption}</small>
                  </div>
                ))}
              </div>
              <div className="overview-grid">
                <div className="main-column">
                  <section className="plan-panel">
                    <div className="section-heading">
                      <div>
                        <span className="sparkle-box">
                          <Sparkles size={19} />
                        </span>
                        <h2>Your daily action plan</h2>
                        <Badge tone="green">SMART PRIORITIES</Badge>
                      </div>
                      <button
                        className="text-button"
                        disabled={busy}
                        onClick={() =>
                          act(
                            () => api("/plan", "POST"),
                            user.demo
                              ? "Demo daily plan refreshed."
                              : "AI daily plan generated.",
                          )
                        }
                      >
                        <RefreshCw size={12} /> Refresh plan
                      </button>
                    </div>
                    <p className="plan-intro">
                      A focused path through your day. Start with what matters
                      most.
                    </p>
                    <div className="plan-list">
                      {data.plan.length ? (
                        data.plan.slice(0, 3).map((p, n) => (
                          <button
                            key={p.id}
                            className="plan-row"
                            onClick={() =>
                              setDetail(data.items.find((i) => i.id === p.id)!)
                            }
                          >
                            <span className="plan-number">0{n + 1}</span>
                            <span>
                              <strong>{p.title}</strong>
                              <small>{p.reason}</small>
                            </span>
                            <ArrowUpRight size={16} />
                          </button>
                        ))
                      ) : (
                        <Empty>
                          {!user.demo && !user.synced_at
                            ? "Your action plan will appear after emails are analyzed."
                            : "No pending actions found in your analyzed emails."}
                        </Empty>
                      )}
                    </div>
                    <div className="plan-footer">
                      <span>
                        <ShieldCheck size={13} /> Plan source:{" "}
                        {data.plan_source}
                      </span>
                      <button onClick={() => go("Responsibilities")}>
                        View all actions <ArrowRight size={13} />
                      </button>
                    </div>
                  </section>
                  <section className="panel">
                    <div className="section-heading">
                      <div>
                        <Inbox size={18} />
                        <h2>Priority inbox</h2>
                        <Badge>{data.stats.critical} critical</Badge>
                      </div>
                      <button
                        className="text-button"
                        onClick={() => go("Intelligent inbox")}
                      >
                        View inbox <ArrowRight size={14} />
                      </button>
                    </div>
                    {emailList(
                      [...data.emails]
                        .sort((a, b) => b.analysis.score - a.analysis.score)
                        .slice(0, 4),
                      true,
                    )}
                  </section>
                  <section className="panel">
                    <div className="section-heading">
                      <div>
                        <ListTodo size={18} />
                        <h2>On your radar</h2>
                      </div>
                      <button
                        className="text-button"
                        onClick={() => go("Responsibilities")}
                      >
                        View all <ArrowRight size={14} />
                      </button>
                    </div>
                    {pending.slice(0, 3).map(itemCard)}
                  </section>
                </div>
                <div className="side-column">
                  <section className="panel focus-card">
                    <div className="section-heading">
                      <h2>Your focus pulse</h2>
                      <Activity size={17} />
                    </div>
                    <div
                      className="focus-ring"
                      style={
                        {
                          "--progress": `${data.items.length ? (data.stats.completed / data.items.length) * 100 : 0}%`,
                        } as React.CSSProperties
                      }
                    >
                      <div>
                        <strong>
                          {data.items.length
                            ? Math.round(
                                (data.stats.completed / data.items.length) *
                                  100,
                              )
                            : "—"}
                          {data.items.length > 0 && <span>%</span>}
                        </strong>
                        <small>
                          {data.items.length ? "completed" : "No tasks yet"}
                        </small>
                      </div>
                    </div>
                    <h3>One step at a time.</h3>
                    <p>
                      {data.stats.completed} of {data.items.length}{" "}
                      responsibilities and promises completed.
                    </p>
                    <div className="focus-legend">
                      <span>
                        <i className="green-dot" />
                        Completed <b>{data.stats.completed}</b>
                      </span>
                      <span>
                        <i />
                        In progress <b>{data.stats.pending}</b>
                      </span>
                    </div>
                  </section>
                  <section className="panel promises-mini">
                    <div className="section-heading">
                      <div>
                        <Link2 size={18} />
                        <h2>PromiseKeeper</h2>
                      </div>
                      <span className="live-dot" />
                    </div>
                    <p className="subtle">Because your word matters.</p>
                    {pending
                      .filter((i) => i.kind === "commitment")
                      .slice(0, 2)
                      .map((i) => (
                        <button
                          key={i.id}
                          className="promise-preview"
                          onClick={() => setDetail(i)}
                        >
                          <span className="promise-avatar">
                            {i.owner === user.email ? (
                              <ArrowUpRight size={16} />
                            ) : (
                              <ArrowDownLeft size={16} />
                            )}
                          </span>
                          <span>
                            <small>
                              {i.owner === user.email
                                ? "YOU PROMISED"
                                : "PROMISED TO YOU"}
                            </small>
                            <strong>{i.title}</strong>
                            <span>
                              <Clock3 size={11} />
                              {date(i.deadline, {
                                month: "short",
                                day: "numeric",
                              })}
                            </span>
                          </span>
                        </button>
                      ))}
                    <button
                      className="wide-link"
                      onClick={() => go("PromiseKeeper")}
                    >
                      Track all promises <ArrowRight size={14} />
                    </button>
                  </section>
                  <div className="quiet-note">
                    <Sparkles size={20} />
                    <div>
                      <strong>Less mental load. More living.</strong>
                      <p>
                        You don’t have to remember everything. That’s why we’re
                        here.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}

          {page === "Intelligent inbox" && (
            <section className="panel">
              <div className="list-toolbar">
                <div className="search">
                  <Search size={17} />
                  <input
                    aria-label="Search inbox"
                    placeholder="Search emails, people, or actions…"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </div>
                <span className="subtle">{filtered.length} messages</span>
              </div>
              <div className="tabs">
                {categories.map((c) => (
                  <button
                    key={c}
                    className={c === category ? "selected" : ""}
                    onClick={() => setCategory(c)}
                  >
                    {c}
                  </button>
                ))}
              </div>
              {emailList(filtered)}
            </section>
          )}

          {(page === "Responsibilities" || page === "PromiseKeeper") && (
            <>
              <div className="tracker-heading">
                <div className="search">
                  <Search size={17} />
                  <input
                    aria-label="Search tasks"
                    placeholder="Find a responsibility…"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </div>
                <Badge tone="green">
                  {page === "PromiseKeeper"
                    ? "Persistent commitment history"
                    : "Deadlines & next steps"}
                </Badge>
              </div>
              <div className="task-board">
                {[
                  { title: "Needs attention", key: "attention" },
                  { title: "In progress", key: "active" },
                  { title: "Completed", key: "done" },
                ].map((column) => {
                  const items = data.items.filter(
                    (i) =>
                      i.kind ===
                        (page === "PromiseKeeper"
                          ? "commitment"
                          : "responsibility") &&
                      i.title.toLowerCase().includes(query.toLowerCase()) &&
                      (column.key === "done"
                        ? i.status === "completed"
                        : column.key === "attention"
                          ? i.status !== "completed" &&
                            (i.risk === "overdue" ||
                              i.status === "needs_confirmation")
                          : i.status !== "completed" &&
                            i.risk !== "overdue" &&
                            i.status !== "needs_confirmation"),
                  );
                  return (
                    <section className="panel board-column" key={column.key}>
                      <div className="section-heading">
                        <h2>{column.title}</h2>
                        <Badge>{items.length}</Badge>
                      </div>
                      {items.length ? (
                        items.map(itemCard)
                      ) : (
                        <Empty>
                          {query ? "No matching items." : "Nothing here yet."}
                        </Empty>
                      )}
                    </section>
                  );
                })}
              </div>
              <p className="footnote">
                Risk is estimated from time remaining, not a prediction.
                Extracted dates and completion evidence should be reviewed.
              </p>
            </>
          )}

          {page === "Calendar" && (
            <div className="calendar-grid">
              <section className="panel">
                <div className="section-heading">
                  <h2>Upcoming 30 days</h2>
                  <CalendarDays size={19} />
                </div>
                {!calendar ? (
                  <div className="empty">Loading calendar…</div>
                ) : (
                  calendar.events.map((e) => (
                    <div className="calendar-event" key={e.id}>
                      <div className="calendar-date">
                        {date(e.start.dateTime || e.start.date || null, {
                          month: "short",
                        })}
                        <strong>
                          {date(e.start.dateTime || e.start.date || null, {
                            day: "numeric",
                          })}
                        </strong>
                      </div>
                      <div>
                        <h3>{e.summary}</h3>
                        <p>
                          {e.start.dateTime
                            ? date(e.start.dateTime)
                            : "All day"}
                        </p>
                      </div>
                    </div>
                  ))
                )}
                {calendar?.events.length === 0 && (
                  <Empty>No upcoming calendar events.</Empty>
                )}
              </section>
              <div>
                <section className="panel">
                  <div className="section-heading">
                    <h2>Scheduling conflicts</h2>
                  </div>
                  {calendar?.conflicts.length ? (
                    calendar.conflicts.map((c, n) => (
                      <div className="conflict" key={n}>
                        <Badge tone="amber">Overlapping events</Badge>
                        <p>
                          {c.first} + {c.second}
                        </p>
                      </div>
                    ))
                  ) : (
                    <Empty>No overlaps found.</Empty>
                  )}
                </section>
                <section className="panel mt">
                  <div className="section-heading">
                    <h2>Suggested deadline events</h2>
                  </div>
                  {pending
                    .filter((i) => i.deadline && !i.calendar_id)
                    .map((i) => (
                      <div className="suggestion" key={i.id}>
                        <div>
                          <strong>{i.title}</strong>
                          <small>{date(i.deadline)}</small>
                        </div>
                        <button
                          className="icon-button"
                          aria-label={"Review calendar event " + i.title}
                          onClick={() => setApproval(i)}
                        >
                          <Plus size={18} />
                        </button>
                      </div>
                    ))}
                  <p className="footnote padded">
                    Every calendar addition needs your approval.
                  </p>
                </section>
              </div>
            </div>
          )}

          {page === "Documents" && (
            <div className="document-workspace">
              <section className="upload-panel">
                <span className="upload-icon">
                  <Upload size={28} />
                </span>
                <h2>A document today. A clear plan tomorrow.</h2>
                <p>
                  Extract responsibilities and deadlines from your PDFs and text
                  files.
                </p>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => upload.current?.click()}
                >
                  {busy ? (
                    <LoaderCircle size={17} className="spin" />
                  ) : (
                    <Plus size={17} />
                  )}
                  Choose a document
                </button>
                <small>PDF or TXT · up to 10 MB · text-based PDFs only</small>
                <input
                  hidden
                  ref={upload}
                  type="file"
                  accept=".pdf,.txt"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void uploadFile(f);
                    e.target.value = "";
                  }}
                />
              </section>
              <section className="panel mt">
                <div className="section-heading">
                  <h2>Analyzed documents</h2>
                </div>
                {emailList(
                  data.emails.filter((e) => e.direction === "document"),
                )}
              </section>
            </div>
          )}

          {page === "Notifications" && (
            <>
              <WhatsAppDigest key={user.id} user={user} />
              <section className="panel mt">
                <div className="section-heading">
                  <div>
                    <Bell size={18} />
                    <h2>Notification history</h2>
                  </div>
                  {!user.demo && (
                    <button
                      className="secondary"
                      disabled={busy || !user.whatsapp_setup.configured}
                      onClick={() =>
                        act(
                          () => api("/notifications/reconcile", "POST"),
                          "Delivery status check complete. Recent eligible messages were checked.",
                        )
                      }
                    >
                      <RefreshCw size={15} /> Check WhatsApp delivery
                    </button>
                  )}
                  {user.demo && (
                    <button
                      className="secondary"
                      disabled={busy}
                      onClick={() =>
                        act(
                          () => api("/notifications/preview", "POST"),
                          "Notification simulation checked. Enable Telegram or WhatsApp in Settings to create reports.",
                        )
                      }
                    >
                      Run demo schedule
                    </button>
                  )}
                </div>
                {data.notifications.length ? (
                  data.notifications.map((n) => (
                    <div className="notice" key={n.id}>
                      <span className="notice-icon">
                        <Bell size={18} />
                      </span>
                      <div>
                        <div>
                          <strong>
                            {n.kind === "test"
                              ? `${n.channel === "telegram" ? "Telegram" : "WhatsApp"} connection test`
                              : n.kind === "trial_reminder"
                                ? "Twilio trial check-in"
                                : `${n.kind.charAt(0).toUpperCase() + n.kind.slice(1)} report`}
                          </strong>
                          {n.kind !== "test" && (
                            <Badge>
                              {n.channel === "telegram"
                                ? "Telegram"
                                : "WhatsApp"}
                            </Badge>
                          )}
                          <Badge
                            tone={
                              [
                                "failed",
                                "undelivered",
                                "configuration_required",
                              ].includes(n.status)
                                ? "red"
                                : ["delivered", "read", "simulated"].includes(
                                      n.status,
                                    )
                                  ? "green"
                                  : "amber"
                            }
                          >
                            {n.channel === "telegram" && n.status === "accepted"
                              ? "API accepted"
                              : n.status.replaceAll("_", " ")}
                          </Badge>
                        </div>
                        <p>{n.body}</p>
                        <small>
                          {date(n.created_at)} · {n.attempts} submission
                          attempts
                          {n.status_checked_at &&
                            ` · Last lookup: ${date(n.status_checked_at)}`}
                        </small>
                        {n.error_hint && (
                          <p className="footnote">
                            {n.error_code &&
                              `${n.channel === "telegram" ? "Telegram" : "Twilio"} ${n.error_code}: `}
                            {n.error_hint}
                          </p>
                        )}
                        {n.status === "configuration_required" &&
                          !n.error_hint && (
                            <p className="footnote">
                              Set up{" "}
                              {n.channel === "telegram" ? "Telegram" : "Twilio"}{" "}
                              in the backend environment, then send a new test.
                            </p>
                          )}
                        {(n.status === "delivery_unknown" ||
                          n.status === "sending") && (
                          <p className="footnote">
                            {n.channel === "telegram"
                              ? "Check your Telegram chat before retrying to avoid duplicate messages."
                              : "Check Twilio Messaging Logs before retrying to avoid duplicate messages."}
                          </p>
                        )}
                        {["accepted", "queued", "sent"].includes(n.status) && (
                          <p className="footnote">
                            {n.channel === "telegram"
                              ? "Telegram accepted the API request; device delivery and read receipts are unavailable."
                              : "Waiting for provider delivery confirmation."}
                          </p>
                        )}
                      </div>
                    </div>
                  ))
                ) : (
                  <Empty>
                    Your notification history will appear here. Enable Telegram,
                    WhatsApp, or both in Settings.
                  </Empty>
                )}
              </section>
            </>
          )}

          {page === "Analytics" && (
            <>
              <div className="stats-grid">
                {Object.entries({
                  Analyzed: data.stats.emails,
                  Completed: data.stats.completed,
                  Pending: data.stats.pending,
                  Overdue: data.stats.overdue,
                }).map(([key, value]) => (
                  <div className="stat" key={key}>
                    <span>{key}</span>
                    <strong>{value}</strong>
                    <small>Across your current workspace</small>
                  </div>
                ))}
              </div>
              <div className="analytics-layout">
                <section className="panel chart-panel">
                  <div className="section-heading">
                    <h2>Email activity</h2>
                    <Badge>Last 7 days · UTC</Badge>
                  </div>
                  <Suspense fallback={<Empty>Loading chart?</Empty>}>
                    <ActivityChart data={data.activity} />
                  </Suspense>
                </section>
                <section className="panel distribution-panel">
                  <div className="section-heading">
                    <h2>Inbox composition</h2>
                  </div>
                  <div className="distribution-list">
                    {categories
                      .filter((c) => c !== "All")
                      .map((c) => {
                        const count = data.emails.filter(
                          (e) => e.analysis.category === c,
                        ).length;
                        return (
                          <div key={c}>
                            <div>
                              <span>{c}</span>
                              <strong>{count}</strong>
                            </div>
                            <meter
                              min={0}
                              max={Math.max(data.emails.length, 1)}
                              value={count}
                              aria-label={`${c} emails`}
                            />
                          </div>
                        );
                      })}
                  </div>
                  <p className="footnote padded">
                    Importance categories assigned during analysis.
                  </p>
                </section>
              </div>
            </>
          )}

          {page === "Settings" && prefs && (
            <div className="settings-grid">
              <section className="panel">
                <div className="section-heading">
                  <h2>Notification preferences</h2>
                </div>
                <form
                  className="settings-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void act(
                      () => api("/preferences", "PUT", prefs),
                      "Preferences saved.",
                    );
                  }}
                >
                  <label>
                    Timezone
                    <input
                      value={prefs.timezone}
                      onChange={(e) =>
                        setPrefs({ ...prefs, timezone: e.target.value })
                      }
                      placeholder="Asia/Kolkata"
                    />
                  </label>
                  <label>
                    Daily report hour (0–23)
                    <input
                      type="number"
                      min="0"
                      max="23"
                      value={prefs.daily_hour}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          daily_hour: Number(e.target.value),
                        })
                      }
                    />
                  </label>
                  <div className="notification-channel-options">
                    <h3>Notification channels</h3>
                    <p className="footnote">
                      Choose either channel or enable both. Daily reports,
                      critical alerts and reminders use your saved preferences.
                    </p>
                    <label className="toggle-row">
                      <span>Enable Telegram notifications</span>
                      <input
                        type="checkbox"
                        checked={prefs.telegram_enabled}
                        disabled={
                          !user.telegram_setup.linked && !prefs.telegram_enabled
                        }
                        onChange={(e) =>
                          setPrefs({
                            ...prefs,
                            telegram_enabled: e.target.checked,
                          })
                        }
                      />
                    </label>
                    {!user.telegram_setup.linked && (
                      <p className="footnote">
                        Connect your private Telegram chat in the panel below.
                      </p>
                    )}
                    <label className="toggle-row">
                      <span>
                        {user.whatsapp_setup.mode === "trial"
                          ? "Enable WhatsApp trial messages"
                          : "Enable WhatsApp notifications"}
                      </span>
                      <input
                        type="checkbox"
                        checked={prefs.whatsapp_enabled}
                        onChange={(e) =>
                          setPrefs({
                            ...prefs,
                            whatsapp_enabled: e.target.checked,
                            whatsapp_trial_reminders_enabled:
                              e.target.checked &&
                              Boolean(prefs.whatsapp_trial_reminders_enabled),
                          })
                        }
                      />
                    </label>
                    {user.whatsapp_setup.mode === "trial" && (
                      <>
                        <label className="toggle-row">
                          <span>Enable twice-daily Twilio check-ins</span>
                          <input
                            type="checkbox"
                            checked={Boolean(
                              prefs.whatsapp_trial_reminders_enabled,
                            )}
                            disabled={
                              !prefs.whatsapp_trial_reminders_enabled &&
                              (!user.whatsapp_setup.configured ||
                                !prefs.whatsapp_enabled ||
                                !prefs.whatsapp_number)
                            }
                            onChange={(e) =>
                              setPrefs({
                                ...prefs,
                                whatsapp_trial_reminders_enabled:
                                  e.target.checked,
                              })
                            }
                          />
                        </label>
                        <p className="footnote">
                          Scheduled at {digestHours(prefs.daily_hour)} (
                          {prefs.timezone}). At most one automatic trial
                          submission per 12 hours across this installation. Your
                          phone receives the fixed Twilio sample, which may
                          mention fictional appointments or outages, not your
                          actual email or task data. Treat it only as a prompt
                          to open LifeGuard and generate your manual digest.
                          Messages consume trial quota. Verify the template
                          before enabling.
                        </p>
                      </>
                    )}
                  </div>
                  <label>
                    WhatsApp number
                    <input
                      placeholder="+919876543210"
                      value={prefs.whatsapp_number}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          whatsapp_number: e.target.value,
                          whatsapp_trial_reminders_enabled: false,
                        })
                      }
                    />
                  </label>
                  {(["critical_alerts", "deadline_reminders"] as const).map(
                    (key) => (
                      <label className="toggle-row" key={key}>
                        <span>
                          {key === "critical_alerts"
                            ? "Critical email alerts"
                            : "Deadline and overdue reminders"}
                        </span>
                        <input
                          type="checkbox"
                          checked={prefs[key]}
                          onChange={(e) =>
                            setPrefs({ ...prefs, [key]: e.target.checked })
                          }
                        />
                      </label>
                    ),
                  )}
                  <p className="footnote">
                    Only enter a WhatsApp number that you own or have permission
                    to use.{" "}
                    {user.whatsapp_setup.mode === "trial"
                      ? "Enabling WhatsApp permits tests, and separately opted-in preset check-ins, at this number."
                      : "Enabling WhatsApp opts you into reports at this number."}{" "}
                    {user.demo
                      ? "In demo mode all deliveries are simulated."
                      : "WhatsApp may include private email summaries. Telegram sends only generic alerts; details stay in LifeGuard."}
                  </p>
                  <button className="primary" disabled={busy}>
                    Save preferences <Check size={15} />
                  </button>
                </form>
              </section>
              <div>
                <section className="panel">
                  <div className="section-heading">
                    <h2>Your integrations</h2>
                    <Link2 size={18} />
                  </div>
                  {Object.entries(user.integrations).map(([name, status]) => (
                    <div className="integration" key={name}>
                      <span className="integration-icon">
                        {name === "google"
                          ? "G"
                          : name === "gemini"
                            ? "✧"
                            : name === "telegram"
                              ? "T"
                              : "W"}
                      </span>
                      <div>
                        <strong>
                          {name === "google"
                            ? "Google Gmail & Calendar"
                            : name === "gemini"
                              ? "Google Gemini"
                              : name === "telegram"
                                ? "Telegram Bot API"
                                : "Twilio WhatsApp"}
                        </strong>
                        <small>
                          {name === "google"
                            ? "Email intelligence & scheduling"
                            : name === "gemini"
                              ? "Structured AI analysis"
                              : name === "telegram"
                                ? "Free private-chat alerts"
                                : user.whatsapp_setup.mode === "trial"
                                  ? "Preset tests and optional check-ins"
                                  : "Proactive daily updates"}
                        </small>
                      </div>
                      <Badge tone={status === "missing" ? "amber" : "green"}>
                        {status}
                      </Badge>
                    </div>
                  ))}
                  <p className="footnote padded">
                    {user.demo
                      ? "To connect real services, follow README.md, add credentials to .env and restart with DEMO_MODE=false."
                      : "Provider status means configured, not verified delivery. Google access can be reconnected below."}
                  </p>
                  {!user.demo && (
                    <a className="wide-link" href="/api/auth/google">
                      Reconnect Google <ArrowRight size={14} />
                    </a>
                  )}
                </section>
                <section className="panel mt">
                  <div className="section-heading">
                    <h2>Telegram connection</h2>
                    <Badge
                      tone={user.telegram_setup.linked ? "green" : "amber"}
                    >
                      {user.telegram_setup.linked
                        ? "Connected"
                        : user.telegram_setup.configured
                          ? "Not connected"
                          : "Setup required"}
                    </Badge>
                  </div>
                  <div className="settings-form">
                    <p className="footnote">
                      Free messaging within Telegram's standard limits. Only
                      generic alerts are sent to your private bot chat.
                    </p>
                    {!user.telegram_setup.configured && (
                      <>
                        <p className="footnote">
                          Create a bot with BotFather. Set{" "}
                          <code>TELEGRAM_BOT_TOKEN</code> in the backend .env
                          and restart.
                        </p>
                        <a
                          className="wide-link"
                          href="https://t.me/BotFather"
                          target="_blank"
                          rel="noreferrer"
                        >
                          Open BotFather <ArrowRight size={14} />
                        </a>
                      </>
                    )}
                    {!user.telegram_setup.linked &&
                      user.telegram_setup.configured && (
                        <>
                          <button
                            className="secondary"
                            disabled={busy}
                            onClick={() =>
                              void act(async () => {
                                const result = await api<{
                                  linked: boolean;
                                  url: string | null;
                                }>("/telegram/link/start", "POST");
                                setTelegramLink(result.url);
                              }, "Telegram connection prepared. Follow the steps below.")
                            }
                          >
                            {user.demo
                              ? "Simulate Telegram connection"
                              : telegramLink
                                ? "Generate new connection link"
                                : "Connect Telegram"}
                          </button>
                          {telegramLink && (
                            <>
                              <p className="footnote">
                                Open the one-time private link, press Start in
                                Telegram, then return and check the connection.
                                Expires in 10 minutes; do not share it.
                              </p>
                              <a
                                className="wide-link"
                                href={telegramLink}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Open private Telegram bot{" "}
                                <ArrowRight size={14} />
                              </a>
                            </>
                          )}
                          {(telegramLink || user.telegram_setup.pending) && (
                            <button
                              className="secondary"
                              disabled={busy}
                              onClick={() =>
                                void act(async () => {
                                  const result = await api<{ linked: boolean }>(
                                    "/telegram/link/check",
                                    "POST",
                                  );
                                  if (!result.linked)
                                    throw new Error(
                                      "Not connected yet. Press Start in Telegram and try again in a moment; generate a new link if expired.",
                                    );
                                  setTelegramLink(null);
                                }, "Telegram connected. Enable Telegram notifications and save preferences.")
                              }
                            >
                              Check connection
                            </button>
                          )}
                        </>
                      )}
                    {user.telegram_setup.linked && (
                      <>
                        <p className="footnote">
                          {user.demo
                            ? "This chat is simulated. No Telegram messages are sent."
                            : "Your private Telegram chat is linked. Enable Telegram above and save preferences to receive alerts."}
                        </p>
                        <button
                          className="secondary"
                          disabled={
                            busy ||
                            !user.preferences.telegram_enabled ||
                            !prefs.telegram_enabled
                          }
                          onClick={() =>
                            void act(
                              () =>
                                api(
                                  "/notifications/test?channel=telegram",
                                  "POST",
                                ),
                              "Telegram test recorded. Check Notifications for its status.",
                            )
                          }
                        >
                          {user.demo
                            ? "Simulate Telegram test"
                            : "Send test Telegram"}
                        </button>
                        <button
                          className="secondary"
                          disabled={busy}
                          onClick={() =>
                            void act(async () => {
                              await api("/telegram/unlink", "POST");
                              setTelegramLink(null);
                            }, "Telegram disconnected. WhatsApp preferences are unchanged.")
                          }
                        >
                          Disconnect Telegram
                        </button>
                      </>
                    )}
                  </div>
                </section>
                <section className="panel mt">
                  <div className="section-heading">
                    <h2>WhatsApp connection</h2>
                    <Badge
                      tone={user.whatsapp_setup.configured ? "green" : "amber"}
                    >
                      {user.whatsapp_setup.mode}
                    </Badge>
                  </div>
                  <div className="settings-form">
                    {user.whatsapp_setup.mode === "demo" ? (
                      <p className="footnote">
                        Test messages are simulated and never contact Twilio.
                      </p>
                    ) : user.whatsapp_setup.mode === "trial" ? (
                      <p className="footnote">
                        Twilio Try out WhatsApp uses a preset template and a
                        verified, joined recipient. Send a manual test to check
                        delivery, or enable twice-daily preset check-ins in
                        Notification preferences. Actual email and task details
                        cannot be sent through the trial API. Use the manual
                        digest for custom content without using Twilio credits.
                      </p>
                    ) : user.whatsapp_setup.mode === "sandbox" ? (
                      <p className="footnote">
                        Join your account’s sandbox using the code in Twilio
                        Console, then send a WhatsApp message to open a 24-hour
                        chat window. Sandbox access expires after three days.
                      </p>
                    ) : (
                      <p className="footnote">
                        Use a registered WhatsApp sender and approved
                        notification templates for scheduled reports.
                      </p>
                    )}
                    {!user.whatsapp_setup.configured && (
                      <>
                        <p className="footnote">
                          Add these values to the server’s .env file and
                          restart:
                        </p>
                        <ul className="twilio-missing">
                          {user.whatsapp_setup.missing.map((key) => (
                            <li key={key}>
                              <code>{key}</code>
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                    {user.whatsapp_setup.sender && (
                      <p className="footnote">
                        Sender: {user.whatsapp_setup.sender}
                      </p>
                    )}
                    {!user.demo && (
                      <a
                        className="wide-link"
                        href="https://console.twilio.com/"
                        target="_blank"
                        rel="noreferrer"
                      >
                        Open Twilio Console <ArrowRight size={14} />
                      </a>
                    )}
                    <p className="footnote">
                      Save and enable your number before testing. A test
                      contains no private inbox content; check Notifications for
                      its actual delivery status.
                    </p>
                    <button
                      className="secondary"
                      disabled={
                        busy ||
                        !user.whatsapp_setup.configured ||
                        !user.preferences.whatsapp_enabled ||
                        !user.preferences.whatsapp_number ||
                        prefs.whatsapp_number !==
                          user.preferences.whatsapp_number ||
                        prefs.whatsapp_enabled !==
                          user.preferences.whatsapp_enabled
                      }
                      onClick={() =>
                        void act(
                          () => api("/notifications/test", "POST"),
                          "Test recorded. Check Notifications for its status.",
                        )
                      }
                    >
                      {user.demo
                        ? "Simulate test message"
                        : "Send test WhatsApp"}
                    </button>
                    <button
                      className="secondary"
                      onClick={() => go("Notifications")}
                    >
                      Prepare manual WhatsApp digest <ArrowRight size={14} />
                    </button>
                    <button
                      className="secondary"
                      onClick={() => setPage("Notifications")}
                    >
                      View notification history <ArrowRight size={14} />
                    </button>
                  </div>
                </section>
                <section className="panel mt">
                  <div className="section-heading">
                    <h2>Your data</h2>
                    <ShieldCheck size={18} />
                  </div>
                  <p className="padded subtle">
                    Email follow-ups are drafts. Calendar additions always
                    require approval. You can remove your stored workspace data
                    at any time.
                  </p>
                  <button
                    className="danger-button"
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Permanently delete this account and all stored emails, tasks and notification history?",
                        )
                      )
                        void api("/account", "DELETE", { approved: true })
                          .then(() => setUser(null))
                          .catch((e) => setError(e.message));
                    }}
                  >
                    Delete workspace data
                  </button>
                </section>
              </div>
            </div>
          )}
          <footer className="page-footer">
            <span>
              <Copyright />
            </span>
            <span>
              LifeGuard AI <span className="dot">·</span>{" "}
              {user.demo ? "Demo workspace" : "Personal intelligence"}
            </span>
          </footer>
        </div>
      </main>
      {message && (
        <div className="toast" role="status">
          <CircleCheck size={18} />
          {message}
        </div>
      )}
      {selected && (
        <Modal title="Email intelligence" close={() => setSelected(null)}>
          <div className="detail-header">
            <Badge tone={selected.analysis.category.toLowerCase()}>
              {selected.analysis.category} · {selected.analysis.score}/100
            </Badge>
            <h2>{selected.subject}</h2>
            <p>
              {selected.sender} · {date(selected.received_at)}
            </p>
          </div>
          <div className="analysis-box">
            <h3>
              <Sparkles size={16} /> The important part
            </h3>
            <p>{selected.analysis.summary}</p>
            <h4>Why this matters</h4>
            <p>{selected.analysis.reason}</p>
          </div>
          <h3>Original message</h3>
          <pre className="email-body">{body}</pre>
          <form
            className="feedback-form"
            onSubmit={(e) => {
              e.preventDefault();
              void act(
                () =>
                  api("/emails/" + selected.id + "/feedback", "POST", {
                    score: feedback,
                  }),
                "Feedback saved. Future messages from this sender will adapt.",
              );
              setSelected(null);
            }}
          >
            <label>
              How important is this to you? <strong>{feedback}/100</strong>
              <input
                aria-label="Importance feedback"
                type="range"
                min="0"
                max="100"
                value={feedback}
                onChange={(e) => setFeedback(Number(e.target.value))}
              />
            </label>
            <button className="secondary" disabled={busy}>
              Teach LifeGuard
            </button>
          </form>
        </Modal>
      )}
      {detail && (
        <Modal
          title={
            detail.kind === "commitment"
              ? "PromiseKeeper · commitment details"
              : "Responsibility details"
          }
          close={() => setDetail(null)}
        >
          <Badge tone={detail.risk === "overdue" ? "red" : "green"}>
            {detail.status.replaceAll("_", " ")} · {detail.risk} risk
          </Badge>
          <h2>{detail.title}</h2>
          <p className="subtle">Responsible: {detail.owner}</p>
          <p>
            <CalendarDays size={15} /> {date(detail.deadline)}
          </p>
          <div className="analysis-box">
            <h3>Source evidence</h3>
            <p>{detail.evidence}</p>
            <small>
              Extraction confidence: {Math.round(detail.confidence * 100)}% ·
              review against the source
            </small>
            <button
              className="text-button"
              onClick={() => {
                const source = data.emails.find(
                  (e) => e.id === detail.source_id,
                );
                if (source) {
                  setDetail(null);
                  void openEmail(source);
                }
              }}
            >
              Open source <ArrowUpRight size={13} />
            </button>
          </div>
          <h3>Commitment history</h3>
          <div className="timeline">
            {detail.history.map((entry, n) => (
              <div key={n}>
                <i />
                <strong>{String(entry.event).replaceAll("_", " ")}</strong>
                <small>{date(String(entry.at))}</small>
                {Boolean(entry.evidence) && <p>{String(entry.evidence)}</p>}
                {Boolean(entry.previous_deadline) && (
                  <p>Previous deadline: {String(entry.previous_deadline)}</p>
                )}
              </div>
            ))}
          </div>
          <div className="modal-actions">
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                void act(
                  () =>
                    api("/items/" + detail.id, "PATCH", {
                      status:
                        detail.status === "completed" ? "pending" : "completed",
                    }),
                  "Status updated.",
                );
                setDetail(null);
              }}
            >
              <CheckCheck size={16} />
              {detail.status === "completed" ? "Reopen" : "Confirm complete"}
            </button>
            {detail.deadline && !detail.calendar_id && (
              <button
                className="secondary"
                onClick={() => {
                  setApproval(detail);
                  setDetail(null);
                }}
              >
                Add to calendar
              </button>
            )}
            <button
              className="secondary"
              onClick={async () => {
                try {
                  setDraft(
                    (
                      await api<{ draft: string }>(
                        "/items/" + detail.id + "/follow-up",
                      )
                    ).draft,
                  );
                  setDetail(null);
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Draft follow-up
            </button>
          </div>
        </Modal>
      )}
      {draft && (
        <Modal title="Review your follow-up draft" close={() => setDraft("")}>
          <p className="subtle">
            Nothing has been sent. Edit this draft and copy it into your email
            client when you’re ready.
          </p>
          <textarea
            className="draft"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button
            className="primary"
            onClick={() =>
              navigator.clipboard
                .writeText(draft)
                .then(() => setMessage("Draft copied."))
                .catch(() =>
                  setError(
                    "Clipboard unavailable. Select and copy the draft manually.",
                  ),
                )
            }
          >
            Copy draft
          </button>
        </Modal>
      )}
      {approval && (
        <Modal
          title="Approve calendar addition"
          close={() => setApproval(null)}
        >
          <h2>{approval.title}</h2>
          <p>{date(approval.deadline)} · 30 minutes</p>
          <p className="subtle">
            {user.demo
              ? "This is a simulated calendar event."
              : "This will add an event to your primary Google Calendar."}{" "}
            Check the calendar for conflicts before approving.
          </p>
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              void act(
                () =>
                  api("/items/" + approval.id + "/calendar", "POST", {
                    approved: true,
                  }),
                user.demo
                  ? "Calendar approval simulated."
                  : "Event added to Google Calendar.",
              );
              setApproval(null);
            }}
          >
            <CalendarDays size={16} />
            Approve & add event
          </button>
        </Modal>
      )}
    </div>
  );
}

function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const root = useRef<HTMLDivElement>(null);
  const onClose = useRef(close);
  onClose.current = close;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement;
    const node = root.current;
    node?.focus();
    const listener = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose.current();
      if (event.key === "Tab" && node) {
        const focusable = Array.from(
          node.querySelectorAll<HTMLElement>(
            "button,input,textarea,a[href],select",
          ),
        ).filter((e) => !e.hasAttribute("disabled"));
        const first = focusable[0],
          last = focusable.at(-1);
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", listener);
    return () => {
      document.removeEventListener("keydown", listener);
      previous?.focus();
    };
  }, []);
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={root}
        tabIndex={-1}
      >
        <div className="modal-heading">
          <strong>{title}</strong>
          <button
            className="icon-button"
            aria-label="Close dialog"
            onClick={close}
          >
            <X size={20} />
          </button>
        </div>
        <div className="modal-content">{children}</div>
      </div>
    </div>
  );
}
