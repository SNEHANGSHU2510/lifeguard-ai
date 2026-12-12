# LifeGuard AI

**Your life. Your priorities. Nothing forgotten.**

LifeGuard AI helps you turn a busy inbox into a clear list of things to do. It identifies important messages, extracts deadlines, keeps track of promises, and prepares reminders so that responsibilities are easier to manage.

**Start with the demo:** you do not need API keys, a connected Google account, or a database subscription to explore the app locally.

## What can you do with it?

| Feature | What it does |
| --- | --- |
| Intelligent inbox | Scores messages from 0–100 and explains why they matter. |
| Responsibilities | Turns requests, payments, registrations and deadlines into tasks. |
| PromiseKeeper | Tracks who promised what, due dates, changes and completion evidence. |
| Daily action plan | Suggests which pending responsibilities to address first. |
| Document analysis | Extracts actions from text files and text-based PDFs. |
| Calendar | Shows upcoming events and overlaps; adds deadline events after approval. |
| WhatsApp reminders | Prepares daily reports, critical alerts and deadline reminders when enabled. |
| Personal feedback | Adjusts future scores using your ratings of a sender's messages. |
| Dashboard | Includes search, analytics, notification history and light/dark themes. |

For example: an email asks you to submit a portfolio before an interview. LifeGuard can summarize it, explain its importance, create a responsibility, and suggest a calendar reminder. You approve the calendar addition. If a later message suggests the work is complete, you review the evidence before closing the task.

## Contents

