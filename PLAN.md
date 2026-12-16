# LifeGuard AI implementation roadmap

Tagline: Your life. Your priorities. Nothing forgotten.

## Architecture
FastAPI JSON API; SQLAlchemy persistence (SQLite only for credential-free demo, PostgreSQL/Supabase for live); encrypted Google refresh tokens; opaque server-side sessions with HttpOnly cookies; React/Vite/Tailwind dashboard; structured Pydantic AI analyses; persistent responsibilities, commitments, feedback and notification outbox. One scheduler process coordinates synchronization and notification jobs. OAuth scopes limit email access to read-only. Calendar writes are individually approved.

## Phases
- [x] 1. Initialize backend, frontend and tooling.
- [x] 2. Database schema, migrations, Google OAuth and user isolation implemented; live Google/Supabase acceptance pending.
- [x] 3. Incremental Gmail sync, pagination, stale-history recovery and deduplication implemented and mock-tested.
- [x] 4. Validated AI contracts, scoring, summaries, explanations and extraction; Gemini contract mock-tested.
- [x] 5. Responsibility and PromiseKeeper lifecycle tracking with persistent status, owners, evidence and risk labels.
- [x] 6. Same-thread context, deadline history and completion confirmation; general cross-thread semantic memory deferred.
- [x] 7. WhatsApp outbox, bounded retry behavior, timezone-aware scheduling and opt-in preferences; live delivery pending.
- [x] 8. Calendar approval/idempotency/conflicts and PDF/text analysis; real Calendar acceptance pending.
- [x] 9. Responsive dashboard, analytics, search, themes, source details and settings; browser-tested.
- [x] 10. Explicit feedback-based sender importance adaptation; bounded heuristic rather than model training.
- [x] 11. Application security controls, tests and fixes; hosted security and provider acceptance pending.
- [x] 12. Docker files and complete setup/deployment documentation written; container execution pending Docker availability.

Checked phases mean implementation is present, not that external production integrations have been verified.

## Environment inspection
Workspace initially empty. Python, Node, npm, Git and Docker were not on PATH. Installed uv in `.tools`, uv-managed Python 3.12, a backend virtual environment, and portable Node 22 in `.tools`. Dependency lock files committed to project files. Git/Docker remain unavailable. Live provider verification requires user credentials and provider configuration.

## Verification performed (13 December 2026, Asia/Kolkata)
- Backend: 21 Pytest tests passed. Includes PDF parsing, authorization/isolation, CSRF, persistent changes, feedback, consent, outbox deduplication, thread-scoped history, OAuth state/PKCE, encryption/refresh, Gemini schema contracts, AI plan ID validation and WhatsApp timeout/rate-limit semantics.
- Frontend: final TypeScript check and Vite production build passed. Chart code is lazy-loaded; main bundle 269.70 kB and chart chunk 424.61 kB before gzip, with no chunk-size warning.
- Browser: 2 Playwright tests passed against the running application (desktop workflow and 390px mobile navigation/layout). Screenshot inspection performed.
- Database: fresh SQLite Alembic upgrade through 0002 and schema drift check passed. A pre-existing auto-created demo database correctly rejected the initial migration; its current schema was verified and stamped locally. README separates demo bootstrap from production migrations.
- Static checks: final Ruff check passed. Python and frontend sources formatted. npm dependency audit reported zero vulnerabilities at installation time.
- Fixed during verification: invalid IANA timezone returned an internal error; frontend syntax error; sidebar controls overflowed short viewports; calendar demo additions did not appear on subsequent calendar reads; modal state changes repeatedly reset focus.

## Remaining acceptance and limitations
- No real Google, Gemini, Supabase or Twilio account was configured or contacted for application data. Provider tests use mocks; credentials/setup steps and live acceptance checklist are in README.md.
- Docker build/run and PostgreSQL RLS execution were not tested locally (Docker/PostgreSQL unavailable).
- One backend process only. Distributed workers/locks, background ingestion queue and large-mailbox optimization remain deployment extensions.
- Memory is scoped to Gmail threads, not arbitrary cross-thread semantic matching. Demo extraction supports simple action keywords and explicit ISO timestamps; live extraction uses Gemini.
- Completion requires user confirmation; follow-ups are copyable drafts only. Existing calendar events are not automatically updated when deadlines change.
- Twilio acceptance is not a delivery receipt; webhook callbacks are not implemented. Ambiguous deliveries and crash-left `sending` entries require manual reconciliation to avoid duplicates.
- PDF OCR is not included. Binary files are discarded after parsing; extracted text is retained until account deletion.
- Non-failing Starlette/httpx test-client deprecation warning remains visible.

