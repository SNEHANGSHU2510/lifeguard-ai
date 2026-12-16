import { useState, type CSSProperties } from "react";
import {
  ArrowDown,
  ArrowRight,
  CalendarDays,
  Bell,
  FileText,
  ListTodo,
  Pause,
  Play,
  Inbox,
  Link2,
  LoaderCircle,
  Moon,
  ShieldCheck,
  Sun,
} from "lucide-react";

const orbitFeatures = [
  {
    icon: Inbox,
    id: "inbox",
    label: "EMAIL INTELLIGENCE",
    title: "A focused inbox.",
    description:
      "Find the important messages and understand what deserves your attention.",
  },
  {
    icon: ListTodo,
    id: "tasks",
    label: "RESPONSIBILITIES",
    title: "Your next step.",
    description:
      "Review extracted responsibilities, track deadlines and mark work complete.",
  },
  {
    icon: Link2,
    id: "promises",
    label: "PROMISEKEEPER",
    title: "Keep your word.",
    description:
      "Keep commitments in view and prepare follow-up drafts when needed.",
  },
  {
    icon: CalendarDays,
    id: "calendar",
    label: "YOUR SCHEDULE",
    title: "Make room.",
    description:
      "See upcoming events and review suggested additions before approving them.",
  },
  {
    icon: FileText,
    id: "documents",
    label: "DOCUMENT INSIGHTS",
    title: "Pages to plans.",
    description:
      "Analyze PDFs and text files to uncover responsibilities and important dates.",
  },
  {
    icon: Bell,
    id: "reminders",
    label: "TIMELY REMINDERS",
    title: "Stay in the loop.",
    description:
      "Opt into WhatsApp reports and reminders when the integration is configured.",
  },
];

export const AUTHOR = "Snehangshu De";
export function Copyright() {
  return (
    <span>
      © {new Date().getFullYear()} LifeGuard AI. All rights reserved.{" "}
      <span className="author-credit">Designed & developed by {AUTHOR}.</span>
    </span>
  );
}