- [Current status](#current-status)
- [Setup on a fresh machine](#setup-on-a-fresh-machine)
- [Original Windows workspace shortcut](#run-on-this-windows-workspace)
- [Try the demo](#try-the-complete-demo-workflow)
- [Demo versus live mode](#demo-versus-live-mode)
- [Configure live services](#configure-live-services)
- [Environment variables](#environment-variables)
- [Security and behavior boundaries](#security-and-behavior-boundaries)
- [Architecture](#architecture)
- [Tests and validation](#tests-and-validation)
- [Docker deployment](#docker-deployment)
- [Troubleshooting](#troubleshooting)
- [Live acceptance checklist](#live-acceptance-checklist)

## Current status

The credential-free demo runs locally and persists changes in SQLite. Backend tests and desktop/mobile browser tests have been run; see [PLAN.md](PLAN.md) for exact results and limitations. Live provider adapters are implemented and tested with mocks. **Real Google OAuth, Gmail, Gemini, Calendar, Supabase and Twilio requests have not been verified with an account. Docker is not installed on this machine, so container builds have not been executed.** This is a production-oriented implementation that still needs the live acceptance checks below before a public deployment.

Demo mode is explicitly labeled throughout the app. It uses synthetic emails, deterministic extraction rules, simulated WhatsApp deliveries and simulated calendar writes. It never sends mail, accesses Gmail, invokes Gemini or sends WhatsApp messages. Each new demo sign-in creates an isolated sample account; the session cookie preserves it across reloads for seven days. Sign out only when you want to start a new sample account.

## Run on this Windows workspace

**This shortcut is for the original development workspace only.** Its local runtimes and installed dependencies are excluded from GitHub. On a fresh clone, follow [Setup on a fresh machine](#setup-on-a-fresh-machine) instead.

Local Python and Node runtimes and dependencies were installed during development. From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start.ps1
```

Open **http://localhost:5173**, then select **Explore the live demo**. Use `localhost`, not `127.0.0.1`, in your browser because the backend validates the configured frontend origin. The script starts hidden local processes, stores their IDs in `.runtime/processes.json`, and logs to `.runtime/`. It refuses to start on occupied ports.

To stop these processes:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stop.ps1
```

This execution-policy override applies to the invoked process only; no machine policy is changed. You can also run the servers in two terminals as described below. Never commit `.tools`, `.runtime`, `.env`, databases or OAuth credentials.

## Setup on a fresh machine

Install Python 3.12, Node.js 22 LTS and [uv](https://docs.astral.sh/uv/getting-started/installation/). Install Git to clone the repository, or use GitHub's **Code → Download ZIP** option. Docker is optional.

Download the project:

```sh
git clone https://github.com/SNEHANGSHU2510/lifeguard-ai.git
cd lifeguard-ai
```

A private repository requires access to its GitHub account. If you downloaded a ZIP, extract it and open the extracted folder instead.

### Install dependencies and start the demo

1. Copy `.env.example` to `.env` at the repository root. The default values run demo mode without secrets.

   Windows PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

   macOS/Linux:

   ```sh
   cp .env.example .env
   ```

2. In `backend`, run `uv sync --frozen`. This installs the exact versions from `uv.lock`.
3. In `frontend`, run `npm ci`. This installs the exact versions from `package-lock.json`.
4. Start the backend, **from `backend`**:

   ```sh
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
   ```

5. In a separate terminal, **from `frontend`**:

   ```sh
   npm run dev
   ```

The API reads `../.env`, so the backend working directory matters. Demo storage is `backend/lifeguard.db`; it is created automatically. Vite proxies `/api` to the backend. Interactive API documentation is at `http://localhost:8000/docs`; authenticated writes require an `Origin` header equal to `FRONTEND_URL`, so use the application for normal interactions. Do not turn on Uvicorn access logs in live mode: OAuth callback URLs include a one-time authorization code.

On this machine, `uv` is at `.tools/uv.exe`, Python is at `backend/.venv/Scripts/python.exe`, and Node is under `.tools/node-*-win-x64`. Add that Node directory to your terminal's PATH to use `npm.cmd` and `npx.cmd`.

## Try the complete demo workflow

1. Open **Intelligent inbox**, search for `invoice`, inspect its summary and scoring explanation, and adjust the importance feedback slider.
2. Mark a responsibility complete, reload, and verify that the change persists.
3. Open **PromiseKeeper** to inspect ownership, evidence and history. Generate a follow-up draft; edit and copy it. No email-send endpoint or Gmail send permission exists.
4. Upload a `.txt` file containing `Please complete registration. Deadline 2027-01-10T12:00:00+05:30.` The deterministic demo parser extracts the ISO timestamp and an action. Live mode supports natural-language extraction through Gemini.
5. Open **Calendar**. Inspect the sample overlap, review a suggested deadline event and explicitly approve it. Demo additions persist within this account.
6. In **Settings**, enter an E.164 number such as `+919876543210`, enable WhatsApp and set daily report hour to `0`. Open **Notifications** and run the demo schedule. Notifications appear as **simulated**. Running it again does not duplicate them.
7. Refresh the daily plan, view **Analytics**, and switch between dark/light mode.

## Demo versus live mode

| Behavior | Demo (`DEMO_MODE=true`) | Live (`DEMO_MODE=false`) |
| --- | --- | --- |
| Sign-in | Isolated sample account | Google OAuth sign-in |
| Storage | Local SQLite database | Supabase PostgreSQL |
| Emails | Synthetic sample messages | Your authorized Gmail mailbox |
| Intelligence | Keyword and date rules | Google Gemini structured analysis |
| Calendar writes | Saved simulations | Approved Google Calendar events |
| WhatsApp | Simulated history entries | Twilio submissions after opt-in |
| Credentials | None | Google, Gemini, database and optionally Twilio |

**Demo mode is the recommended first step.** Switching to live mode requires the setup below; entering a phone number alone does not configure Twilio.

## Configure live services

Stop the application before changing environment variables. Use a **separate database** for live mode; never repurpose the demo SQLite file. All secrets belong only in the backend environment, never in `VITE_*` variables.

### 1. Supabase PostgreSQL

1. Create a Supabase project and copy its PostgreSQL connection string from **Connect**. Use the direct connection, or the session pooler if IPv6 is unavailable. URL-encode reserved characters in the database password.
2. Set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres?sslmode=require` in `.env`, using the host, port and user from your project.
3. The application uses its own verified Google identities and opaque sessions, not Supabase Auth. Do **not** place a Supabase service-role key in the frontend. No Supabase API key is required for this server-side SQL connection.
4. After configuring the remaining required live credentials, run `uv run alembic upgrade head` from `backend`. Run `uv run alembic check` to detect schema drift.
5. Migrations enable RLS and revoke `anon`/`authenticated` table privileges. Direct browser access through Supabase is denied. The trusted backend connects as the database owner and enforces user isolation on every API query. RLS is defense against public Supabase access, **not** an additional owner-bypassing tenant policy. Do not grant table access to browser roles.

Alembic migrations are versioned snapshots in `backend/migrations/versions`. Production startup does not silently create or modify tables. Take a backup before migrating an existing live database. The demo's automatically created tables are a separate convenience path; do not run the initial migration against a pre-existing demo schema.

### 2. Google OAuth, Gmail and Calendar

1. Create a Google Cloud project. Enable **Gmail API** and **Google Calendar API**.
2. Configure the OAuth consent screen with your app name, support email and authorized domain. While testing, add your Google account as a test user.
3. Create an OAuth client of type **Web application**.
4. For local Vite development, register the exact redirect URI `http://localhost:8000/api/auth/callback`. For the Docker proxy, use `http://localhost:8080/api/auth/callback`. For hosted use, register `https://YOUR_DOMAIN/api/auth/callback`.
5. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FRONTEND_URL` and `PUBLIC_API_URL`. The public API URL must match the redirect's origin; it has no trailing slash.
6. Generate an encryption key from `backend`:

   ```sh
   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Store the result in `TOKEN_ENCRYPTION_KEY`. Keep it in your secret manager with backups. Losing or replacing this key makes existing encrypted credentials unreadable; users must reconnect unless you perform a controlled decrypt/re-encrypt rotation.

7. Set `DEMO_MODE=false` after supplying PostgreSQL, OAuth and Gemini settings. Restart and select **Continue with Google**. Approve Gmail and Calendar permissions, then click **Sync inbox**.

Scopes are `openid`, `email`, `profile`, `gmail.readonly` and `calendar.events`. OAuth uses browser-bound state, PKCE, verified ID tokens, expiring one-use state records, encrypted token storage and refresh handling. Calendar permissions permit event modification, but the application only inserts events after an explicit approval POST. Gmail remains read-only. Google can require verification of sensitive/restricted scopes before broader publication; complete the requirements shown by your Google Cloud console.

Initial Gmail synchronization scans available non-spam/non-trash/non-draft messages, including received and sent mail. It captures a high-water history ID before the scan, processes messages chronologically, and stores a checkpoint after successful processing. Later runs use paginated history changes. A stale-history 404 triggers a full scan with database deduplication. Retries resume already-processed work. Current implementation ingests additions; it does not mirror mailbox deletions or label changes.

### 3. Gemini

1. Create an API key in [Google AI Studio](https://aistudio.google.com/).
2. Set `GEMINI_API_KEY`. `GEMINI_MODEL` is configurable; the default is `gemini-3.8-flash`, listed as a stable model in the provider documentation checked during implementation. Confirm availability for your project before deployment.
3. Ensure billing/quota is configured. The code uses the supported `google-genai` SDK, structured Pydantic response schemas, bounded text input and SDK retries. It never enables model tools or executes model-generated instructions.

In live mode, email/document text and a bounded thread history are sent to Gemini for processing. Review the provider's data-use settings and your disclosure/retention obligations before processing other people's mail. Explicit feedback adjusts future scores for the same sender by a bounded amount; it is an inspectable heuristic, not model fine-tuning.

Daily plans use Gemini when generated via **Refresh plan** or the scheduled daily report. Plans are cached by local date, reference only existing pending task IDs, and preserve database task titles. Until generated, the dashboard shows a clearly labeled deadline-ranked plan. Demo plans are deterministic.

### 4. Twilio WhatsApp

1. Configure a Twilio WhatsApp sender and obtain recipient opt-in. Follow the Twilio console's Sandbox joining instructions for testing, or register your WhatsApp Business sender for production.
2. Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_WHATSAPP_FROM` (format: `whatsapp:+...`).
3. Create approved WhatsApp **Content Templates** for daily reports and alerts. Each must support a single `{{1}}` text variable. Put their `HX...` Content SIDs in `TWILIO_DAILY_TEMPLATE_SID` and `TWILIO_ALERT_TEMPLATE_SID`. Verify the content format and permitted variable length with your approved template. Proactive messages outside the customer-service window require approved templates.
4. In app Settings, enter your destination in E.164 format, choose timezone and report hour, and explicitly enable WhatsApp. Critical and deadline alerts can be toggled separately.

The scheduler checks every minute. Gmail synchronization defaults to every five minutes. Critical notifications are queued during ingestion, then dispatched by the scheduler. Daily reports are sent once per local calendar date at or after the chosen hour; deadline reminders cover items due within 24 hours and overdue items. Deduplication keys include the user, item, local date and current deadline.

Delivery status `accepted` means Twilio accepted the request, **not** that the phone received it. Delivery callbacks are not implemented. A definite 429 rejection can retry on a later tick, up to four attempts. An ambiguous timeout becomes `delivery_unknown` and is not blindly resent. A process crash after marking `sending` requires manual reconciliation in Twilio. This prevents automatic duplicate submissions, but does not promise distributed exactly-once delivery. Configuration failures remain visible as `configuration_required`; correct configuration and inspect the outbox before deciding whether to requeue anything.

## Environment variables

Copy the complete template from [`.env.example`](.env.example). Leave service credentials blank for demo mode. Restart the backend whenever you change `.env`.

| Variable | Purpose | Demo default / live requirement |
| --- | --- | --- |
| `DEMO_MODE` | Select simulated or real integrations | `true`; use `false` after live setup |
| `DATABASE_URL` | Where records are stored | SQLite locally; PostgreSQL in live mode |
| `FRONTEND_URL` | Exact allowed browser origin | `http://localhost:5173` |
| `PUBLIC_API_URL` | API origin for OAuth redirects | `http://localhost:8000` |
| `COOKIE_SECURE` | Restrict cookies to HTTPS | `false` locally; `true` on HTTPS |
| `TIMEZONE` | Default scheduling timezone | `Asia/Kolkata` |
| `SCHEDULER_ENABLED` | Enable background checks | `true` |
| `SYNC_INTERVAL_MINUTES` | Time between mailbox syncs | `5` |
| `TOKEN_ENCRYPTION_KEY` | Encrypt Google credentials | Required in live mode |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google OAuth credentials | Required in live mode |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | AI access and model | Key required in live mode |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | WhatsApp service credentials | Required for real notifications |
| `TWILIO_WHATSAPP_FROM` | Approved WhatsApp sender | Format: `whatsapp:+...` |
| `TWILIO_DAILY_TEMPLATE_SID`, `TWILIO_ALERT_TEMPLATE_SID` | Approved templates | Required for real notifications |

The destination phone number, report hour and alert toggles are saved through **Settings** in the app. They are separate from server configuration.

## Security and behavior boundaries

- Every protected route requires a hashed opaque session; cookies are HttpOnly and SameSite=Lax. Mutations validate the exact frontend Origin to prevent cross-site requests. Use `COOKIE_SECURE=true` behind HTTPS.
- User IDs come from the authenticated session, never a client-selected tenant. Tests attempt cross-account reads and writes.
- OAuth tokens are encrypted with Fernet. Private email bodies are stored in PostgreSQL, not application-encrypted; use managed storage encryption, TLS, least-privilege credentials and controlled backups. Local demo storage contains synthetic data.
- Source text is untrusted input. Prompts isolate it as data, AI output is Pydantic-validated, IDs are checked against scoped records, and React displays text without rendering source HTML. Model outputs cannot invoke providers directly.
- All completion evidence requests user confirmation. Status changes and deadline changes retain history. Evidence confidence is not a guarantee of correctness.
- Follow-up messages are editable drafts only. Calendar writes require explicit approval and use deterministic event IDs for safe retries. Subsequent deadline changes do not silently modify previously approved calendar events.
- Document uploads accept PDF/TXT only, at most 10 MB, 100 PDF pages and 60,000 extracted characters. Encrypted, unreadable and scanned PDFs are rejected; OCR is not included. Uploaded binary files are not retained, but extracted text is stored. Use an isolated parser worker for high-volume public uploads.
- Account deletion removes stored email, tasks, notifications, sessions and encrypted credentials. It does not delete external calendar events or provider messages and does not revoke the Google grant; revoke the app separately in Google Account permissions if desired.
- Raw provider errors, tokens and email contents are not written to application logs. Disable access logging wherever OAuth callback queries could otherwise be captured.

## Architecture

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Charts and icons | Recharts, Lucide React |
| Backend | Python, FastAPI, Pydantic |
| Database | SQLAlchemy, Alembic; SQLite demo / Supabase PostgreSQL live |
| AI | Google GenAI SDK |
| Integrations | Google OAuth, Gmail, Calendar, Twilio WhatsApp |
| Scheduling and PDF parsing | APScheduler, PyMuPDF |
| Tests | Pytest, Playwright |
| Deployment | Docker Compose, Nginx |

```mermaid
flowchart LR
    UI[React dashboard] --> API[FastAPI backend]
    API --> DB[(User-scoped database)]
    API --> Google[Gmail and Calendar]
    API --> AI[Gemini analysis]
    Jobs[Scheduled background checks] --> API
    Jobs --> WhatsApp[Twilio WhatsApp]
```

The browser talks to FastAPI. The backend handles credentials, storage and external services. API keys and OAuth tokens never belong in frontend code.

```text
frontend/src/
  App.tsx               dashboard routes and interactive workflows
  api.ts                typed API boundary
  styles.css            responsive themes and component styles
backend/app/
  main.py               authenticated HTTP routes and lifecycle
  auth.py, security.py  Google OAuth, sessions, encryption, CSRF checks
  db.py                 user-scoped SQLAlchemy records
  schemas.py            validated API and AI contracts
  providers.py          retrying Google API client, Twilio transport
  intelligence.py       analysis, extraction, feedback and lifecycle evidence
  planning.py           validated and cached daily plans
  services.py           synchronization, outbox, scheduler, demo seed
backend/migrations/     versioned schema and Supabase access restrictions
backend/tests/          isolated API and provider-contract tests
frontend/tests/         browser workflow and mobile-layout tests
scripts/                Windows start/stop helpers
```

Memory currently connects email analyses, commitments and updates within Gmail threads and preserves source IDs, summaries, feedback, evidence and lifecycle history. It is not a general vector-search memory or cross-thread semantic graph. Risk labels reflect time remaining (overdue, under 24 hours, under 72 hours, low), not a calibrated predictive model.

## Tests and validation

From `backend`:

```sh
uv run pytest -q
uv run ruff check app tests
```

From `frontend`:

```sh
npm run build
npx playwright install chromium
# Start backend and frontend first, using the default local origins.
npm run test:e2e
```

Tests use fake accounts and mocked external responses. Browser tests exercise a running local demo and produce screenshots in ignored `frontend/test-results`. Backend tests cover isolation, CSRF, persistence, approval, timezone validation, PDF/TXT extraction, source deduplication, lifecycle history, token encryption/refresh, OAuth state/PKCE, Gmail pagination/404 recovery, Gemini validation and notification failure semantics.

The installed Starlette version currently emits a non-failing deprecation warning about its httpx test-client adapter. No warning is suppressed. The dependency lock files are part of the project; update them deliberately and rerun tests.

## Docker deployment

Docker was unavailable during development; the following files are provided but container execution remains unverified.

Copy `.env.example` to `.env`. For the **container demo**, change these values:

```dotenv
DEMO_MODE=true
DATABASE_URL=sqlite:////data/lifeguard.db
FRONTEND_URL=http://localhost:8080
PUBLIC_API_URL=http://localhost:8080
```

Then:

```sh
docker compose up --build -d
```

Open `http://localhost:8080`. The frontend Nginx proxy serves the built app and `/api`. Only the frontend loopback port is published; the API is private to the compose network. The demo database lives in a named volume. Containers run as non-root users.

For live deployment, configure the Supabase URL and provider secrets, set both public URLs to your HTTPS site origin, set `COOKIE_SECURE=true`, and run migrations before starting the backend:

```sh
docker compose build
docker compose run --rm backend /app/backend/.venv/bin/alembic upgrade head
docker compose up -d
```

Terminate TLS at a trusted reverse proxy in front of `127.0.0.1:8080`. Configure that proxy to avoid logging OAuth callback query strings. The included Nginx configuration adds a CSP, MIME/frame headers, a request body limit and basic per-IP API rate limiting. Verify these controls with your hosting topology. Configure database backups and restore tests separately.

**Run one backend process and one scheduler only.** Locks and APScheduler coordination are in-process; running multiple workers/replicas can race on synchronization and notifications. Horizontal scaling requires a separate worker/queue and distributed claims/locks first. Initial full-mailbox synchronization is synchronous and can take significant time/quota for large accounts; use a bounded background queue before operating at large mailbox or user scale.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `uv`, `node` or `npm` is not recognized | Install the prerequisites, then reopen the terminal. |
| PowerShell blocks `npm.ps1` | Use `npm.cmd` instead of `npm`. |
| Backend unavailable | Start the API from `backend`; check `http://localhost:8000/api/health`. |
| Port 8000 or 5173 is occupied | Reuse or stop your existing development server before starting another. |
| Untrusted request origin | Open `http://localhost:5173`; match `FRONTEND_URL` exactly. |
| Google `redirect_uri_mismatch` | Register `PUBLIC_API_URL` plus `/api/auth/callback` exactly, including scheme and port. |
| Google sign-in blocked during testing | Add your account as an OAuth test user and enable Gmail and Calendar APIs. |
| Live startup fails | Supply PostgreSQL, a valid encryption key, Google OAuth credentials and a Gemini key. |
| `table users already exists` | You may be migrating the auto-created demo database. Use a separate fresh database for live mode. |
| PDF has no extractable text | Use an unencrypted text-based PDF. OCR for scanned files is not included. |
| Notifications do not appear | Enable WhatsApp in Settings, enter a number and check the report hour/timezone. Demo has a **Run demo schedule** button. |
| `configuration_required` | Check Twilio credentials, sender and both approved template SIDs. |
| `delivery_unknown` | Inspect Twilio logs before resending; the first submission might have succeeded. |
| Demo changes disappear after signing in again | A new demo sign-in creates a new sample workspace. Keep the existing session to retain changes. |

With the Windows helper script, logs are in `.runtime/backend-error.log` and `.runtime/frontend-error.log`. With manual startup, read the terminal output. Logs, databases, local runtimes and `.env` are excluded from GitHub.

## Live acceptance checklist

- Migrate an isolated Supabase project and verify both backend account isolation and denied anonymous REST access.
- Complete OAuth in a real browser, verify token refresh, then revoke access and confirm reconnection behavior.
- Sync a small test mailbox twice; verify received/sent messages, no duplicates, checkpoint persistence, extracted dates and sender ownership.
- Send a follow-up message in the same thread with changed deadline/completion evidence and verify history and confirmation behavior.
- Test Gemini with adversarial source text; review outputs and quota/backoff behavior.
- Opt in a test WhatsApp recipient, verify template approval and actual receipt, then inspect provider delivery logs.
- Approve a calendar event and retry the same approval; verify only one event exists and conflict detection matches the calendar.
- Build/run both containers and verify HTTPS cookies, origin checks, restart persistence, migrations, monitoring and backup restore.

## Provider references

- [Google OAuth web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Gmail full and incremental synchronization](https://developers.google.com/workspace/gmail/api/guides/sync)
- [Google GenAI structured output](https://aistudio.google.com/docs/structured-output)
- [Gemini model availability](https://aistudio.google.com/docs/models/gemini-3.8-flash) and [deprecations](https://aistudio.google.com/docs/deprecations)
- [Twilio WhatsApp notification templates](https://www.twilio.com/docs/whatsapp/tutorial/send-whatsapp-notification-messages-templates)