## Handoff
The final backend and frontend were restarted with the tested code and left running at http://localhost:5173. Start/stop scripts, .env.example, dependency locks, migrations, Dockerfiles, compose.yaml, README.md and AGENTS.md are present. No external credentials were requested or stored. Desktop and mobile screenshots are available under the ignored frontend/test-results directory.

## Live-default and GitHub follow-up
- **16 December 2026 — zero-results diagnosis:** live Gmail retrieval succeeded, but constrained Gemini generation rejected the original schema as too complex. The configured 3.8 Flash model additionally returned 503 high-demand / 504 deadline errors. Simplified only the provider generation schema while retaining full local Pydantic validation; switched the default and ignored local configuration to the tested `gemini-3.1-flash-lite` model.
- **Live result verified:** one real message plus a subsequent three-message batch were analyzed and saved to Supabase (4 emails total). No responsibilities were extracted from those four messages. The recent mailbox scan found roughly 600 messages; no private contents or tokens were printed.
- **Sync responsiveness:** manual sync now returns HTTP 202 and runs in one background worker. Duplicate account jobs are suppressed. Each batch processes up to 10 unseen emails; successful analyses appear without waiting for the entire mailbox. Progress/status polling runs every three seconds and does not block navigation. Unfinished batches preserve the Gmail checkpoint for retry.
- **Honest empty states:** an unprocessed inbox shows first-sync instructions, stage/progress and safe service-specific errors. Zero tasks show an em dash / "No tasks yet" instead of 100% completed. The plan no longer claims "All caught up" before analysis.
- Validation: 32 backend tests, Ruff and frontend production build passed. Playwright sync-progress regression passed: background sync stays navigable, saved emails appear without reload, and unsaved settings survive status refresh. Provider calls in automated tests are mocked; the live analysis evidence above is separate.
- Recent-email sync update: default initial/recovery window is 30 days; incremental history is reconciled with the recent window on each sync. Recent threads are prioritized while preserving message chronology within a thread. Already analyzed messages remain deduplicated, queued syncs reload the latest checkpoint, and new analyses invalidate the cached plan.
- Dashboard polls user-scoped sync status every 10 seconds and refreshes on new saved emails, completion timestamps or errors, in addition to five-minute refresh and immediate manual-sync completion refresh. Backend tests cover recent query, ordering, deduplication, failure checkpoint retention and user isolation. All 28 backend tests and the production frontend build pass. Live sync completion after this change remains to be observed.
- Added five-minute automatic dashboard refresh while signed in, including the open Calendar view. Preserves unsaved preferences, drafts, filters and dialogs; prevents overlapping refresh requests and clears the timer on logout/unmount. TypeScript check and production build passed; five-minute runtime timing has not been browser-tested.
- User requested live mode as the main application, plus GitHub publication and clearer documentation.
- Live mode is now the default; a safe setup screen lists missing configuration instead of exposing demo sign-in. The original demo remains an explicit development/test option.
- Created ignored local `.env` with live mode and a generated encryption key. No real provider credentials have been supplied or verified.
- Expanded README with feature descriptions, navigation, live onboarding, variable tables, architecture and troubleshooting.
- Repository already exists at https://github.com/SNEHANGSHU2510/lifeguard-ai on branch main. Existing public visibility is preserved.
- Backend verification: 22 tests passed, including a setup-status test that verifies no secret values are returned.
- Final live-default verification: production frontend build passed; live setup Playwright test passed. Local health reports configuration_required with demo=false. DATABASE_URL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GEMINI_API_KEY remain missing. No real email processing or WhatsApp delivery is claimed.

