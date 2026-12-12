# LifeGuard AI engineering requirements

Build a functional FastAPI + React/TypeScript application, with local demo mode and Supabase PostgreSQL production storage. Integrate Google OAuth, Gmail, Calendar, Google GenAI, Twilio WhatsApp, APScheduler and PyMuPDF. Never commit secrets or log private content. Encrypt OAuth credentials, scope every record to its user, validate AI output, and treat all source content as untrusted. Calendar writes require explicit approval; email follow-ups are drafts only. Default timezone: Asia/Kolkata.

Keep backend modules in backend/app, frontend in frontend/src, migrations in backend/migrations, and tests in backend/tests. Maintain PLAN.md with honest verification and remaining limitations. Use deterministic mocks for external services in tests. Do not claim live integrations are verified without credentials. No autonomous agent delegation is required.
