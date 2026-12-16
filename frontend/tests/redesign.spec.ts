import { test, expect } from "@playwright/test";

test("redesigned pages render real-shaped data and keep task and calendar controls", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "light" });
  const preferences = {
    timezone: "Asia/Kolkata",
    daily_hour: 8,
    telegram_enabled: false,
    whatsapp_enabled: false,
    whatsapp_number: "",
    critical_alerts: true,
    deadline_reminders: true,
  };
  const items = [
    {
      id: "task1",
      kind: "responsibility",
      title: "Review the project proposal",
      owner: "test@example.com",
      status: "pending",
      risk: "overdue",
    },
    {
      id: "task2",
      kind: "responsibility",
      title: "Prepare the design review",
      owner: "test@example.com",
      status: "pending",
      risk: "normal",
    },
    {
      id: "promise1",
      kind: "commitment",
      title: "Share the revised presentation",
      owner: "test@example.com",
      status: "pending",
      risk: "normal",
    },
  ].map((i) => ({
    ...i,
    deadline: "2026-12-20T10:00:00Z",
    evidence: "Synthetic test evidence",
    confidence: 0.9,
    history: [],
    source_id: "email1",
    calendar_id: null,
  }));
  const emails = [
    {
      id: "email1",
      subject: "Project proposal for review",
      sender: "Colleague <colleague@example.com>",
      direction: "received",
      received_at: "2026-12-17T10:00:00Z",
      feedback: null,
      analysis: {
        score: 80,
        base_score: 80,
        category: "High",
        summary: "Please review the proposal before the meeting.",
        reason: "Upcoming review",
        promotional: false,
      },
    },
    {
      id: "doc1",
      subject: "Planning notes.pdf",
      sender: "Document upload",
      direction: "document",
      received_at: "2026-12-17T10:00:00Z",
      feedback: null,
      analysis: {
        score: 50,
        base_score: 50,
        category: "Moderate",
        summary: "Project next steps",
        reason: "Actions identified",
        promotional: false,
      },
    },
  ];
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    let body: unknown = {};
    if (path === "/api/health") body = { status: "ok", demo: false };
    else if (path === "/api/me")
      body = {
        id: "test",
        name: "Test User",
        email: "test@example.com",
        demo: false,
        preferences,
        synced_at: "2026-12-17T10:00:00Z",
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
        emails,
        items,
        plan: [],
        plan_source: "deadline ranking",
        notifications: [
          {
            id: "n1",
            kind: "daily",
            channel: "whatsapp",
            body: "Three responsibilities need review.",
            status: "failed",
            created_at: "2026-12-17T10:00:00Z",
            attempts: 1,
          },
        ],
        stats: {
          emails: 2,
          critical: 0,
          pending: items.filter((i) => i.status !== "completed").length,
          completed: items.filter((i) => i.status === "completed").length,
          overdue: 1,
        },
        activity: [
          { day: "Mon", emails: 1 },
          { day: "Tue", emails: 2 },
        ],
      };
    else if (path === "/api/sync/status")
      body = {
        synced_at: "2026-12-17T10:00:00Z",
        error: null,
        email_count: 2,
        progress: {
          status: "completed",
          stage: "completed",
          processed: 2,
          total: 2,
          remaining: 0,
        },
      };
    else if (path === "/api/calendar")
      body = {
        events: [
          {
            id: "event1",
            summary: "Design review",
            start: { dateTime: "2026-12-20T11:00:00Z" },
            end: { dateTime: "2026-12-20T12:00:00Z" },
          },
        ],
        conflicts: [],
        demo: false,
      };
    else if (
      path === "/api/items/task2" &&
      route.request().method() === "PATCH"
    ) {
      items[1].status = route.request().postDataJSON().status;
      body = { ok: true };
    } else throw new Error(`Unexpected API call: ${path}`);
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(body),
    });
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const pages = [
    "Overview",
    "Intelligent inbox",
    "Responsibilities",
    "PromiseKeeper",
    "Calendar",
    "Documents",
    "Notifications",
    "Analytics",
    "Settings",
  ];
  for (const name of pages) {
    await page
      .getByRole("button", {
        name: name === "Settings" ? "Settings & integrations" : name,
        exact: name !== "Intelligent inbox",
      })
      .first()
      .click();
    await expect(page.locator(".content")).toHaveAttribute("data-page", name);
    if (name === "Calendar")
      await expect(
        page.getByText("Design review", { exact: true }),
      ).toBeVisible();
    if (name === "Analytics")
      await expect(page.getByText("Inbox composition")).toBeVisible();
    await page.screenshot({
      path: `test-results/pages/${name.replaceAll(" ", "-")}.png`,
      fullPage: true,
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  }
  await page
    .getByRole("button", { name: "Responsibilities", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Complete Prepare the design review" })
    .click();
  await expect(
    page.getByRole("button", { name: "Reopen Prepare the design review" }),
  ).toBeVisible();
  await page.getByLabel("Search tasks").fill("does not exist");
  await expect(page.getByText("No matching items.")).toHaveCount(3);
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of pages) {
    await page.getByRole("button", { name: "Open menu" }).click();
    await page
      .getByRole("button", {
        name: name === "Settings" ? "Settings & integrations" : name,
        exact: name !== "Intelligent inbox",
      })
      .first()
      .click();
    await expect(page.locator(".content")).toHaveAttribute("data-page", name);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      name,
    ).toBe(true);
    await page.screenshot({
      path: `test-results/pages/mobile-${name.replaceAll(" ", "-")}.png`,
      fullPage: true,
    });
  }
  expect(errors).toEqual([]);
});