### Live connection progress
- Gemini accepted the configured API key and returned the configured model in its model listing. Generation remains untested.
- Supabase session-pooler connection succeeded; Alembic migrations through head applied successfully and schema drift check passed.
- Moved the live-service configuration guard to API startup so database migrations do not require unrelated Google OAuth credentials. All 22 backend tests and Ruff pass after the change.
- Google OAuth client ID and client secret remain missing. Gmail, Calendar and Twilio are not verified. Secrets remain in ignored local .env only.

### OAuth callback fix (14 December 2026)
- Google credentials are now present and Google returned an authorization code after consent.
- Callback failed during ID-token validation: the local clock was three seconds behind the token issue time. Added a bounded 30-second clock-skew allowance to Google's verifier; signature, audience, issuer and expiry validation remain enabled.
- Invalid identity tokens now produce a sanitized, actionable 400 response rather than an unhandled internal error.
- All 24 backend tests pass, including callback session creation and rejection of invalid tokens. Browser sign-in must be restarted with a fresh OAuth state/code to verify the live fix. Gmail ingestion and Calendar/WhatsApp operations remain unverified.

### Visual refinement (17 December 2026)
- Refined the shared app surfaces using Apple's website as a visual reference: neutral canvas, stronger typography, generous spacing, pill controls, translucent navigation and restrained page/modal transitions. Existing integration behavior is preserved.
- Night mode now follows system preference until manually selected; explicit choice persists across reloads. Theme initializes before React to avoid a light-theme flash. Theme controls are available at sign-in and in the workspace. Reduced-motion preferences disable transitions; reduced-transparency preferences use opaque navigation.
- Verification: production TypeScript/Vite build passed. Mocked Playwright regression verified desktop light/dark, system preference, persisted selection, mobile drawer/no horizontal overflow at 390px, and sync progress with unsaved preferences preserved. Desktop and mobile screenshots were visually reviewed. No new live-provider verification is claimed for this styling change.

### Login refinement (17 December 2026)
- Replaced the decorative orbit layout with an editorial forest-green introduction and focused Google sign-in panel. Added a recognizable Google mark, clear permission explanation, restrained type hierarchy and responsive sign-in-first mobile layout. Existing live/demo authentication actions remain unchanged.
- Verified production build and two mocked Playwright regressions (sign-in and sync). Sign-in checks cover light/dark rendering, 390px overflow, visible mobile sign-in and navigation to the Google authorization endpoint. Reviewed desktop and mobile screenshots; OAuth provider exchange itself was not rerun for this visual change.

### 3D identity (17 December 2026)
- Generated a transparent emerald shield with a silver check mark using the built-in image-generation tool. Workspace asset and full generation prompt are stored in frontend/public/brand.
- Applied the mark to sign-in, sidebar, setup, loading, favicon and Apple touch icon. Kept contextual security icons distinct from branding. Production build and both sign-in/sync browser regressions passed; reviewed rendered dark sign-in screenshot. Source PNG remains approximately 1.3 MB; no new live-integration validation was necessary for this asset change.

### Hero and dimensional workspace redesign (17 December 2026)
- Replaced the sign-in layout with a complete hero page: dimensional logo composition, Google sign-in, product features, workflow explanation and copyright/author footer. Author name supplied by the user: Snehangshu De. Copyright year follows the current year.
- Added shared raised buttons, pressed states, beveled cards, depth shadows, page entrance transitions and restrained hero animation. Light/dark themes are preserved. Reduced-motion disables animation and smooth scrolling; reduced-transparency makes floating labels opaque.
- Redesigned workspace views: overview hero, inbox toolbar/filter surface, grouped responsibility and promise boards, calendar agenda, two-column document workspace, notification cards, analytics composition meters and grouped settings forms. Summaries/counts derive from existing API data. Failed notifications now use the failure badge rather than the success color.
- Verification: production build passed; three deterministic Playwright tests passed. All nine app pages checked at 1440px and 390px, task completion moves items between board columns, unmatched search has an empty state, Google sign-in navigates to the authorization endpoint, and sync still preserves unsaved preferences. Reviewed hero, board and mobile settings screenshots. Provider integrations were mocked for these UI checks; no new live-provider verification is claimed.

