# LifeGuard AI notification setup: Telegram and WhatsApp

LifeGuard can send notifications through **Telegram only**, **WhatsApp only**, or **both**. Both are optional and independently controlled by each signed-in user. Telegram is the recommended no-per-message-cost option under normal Bot API rate limits. Twilio WhatsApp has usage charges and trial/sandbox restrictions. No third-party free pricing is guaranteed forever.

## 1. Update LifeGuard AI (Windows PowerShell)

First merge the notification pull request. In your existing repository folder, stop any running LifeGuard servers. Save or commit your own unrelated edits before switching branches. Update your local checkout:

```powershell
git switch main
git pull --ff-only
```

If this is a fresh checkout without a local `.env` file, copy the example **once**:

```powershell
Copy-Item .env.example .env
```

Do not overwrite an existing `.env`: it contains your working Google, Gemini, Supabase and encryption settings. Open `.env` in the project root in your local editor. Keep `DEMO_MODE=false` for real messages and `SCHEDULER_ENABLED=true` for automated reminders.

Back up your existing database first, then run these commands from the project root:

```powershell
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run alembic check
cd ../frontend
npm ci
cd ..
```

The new migration `0004` preserves old notification records as WhatsApp history and creates Telegram pairing records. Production requires the normal PostgreSQL migrations. For a disposable old demo SQLite database created by `create_all`, use a fresh demo database file after backing up any desired test data; do not apply the initial migrations over that unversioned database. Do not delete a real database.

If you use the original Windows workspace shortcut, start it again with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start.ps1
```

Otherwise start the backend and frontend in separate terminals, as described in README.md. When editing `.env` later, stop and restart the **backend** (and frontend if necessary). Settings are loaded at startup.

## 2. Telegram (recommended, free within standard rate limits)

### A. Create your bot

1. Open Telegram on your phone or desktop, and open the official [@BotFather](https://t.me/BotFather) chat. Verify the account is the official bot.
2. Send `/newbot`.
3. Enter a display name, for example `LifeGuard AI`.
4. Choose a unique username ending in `bot`, for example `LifeGuardYourNameBot` (if available).
5. BotFather supplies a Bot API token. Copy it into your local `.env`:

   ```dotenv
   TELEGRAM_BOT_TOKEN=your_actual_bot_token_from_botfather
   ```

   Do not paste the real token into chat, a frontend variable, a screenshot, or GitHub. Anyone who knows it can control the bot. If exposed, revoke/replace it through BotFather. Use a dedicated bot for LifeGuard; do not configure another webhook or update-polling application for the same bot.
6. Restart the backend. See the official [BotFather guide](https://core.telegram.org/bots/features#botfather). No Telegram chat ID or Telegram API ID/hash is required.

### B. Link your own Telegram account

1. Open LifeGuard AI, normally `http://localhost:5173`, and sign in.
2. Go to **Settings & integrations → Telegram connection**.
3. Click **Connect Telegram**. LifeGuard obtains the bot username from Telegram and generates a private, one-time connection link (expires after ten minutes).
4. Click **Open private Telegram bot**. Open Telegram and press **Start** in the bot's private chat. Do not share the connection link or use a group chat.
5. Return to LifeGuard and click **Check connection**. If it says not connected, wait a moment, press Start again and retry; if expired, generate a new link. No public webhook or tunnel is needed to link.
6. In **Notification preferences**, turn on **Enable Telegram notifications** and choose your report hour/timezone. Click **Save preferences**.
7. In the Telegram connection panel, click **Send test Telegram**. Check the bot chat on your phone. In **Notifications**, the status **API accepted** means Telegram accepted the message, not proof that your phone displayed it.

If your bot is blocked or the token changes to a different bot, disconnect/reconnect as needed. To stop Telegram messages, turn off Telegram and save, or click **Disconnect Telegram**. This does not change WhatsApp. Telegram uses generic alert messages only; private Gmail subjects, task titles and summaries stay in the dashboard. The app includes an HTTPS dashboard URL when configured; a local `localhost` URL is not usable from your phone.

## 3. WhatsApp (Twilio)

### A. New Twilio trial (Try out WhatsApp; tests and optional check-ins)

1. In Twilio Console, select **Try out WhatsApp**, verify your phone and send the join message shown in the console.
2. Select a preset template and click **Send message**. Open the **API** tab and copy the sender and the template's `content_sid` (starts HX). Use only values for your own Twilio account. The [trial API documentation](https://www.twilio.com/docs/usage/trials/try-out-whatsapp) specifies the supported request fields.
3. Set these entries in the existing repository-root local `.env`:

   ```dotenv
   TWILIO_TRIAL_MODE=true
   TWILIO_TRIAL_TEMPLATE_SID=your_trial_HX_template_sid
   TWILIO_SANDBOX_MODE=false
   TWILIO_ACCOUNT_SID=your_actual_account_sid
   TWILIO_AUTH_TOKEN=your_actual_auth_token
   TWILIO_WHATSAPP_FROM=whatsapp:+your_trial_sender
   ```

   Leave your other settings intact. Set `DEMO_MODE=false` to allow live tests. Keep credentials local and never commit them.
