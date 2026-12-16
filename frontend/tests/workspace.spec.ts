import { test, expect } from "@playwright/test";

test("demo inbox, task persistence, feedback, document extraction and settings", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByRole("button", { name: "Explore the live demo" }).click();
  await expect(
    page.getByRole("heading", { name: "A little clarity for your day." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Refresh plan" }).click();
  await expect(page.getByText("Plan source: demo rules")).toBeVisible();
  await page.screenshot({
    path: "test-results/overview-desktop.png",
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Intelligent inbox", exact: false })
    .first()
    .click();
  await page.getByRole("textbox", { name: "Search inbox" }).fill("invoice");
  await page
    .getByRole("button")
    .filter({ hasText: "Invoice payment reminder" })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("slider", { name: "Importance feedback" }).fill("50");
  await page.getByRole("button", { name: "Teach LifeGuard" }).click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page
    .getByRole("button", { name: "Responsibilities", exact: true })
    .click();
  await page
    .getByRole("button", {
      name: "Complete Invoice payment reminder",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("button", { name: "Reopen Invoice payment reminder" }),
  ).toBeVisible();
  await page.reload();
  await page
    .getByRole("button", { name: "Responsibilities", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Reopen Invoice payment reminder" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Documents", exact: true }).click();
  await page.locator("input[type=file]").setInputFiles({
    name: "registration.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Please complete registration. Deadline 2027-01-10T12:00:00+05:30.",
    ),
  });
  await expect(
    page.getByRole("button").filter({ hasText: "registration.txt" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Calendar", exact: true }).click();
  await expect(page.getByText("Overlapping events")).toBeVisible();
  await page
    .getByRole("button", { name: "Review calendar event", exact: false })
    .first()
    .click();
  await page.getByRole("button", { name: "Approve & add event" }).click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.getByRole("button", { name: "Settings & integrations" }).click();
  await page
    .getByRole("button", { name: "Simulate Telegram connection" })
    .click();
  await expect(page.getByLabel("Enable Telegram notifications")).toBeEnabled();
  await page.getByLabel("Enable Telegram notifications").check();
  await page.getByLabel("WhatsApp number").fill("+919876543210");
  await page.getByLabel("Daily report hour").fill("0");
  await page.getByLabel("Enable WhatsApp notifications").check();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByRole("status")).toContainText("Preferences saved");
  await page.getByRole("button", { name: "Simulate test message" }).click();
  await expect(page.getByRole("status")).toContainText("Test recorded");
  await page.getByRole("button", { name: "Simulate Telegram test" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Telegram test recorded",
  );
  await page
    .getByRole("button", { name: "Notifications", exact: true })
    .click();
  await page.getByRole("button", { name: "Generate 12-hour digest" }).click();
  await expect(page.getByLabel("Review or edit your message")).toHaveValue(
    /LifeGuard AI.*12-hour digest/,
  );
  await expect(page.getByLabel("Review or edit your message")).toHaveValue(
    /TASKS & DEADLINES/,
  );
  await expect(page.getByRole("button", { name: "Copy digest" })).toBeEnabled();
  await expect(
    page.getByRole("button", { name: "Share digest on WhatsApp" }),
  ).toHaveCount(0);
  await expect(
    page.getByText("WhatsApp connection test", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Telegram connection test", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Run demo schedule" }).click();
  await expect(
    page.getByText("simulated", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  expect(errors).toEqual([]);
});

test("mobile navigation and layout", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Explore the live demo" }).click();
  await expect(
    page.getByRole("heading", { name: "A little clarity for your day." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: "test-results/overview-mobile.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Open menu" }).click();
  await page
    .getByRole("button", { name: "PromiseKeeper", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Good intentions. Kept promises." }),
  ).toBeVisible();
});