export default function HeroLogin({
  dark,
  toggleTheme,
  busy,
  demo,
  error,
  onSignIn,
}: {
  dark: boolean;
  toggleTheme: () => void;
  busy: boolean;
  demo: boolean;
  error: string;
  onSignIn: () => void;
}) {
  const [orbitPaused, setOrbitPaused] = useState(false);
  return (
    <div className="hero-site">
      <header className="hero-nav">
        <a href="#home" className="signin-brand" aria-label="LifeGuard AI home">
          <img src="/brand/lifeguard-3d.png" alt="" width="44" height="48" />
          <span>
            LifeGuard <span className="brand-ai">AI</span>
          </span>
        </a>
        <nav aria-label="About LifeGuard">
          <a href="#possibilities">The experience</a>
          <a href="#how-it-works">How it works</a>
        </nav>
        <button
          className="icon-button"
          aria-label="Toggle dark mode"
          aria-pressed={dark}
          title={dark ? "Switch to day mode" : "Switch to night mode"}
          onClick={toggleTheme}
        >
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </header>
      <main className="hero-main" id="home">
        <section className="hero-stage" aria-labelledby="hero-title">
          <div className="hero-copy">
            <span className="hero-kicker">
              <span /> PERSONAL INTELLIGENCE. HUMAN PRIORITIES.
            </span>
            <h1 id="hero-title">
              Life moves fast.
              <br />
              <em>Find your clarity.</em>
            </h1>
            <p className="hero-lead">
              A quieter inbox. A clearer plan. A little more room for you.
            </p>
            <p className="hero-description">
              Bring your emails, responsibilities and promises together in one
              thoughtful workspace.
            </p>
            {error && (
              <div role="alert" className="error">
                {error}
              </div>
            )}
            <div className="hero-actions">
              <button
                className="signin-google"
                disabled={busy}
                onClick={onSignIn}
              >
                {busy ? (
                  <LoaderCircle className="spin" size={20} />
                ) : demo ? (
                  <ArrowRight size={20} />
                ) : (
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    aria-hidden="true"
                  >
                    <path
                      fill="#4285F4"
                      d="M21.6 12.23c0-.71-.06-1.39-.18-2.05H12v3.88h5.38a4.6 4.6 0 0 1-2 3.02v2.51h3.24c1.9-1.75 2.98-4.33 2.98-7.36Z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 22c2.7 0 4.96-.9 6.62-2.41l-3.24-2.51c-.9.6-2.04.96-3.38.96-2.6 0-4.81-1.76-5.6-4.13H3.06v2.59A10 10 0 0 0 12 22Z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M6.4 13.91a6 6 0 0 1 0-3.82V7.5H3.06a10 10 0 0 0 0 9l3.34-2.59Z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 5.96c1.47 0 2.79.51 3.83 1.51l2.87-2.87A9.62 9.62 0 0 0 12 2a10 10 0 0 0-8.94 5.5l3.34 2.59C7.19 7.72 9.4 5.96 12 5.96Z"
                    />
                  </svg>
                )}
                {demo ? "Explore the live demo" : "Continue with Google"}
              </button>
              <a className="hero-explore" href="#possibilities">
                Take a closer look <ArrowDown size={16} />
              </a>
            </div>
            <p className="hero-permission">
              <ShieldCheck size={15} />{" "}
              {demo
                ? "Sample data. External actions are simulated."
                : "Read-only email access. Calendar changes need your approval."}
            </p>
          </div>
          <div
            className={`hero-sculpture revolving-sculpture${orbitPaused ? " orbit-paused" : ""}`}
          >
            <div className="sculpture-orbit orbit-a" aria-hidden="true" />
            <div className="sculpture-orbit orbit-b" aria-hidden="true" />
            <div className="sculpture-plinth" aria-hidden="true" />
            <img
              className="hero-logo"
              src="/brand/lifeguard-3d.png"
              alt=""
              width="400"
              height="400"
            />
            <div
              className="feature-orbit"
              aria-label="Explore LifeGuard features"
            >
              {orbitFeatures.map(({ icon: Icon, ...feature }, index) => (
                <a
                  key={feature.id}
                  className="orbit-feature"
                  href={`#feature-${feature.id}`}
                  style={
                    {
                      "--orbit-start": `${(index * 100) / orbitFeatures.length}%`,
                      "--orbit-delay": `${(-index * 36) / orbitFeatures.length}s`,
                    } as CSSProperties
                  }
                >
                  <span className="orbit-feature-icon">
                    <Icon size={18} />
                  </span>
                  <span>
                    <small>{feature.label}</small>
                    <strong>{feature.title}</strong>
                  </span>
                </a>
              ))}
            </div>
            <div className="orbit-toolbar">
              <span>EVERYTHING IN YOUR ORBIT.</span>
              <button
                className="orbit-toggle"
                aria-pressed={orbitPaused}
                onClick={() => setOrbitPaused(!orbitPaused)}
              >
                {orbitPaused ? <Play size={13} /> : <Pause size={13} />}
                {orbitPaused ? "Resume rotation" : "Pause rotation"}
              </button>
              <span className="orbit-reduced-note">Motion reduced</span>
            </div>
          </div>
        </section>
        <section
          className="hero-feature-section"
          id="possibilities"
          aria-labelledby="possibilities-title"
        >
          <div className="hero-section-heading">
            <span className="eyebrow">A LITTLE LESS MENTAL LOAD</span>
            <h2 id="possibilities-title">
              Everything connected.
              <br />
              <span>Nothing competing.</span>
            </h2>
            <p>Give the important things a place to land.</p>
          </div>
          <div className="hero-feature-grid">
            {orbitFeatures.map(({ icon: Icon, ...feature }, index) => (
              <article
                className="hero-feature"
                id={`feature-${feature.id}`}
                key={feature.id}
              >
                <div>
                  <span className="feature-icon">
                    <Icon size={25} strokeWidth={1.5} />
                  </span>
                  <small>{String(index + 1).padStart(2, "0")}</small>
                </div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </article>
            ))}
          </div>
        </section>
        <section
          className="hero-workflow"
          id="how-it-works"
          aria-labelledby="workflow-title"
        >
          <div>
            <span className="eyebrow">A SIMPLE START</span>
            <h2 id="workflow-title">
              Your day.
              <br />
              With a little perspective.
            </h2>
            <p>Connect once. Review what matters. Decide your next step.</p>
            <a href="#home" className="secondary">
              Back to sign in <ArrowRight size={16} />
            </a>
          </div>
          <ol>
            {[
              {
                title: "Connect your Google account",
                text: "Review the permissions on Google before continuing.",
              },
              {
                title: "Bring the important things into focus",
                text: "Recent emails are analyzed for responsibilities, commitments and dates.",
              },
              {
                title: "Make the final call",
                text: "Review AI suggestions. Follow-ups stay drafts and calendar additions need your approval.",
              },
            ].map((step, i) => (
              <li key={step.title}>
                <span>{String(i + 1).padStart(2, "0")}</span>
                <div>
                  <h3>{step.title}</h3>
                  <p>{step.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </main>
      <footer className="hero-footer">
        <a href="#home" className="signin-brand">
          <img src="/brand/lifeguard-3d.png" alt="" width="32" height="36" />
          LifeGuard AI
        </a>
        <Copyright />
      </footer>
    </div>
  );
}