4. Restart the backend. In Settings, save your verified, joined phone number and turn on **Enable WhatsApp trial messages**. Click **Send test WhatsApp**, then verify receipt on the phone and check Notifications for delivery status.

**Limitation:** The new trial does not permit custom message bodies or template variables. A test delivers the selected Twilio preset (which may contain sample appointment or outage information). LifeGuard still pauses actual automatic WhatsApp alerts and reports in this mode; Telegram is independent.

#### Optional twice-daily Twilio check-ins

After verifying the actual template on your own phone, go to **Notification preferences**, enable WhatsApp trial messages and **Enable twice-daily Twilio check-ins**, set the daily report hour and timezone, and save. The setting is off by default. For example, with hour 8 and Asia/Kolkata, the scheduler attempts the preset at 08:00 and 20:00. The backend and scheduler must be running. The fixed template is **not an actual appointment, outage or inbox report**. Treat the sample only as a prompt to open LifeGuard and generate the manual digest. Do not opt in for somebody else's number or if the preset is confusing.

The installation is limited to one automatic preset submission attempt per rolling 12 hours, shared across all users because the Twilio account is shared. A missed slot is not replayed outside its scheduled hour; rate-limit errors and other failed submissions are not retried automatically. Delays can skip a slot to preserve the cap. Manual tests, joins and provider replies may use additional trial units. Quotas, session membership and trial expiry are controlled by Twilio; the app does not read remaining units. Turn off check-ins if you want to conserve the remaining balance. Disable the WhatsApp opt-in before changing templates or upgrading; review actual pricing and opt in again only if desired.

#### Manual WhatsApp digest (works without Twilio credits)

LifeGuard can prepare one custom report for manual sending using your synced inbox, task tracker and Google Calendar. This does not change trial restrictions or create any automatic messages.

1. In **Settings & integrations**, save your own international WhatsApp number. The Twilio test toggle can be on or off; manual sharing is independent of it and does not require Twilio credentials.
2. In **WhatsApp connection**, click **Prepare manual WhatsApp digest**, or open **Notifications** directly.
3. Click **Generate 12-hour digest**. The report contains the highest-scored critical email (or highest recent important email), a 12-hour inbox count, other important subjects, pending tasks prioritized by deadline, and events over the next 24 hours. An older critical email is explicitly labelled. The mailbox's last sync time is shown; a failed Calendar request is labelled unavailable. Long sections show a count of omitted entries; full details remain in LifeGuard.
4. Review the editable draft, remove any private information you do not want to share, then click **Share digest on WhatsApp** to open a short prefilled draft. The recipient is the saved number; verify the chat and press **Send** in WhatsApp. For longer or sensitive reports, use **Copy digest** and **Open WhatsApp chat**, then paste and send. The prefilled click-to-chat URL includes the message; copying separately avoids putting report text in a URL.
5. Repeat at the suggested times (default 08:00 and 20:00 in your settings timezone). These are manual check-ins, not a background schedule or delivery limit. No Twilio message is generated and manual shares are not included in provider delivery history. Demo mode generates synthetic drafts and does not open a real chat.

The existing **Send test WhatsApp** option still sends a fixed Twilio trial template and consumes the provider's trial quota. Keep it for occasional connection testing only.

### B. Legacy Sandbox test setup (not a permanent free service)

