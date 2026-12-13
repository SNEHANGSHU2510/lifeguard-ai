import { test, expect } from "@playwright/test";

test("live setup never presents sample accounts or reports a connection", async ({ page, request }) => {
  const response = await request.get("/api/health");
  const health = await response.json();
  test.skip(health.status !== "configuration_required", "Only applies before live credentials are configured");
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Connect your services." })).toBeVisible();
  await expect(page.getByText("LIVE MODE", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Explore the live demo" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Continue with Google" })).toHaveCount(0);
  expect(health.demo).toBe(false);
  expect((await request.post("/api/auth/demo")).status()).toBe(503);
});