### Revolving hero features (17 December 2026)
- Expanded the hero from two decorative labels to six linked feature cards: email intelligence, responsibilities, promises, calendar, documents and reminders. Each links to a matching explanation of existing capabilities; this change does not add new backend integrations.
- Cards move upright around an elliptical CSS motion path over 36 seconds. Hover/focus pauses the orbit, an explicit pause/resume control is provided, and reduced-motion uses a static arrangement. Mobile uses smaller cards and a narrower orbit.
- Verification: production build and sign-in Playwright test passed. Test checks six cards, actual position changes, pause/resume, reduced-motion, mobile overflow and Google sign-in handoff. Desktop/mobile dark screenshots reviewed. External calls remain mocked for UI verification.

### Hero navigation buttons (17 December 2026)
- Styled The experience and How it works anchors as raised 3D controls with beveled edges, layered shadows, hover lift and pressed feedback. Section destinations, keyboard focus, theme support and existing mobile navigation visibility are preserved. Reduced-motion disables the movement. Production build passed.

### Twilio WhatsApp completion (17 December 2026)
- Connected the existing sandbox/production transport and migration 0003 to the app's integration status, opt-in test endpoint, scheduler delivery reconciliation and notification history. Sandbox mode is now documented in `.env.example`; production continues to require approved daily/alert templates. No new external dependency is required.
- Test messages use only the saved opted-in number and fixed non-private copy, with a one-minute per-user limit. Manual demo/test dispatch and delivery refresh are user-scoped. Pending messages are canceled on opt-out or recipient change, and queued alerts respect current alert preferences. All provider responses keep only numeric diagnostic codes; secrets and raw provider content are excluded from client responses and logs.
- Status reconciliation uses authenticated read-only Twilio message lookups (up to ten per run, one-minute spacing, seven-day window), not public webhooks. Only definitive 429 responses can retry automatically; timeouts, 408/5xx and malformed submission successes remain ambiguous. One API/scheduler process is still required. Confirm actual receipt before relying on reminders.
- Verification: all 47 backend tests passed, including 15 new mocked/configuration/consent/delivery tests. Ruff checks on touched Python files and the production TypeScript/Vite build passed. Updated the existing Playwright fixtures and demo workflow to exercise the connection test; browser execution was blocked by missing Chromium binaries and a 403 downloading Playwright Chromium. No live Twilio account credentials, approved templates or recipient were available, so no live delivery was attempted or verified.

### Independent Telegram and WhatsApp channels (17 December 2026)
- Added a free-within-standard-limits Telegram Bot API option alongside the existing Twilio WhatsApp integration. Settings has independent opt-in toggles, connection panels and separate test buttons. Scheduler and critical-email ingestion enqueue one deduplicated record per enabled channel, with independent failure states. Existing notifications migrate as WhatsApp history under revision 0004.
- Telegram uses a private `/start` connection link with a single-use random code, hashed at rest and expiring after ten minutes. Authenticated manual polling processes only private-chat sender matches; a chat cannot be connected to two LifeGuard accounts for the same bot. The token is server-side, no raw provider errors are returned, and Telegram alert bodies deliberately contain no private inbox or task content. Disconnect cancels only the Telegram outbox and deletes the pairing. API acceptance is not proof of device delivery/read. A dedicated bot with no competing webhook or poller and one API/scheduler process are required.
- Added Windows-friendly step-by-step [notification setup](docs/notification-setup.md), with channel selection, BotFather, Twilio sandbox/production, database upgrade, privacy and troubleshooting instructions.
- Verification: 64 backend tests passed (17 additional Telegram/routing tests), touched Python lint passed, TypeScript/Vite production build passed, and SQLite migration 0003→0004 and schema drift check passed. Updated deterministic Playwright fixtures and demo workflow; browser runtime remains unavailable in this environment (Chromium download previously blocked). No real Telegram or Twilio account token or recipient was configured, so real delivery is not verified. Telegram's free pricing is subject to provider limits and change.

