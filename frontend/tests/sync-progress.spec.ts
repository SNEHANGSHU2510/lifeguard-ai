import { test, expect } from "@playwright/test";

test("sync stays responsive, shows progress, and renders saved email without a reload", async ({
  page,
}) => {
  let phase = "idle";
  let saved = 0;
  const preferences = {
    timezone: "Asia/Kolkata",
    daily_hour: 8,
    telegram_enabled: false,
    whatsapp_enabled: false,
    whatsapp_number: "",
    critical_alerts: true,
    deadline_reminders: true,
  };
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.clock.install();
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    let body: unknown;
    if (path === "/api/health") body = { status: "ok", demo: false };
    else if (path === "/api/me")
      body = {
        id: "test-user",
        name: "Test User",
        email: "test@example.com",
        demo: false,
        preferences,
        synced_at: phase === "completed" ? "2026-12-16T10:00:00Z" : null,
        sync_error: null,
        telegram_setup: {
          configured: false,
          linked: false,
          pending: false,
          missing: ["TELEGRAM_BOT_TOKEN"],
          mode: "live",
        },
        whatsapp_setup: {
          mode: "production",
          configured: false,
          missing: ["TWILIO_AUTH_TOKEN"],
          sender: null,
        },
        integrations: {
          google: "connected",
          gemini: "configured",
          telegram: "missing",
          whatsapp: "missing",
        },
      };
    else if (path === "/api/dashboard")
      body = {
        emails: saved
          ? [
              {
                id: "email-1",
                subject: "Newly analyzed email",
                sender: "sender@example.com",
                direction: "received",
                received_at: "2026-12-16T10:00:00Z",
                feedback: null,
                analysis: {
                  score: 70,
                  base_score: 70,
                  category: "High",
                  summary: "A new real-data result would appear here.",
                  reason: "Required action",
                  promotional: false,
                },
              },
            ]
          : [],
        items: [],
        plan: [],
        plan_source: "deadline ranking",
        notifications: [],
        stats: {
          emails: saved,
          critical: 0,
          pending: 0,
          completed: 0,
          overdue: 0,
        },
        activity: [],
      };
    else if (path === "/api/sync/status")
      body = {
        synced_at: phase === "completed" ? "2026-12-16T10:00:00Z" : null,
        error: null,
        email_count: saved,
        progress: {
          status: phase,
          stage: phase === "running" ? "analyzing" : phase,
          processed: saved,
          total: 2,
          remaining: 0,
        },
      };
    else if (path === "/api/sync") {
      phase = "running";
      body = { started: true, status: "queued", demo: false };
    } else throw new Error(`Unexpected API call: ${path}`);
    await route.fulfill({
      status: path === "/api/sync" ? 202 : 200,
      contentType: "application/json",
      body: JSON.stringify(body),
    });
  });
  await page.goto("/");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.screenshot({
    path: "test-results/refined-desktop-light.png",
    fullPage: true,
  });
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await page.screenshot({
    path: "test-results/refined-desktop-dark.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.locator(".sidebar")).toHaveClass(/open/);
  await page.getByRole("button", { name: "Overview", exact: true }).click();
  await page.screenshot({
    path: "test-results/refined-mobile-dark.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(
    page.getByText("Your first inbox sync has not completed.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.getByText("No tasks yet", { exact: true })).toBeVisible();
  await expect(page.getByText("All caught up.", { exact: false })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Sync inbox", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Syncing…", exact: true }),
  ).toBeDisabled();
  await expect(
    page.getByText("Analyzing emails: 0 of 2 saved.", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Settings & integrations" }).click();
  await page.getByLabel("Timezone", { exact: true }).fill("Europe/London");
  saved = 1;
  await page.clock.runFor(3100);
  await expect(
    page.getByText("Analyzing emails: 1 of 2 saved.", { exact: false }),
  ).toBeVisible();
  await expect(page.getByLabel("Timezone", { exact: true })).toHaveValue(
    "Europe/London",
  );
  await page
    .getByRole("button", { name: "Intelligent inbox", exact: false })
    .first()
    .click();
  await expect(
    page.getByText("Newly analyzed email", { exact: true }),
  ).toBeVisible();
  phase = "completed";
  await page.clock.runFor(3100);
  await expect(
    page.getByRole("button", { name: "Sync inbox", exact: true }),
  ).toBeEnabled();
  expect(errors).toEqual([]);
});