1. Sign in to [Twilio Console](https://console.twilio.com/). Copy the Account SID (starts `AC`) and Auth Token from your account dashboard.
2. In the legacy console, open **Messaging → Try it out → Send a WhatsApp message**, activate the WhatsApp Sandbox, and accept its terms. If you only have the new **Try out WhatsApp** trial, follow section A instead.
3. From your own WhatsApp phone, send the *exact* join message displayed in the Console (or scan its QR code). The legacy shared sandbox commonly uses `+14155238886`; use the sender shown by your console. Send a message to the sandbox to open an active 24-hour chat window.
4. Fill these values in your local `.env` (leave your Telegram and other settings intact):

   ```dotenv
   TWILIO_TRIAL_MODE=false
   TWILIO_SANDBOX_MODE=true
   TWILIO_ACCOUNT_SID=your_actual_account_sid
   TWILIO_AUTH_TOKEN=your_actual_auth_token
   TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
   TWILIO_DAILY_TEMPLATE_SID=
   TWILIO_ALERT_TEMPLATE_SID=
   ```

   Sandbox mode uses free-form text only in an open customer-service window. Sandbox membership expires after three days; you must rejoin. Trial quotas, geographic restrictions and Twilio prices may apply. For reliable scheduled delivery outside that window, use production templates.
5. Restart the backend. See Twilio's official [sandbox setup guide](https://www.twilio.com/docs/whatsapp/sandbox).
6. Sign in to LifeGuard. In **Settings & integrations → Notification preferences**, enter your own opted-in mobile number in international format (India: `+91` followed by your ten-digit number). Enable WhatsApp and save. Do not enter another person's number without their consent.
7. Open **WhatsApp connection** and select **Send test WhatsApp**. Check your phone. The Notifications page tracks Twilio's status; **Check WhatsApp delivery** refreshes eligible records. Twilio's Messaging Logs are also useful for troubleshooting.

### C. Production (scheduled WhatsApp reports)

1. Register an approved WhatsApp Business sender in Twilio and obtain recipient consent. Review the ongoing messaging cost before enabling production notifications.
2. Create daily and alert templates with Twilio's [Content Template Builder](https://www.twilio.com/docs/whatsapp/tutorial/send-whatsapp-notification-messages-templates). Both must accept one `{{1}}` text variable. Submit the real templates for approval. An example proposal is `LifeGuard AI notification: {{1}}. Open LifeGuard AI for details.` It is **not** pre-approved. Keep static text short and verify category/length limits. LifeGuard uses the alert template for connection tests.
3. Copy their approved Content SIDs (start `HX`) and update .env:

   ```dotenv
   TWILIO_TRIAL_MODE=false
   TWILIO_SANDBOX_MODE=false
   TWILIO_ACCOUNT_SID=your_actual_account_sid
   TWILIO_AUTH_TOKEN=your_actual_auth_token
   TWILIO_WHATSAPP_FROM=whatsapp:+your_registered_sender_number
   TWILIO_DAILY_TEMPLATE_SID=your_approved_HX_daily_sid
   TWILIO_ALERT_TEMPLATE_SID=your_approved_HX_alert_sid
   ```

4. Restart the backend and repeat the in-app settings/test steps. Verify real receipt before depending on scheduled messages. WhatsApp messages may contain private inbox summaries; enable only if you accept that disclosure.

## 4. Choose your notification channel

In **Settings & integrations → Notification preferences**:

| Desired mode | Telegram toggle | WhatsApp toggle |
| --- | --- | --- |
| Telegram only | On | Off |
| WhatsApp only | Off | On |
| Both | On | On |
| No external alerts | Off | Off |

The new Twilio trial sends only fixed sample templates: manual tests, or separately opted-in twice-daily check-ins. Actual automatic WhatsApp alerts remain disabled in trial mode. Click **Save preferences** after changing the toggles. Set your time zone (e.g. `Asia/Kolkata`), daily report hour (0–23), and critical/deadline reminder toggles. The scheduler checks each minute; existing critical email detection queues alerts during ingestion. Each enabled provider gets its own deduplicated outbox record for the same event. An error on one provider does not block the other's submission. Disabling a channel cancels its pending records without affecting the other channel; past history remains. A previously canceled event is not silently replayed when a channel is re-enabled.

To demonstrate without external messages, use `DEMO_MODE=true` in a separate demo configuration and select **Simulate Telegram connection**, save **Enable Telegram notifications**, and optionally enable a synthetic WhatsApp number. Send the simulated tests and choose **Run demo schedule** in Notifications. No provider calls will be made. Switch back to your separate live configuration when ready.

## 5. Troubleshooting

- **Telegram setup required:** Add `TELEGRAM_BOT_TOKEN` and restart. A configured badge means syntax is valid; clicking Connect checks actual credentials.
- **Telegram not linked:** Open the one-time link, press Start, and check connection. Use the private bot conversation; a single Telegram chat can link to only one LifeGuard account for a given bot. Disconnect the old account before linking another one.
- **Telegram error 401/403:** Check the token or unblock the bot; reconnect if needed. Error 409 while pairing usually means another polling client/webhook uses the bot; use a dedicated bot.
- **WhatsApp error 63015/63016:** Rejoin the correct sandbox and open the service window; for production, use your approved sender/templates.
- **Notifications not appearing:** Confirm settings are saved, the backend and scheduler are running, and the selected channel is configured/linked. Check the chosen time zone and hour. Test each channel separately.
- **Pending/ambiguous delivery:** Do not repeatedly click Send test. For Telegram, look in the private chat; for WhatsApp, check Twilio logs. A timeout or malformed successful response may have sent a message already. API acceptance is not a guarantee of phone receipt.

Never share real credentials. The project has mocked integration tests; real provider delivery requires your own configured account and verification.
