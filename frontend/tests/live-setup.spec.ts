import { test, expect } from "@playwright/test";

test("live setup never presents sample accounts or reports a connection", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/health");
  const health = await response.json();
  test.skip(
    health.status !== "configuration_required",
    "Only applies before live credentials are configured",
  );
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Connect your services." }),
  ).toBeVisible();
  await expect(page.getByText("LIVE MODE", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Explore the live demo" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toHaveCount(0);
  expect(health.demo).toBe(false);
  expect((await request.post("/api/auth/demo")).status()).toBe(503);
});

test("outdated database displays migration instructions instead of Google login", async ({
  page,
}) => {
  await page.route("**/api/**", (route) =>
    route.fulfill({
      json: {
        status: "database_migration_required",
        demo: false,
        missing: [],
        detail: "The database needs a migration.",
      },
    }),
  );
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Database update required" }),
  ).toBeVisible();
  await expect(
    page.getByText("alembic upgrade head", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toHaveCount(0);
});

test("a dashboard error after sign-in does not look like sign-out", async ({
  page,
}) => {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/health")
      return route.fulfill({ json: { status: "ok", demo: false } });
    if (path === "/api/me")
      return route.fulfill({
        json: { id: "authenticated-user", preferences: {} },
      });
    return route.fulfill({
      status: 500,
      json: { detail: "Operation failed. Check service configuration." },
    });
  });
  await page.goto("/#signed-in");
  await expect(
    page.getByRole("heading", { name: "Unable to load your workspace" }),
  ).toBeVisible();
  await expect(
    page.getByText("Operation failed. Check service configuration."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Retry opening LifeGuard" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toHaveCount(0);
});

test("missing session after OAuth shows cookie troubleshooting", async ({
  page,
}) => {
  await page.route("**/api/**", (route) =>
    new URL(route.request().url()).pathname === "/api/health"
      ? route.fulfill({ json: { status: "ok", demo: false } })
      : route.fulfill({ status: 401, json: { detail: "Please sign in" } }),
  );
  await page.goto("/#signed-in");
  await expect(
    page.getByRole("heading", {
      name: "Your Google sign-in session could not be opened",
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign in again" }),
  ).toBeVisible();
  await expect(page.getByText("COOKIE_SECURE", { exact: false })).toBeVisible();
});