### New Twilio Try out WhatsApp trial (17 December 2026)
- Added explicit trial mode with a server-side preset Content SID; sends only From, To and ContentSid for the existing consent-checked manual test action. No free-form text or ContentVariables are submitted. Trial settings are mutually exclusive with legacy sandbox mode.
- Automatic WhatsApp reports/alerts are suppressed during trial mode; pending automatic WhatsApp messages are canceled on dispatch, while Telegram still schedules independently. The UI and setup docs distinguish manual trial tests from actual scheduled alerts. No new migration or dependency is required.
- Verification: 67 backend tests passed (including three new trial-specific tests), touched Python lint passed, TypeScript/Vite production build passed. Live account credentials were not used and app-to-phone delivery remains unverified.

### Manual WhatsApp consolidated digest (17 December 2026)
- Added an independent Notifications-panel manual composer with a Settings shortcut. It refreshes authenticated dashboard, Calendar and identity data, then locally formats the last 12 hours of received mail, highest-priority email summary, other important subjects, pending tasks and deadlines, and next 24 hours of events. Lists are bounded with omitted counts; stale mail and unavailable calendar information are labelled.
- Preview is editable. Copying/pasting or explicitly opening a short WhatsApp click-to-chat draft uses the saved international recipient; no provider submission or delivery-history claim is made. Longer messages use a copy/open-chat fallback. The draft URL contains report text (disclosed in UI); copy separately for privacy. Demo only allows copying sample data. Suggested check-ins are 12 hours apart (default 08:00/20:00), not automatic sends. Twilio trial tests and Telegram remain unchanged; no new backend dependencies or migrations.
- Verification: four deterministic frontend digest tests passed, TypeScript/Vite production build passed, Playwright suite discovery passed and demo workflow assertions were added. End-to-end execution is blocked by missing Chromium binaries; real WhatsApp sharing or Twilio delivery was not attempted.

### Opt-in, quota-limited Twilio trial check-ins (17 December 2026)
- Added a per-user, default-off trial check-in preference. At the saved report hour and 12 hours later, the scheduler may send only the configured Twilio preset; it never submits private digest content or pretends the sample is a real appointment, outage, email or event. Actual trial WhatsApp alerts remain disabled. Manual digest sharing and Telegram are unaffected.
- Reuses the existing outbox and JSON preferences, no migration or dependency. One automatic attempt per rolling 12 hours across the shared installation is enforced with existing retained attempt records and single-process dispatch lock, including failures, timezone/hour changes and multiple users. Old slots are canceled rather than caught up; no automatic trial reminder retry. Changing the recipient or opting out clears consent and cancels pending reminders. Manual tests and join/reply traffic remain outside this cap; Twilio determines free quota and expiry.
- Verification: 72 backend tests passed (five new tests covering payload, dedupe/rolling cap, missed slots, 429/no-retry, opt-out/recipient change and configuration), Ruff passed, four frontend unit tests and production build passed. No live send or browser end-to-end execution was performed; users must verify the sample and receipt on their own phones.

### Sign-in return-to-landing diagnosis and recovery (17 December 2026)
- A failed earlier migration and the new notification schema are a plausible cause of the reported login loop, but the user's live database and browser cookie state have not been inspected. The previous frontend silently swallowed both identity and dashboard errors.
- Live startup now reads the current Alembic revision before enabling the API, rejects outdated/unreachable databases with actionable, sanitized health errors, and never upgrades or resets a live database automatically. Demo mode is unchanged.
- OAuth retains its verified state, PKCE, encrypted tokens and HttpOnly session cookie. A non-secret callback fragment distinguishes a missing session immediately after sign-in from a normal logged-out view; it is removed after loading the workspace. The frontend only treats an identity 401 as signed out; database, network and dashboard failures get retry guidance. Added the Windows virtual-environment Alembic command to troubleshooting.
- Verification: 75 backend tests passed (including read-only migration checks and mocked OAuth callback to authenticated dashboard), touched Python Ruff checks passed, four frontend unit tests passed, production frontend build and nine Playwright test discovery passed. Added three mocked browser regression cases; Chromium execution is still unavailable. Live Google sign-in and the user's actual database were not verified.
