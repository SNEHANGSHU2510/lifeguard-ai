import { test, expect } from "@playwright/test";

test("professional sign-in supports themes, mobile and Google navigation", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/google")
      return route.fulfill({
        contentType: "text/html",
        body: "Google authorization handoff",
      });
    return route.fulfill({
      status: path === "/api/health" ? 200 : 401,
      contentType: "application/json",
      body: JSON.stringify(
        path === "/api/health"
          ? { demo: false, status: "ok" }
          : { detail: "Not authenticated" },
      ),
    });
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Life moves fast. Find your clarity." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toBeVisible();
  await expect(page.locator(".hero-logo")).toHaveCSS("animation-name", "none");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const satellites = page.locator(".orbit-feature");
  await expect(satellites).toHaveCount(6);
  await expect(satellites.first()).toHaveCSS(
    "animation-name",
    "feature-revolution",
  );
  const positions = await satellites.first().evaluate((element) => {
    const animation = element.getAnimations()[0];
    animation.currentTime = 0;
    const start = element.getBoundingClientRect();
    animation.currentTime = 9000;
    const end = element.getBoundingClientRect();
    return { distance: Math.hypot(end.x - start.x, end.y - start.y) };
  });
  expect(positions.distance).toBeGreaterThan(50);
  await page.getByRole("button", { name: "Pause rotation" }).click();
  await page.mouse.move(0, 0);
  await expect(satellites.first()).toHaveCSS("animation-play-state", "paused");
  await page.getByRole("button", { name: "Resume rotation" }).click();
  await page.getByRole("button", { name: "Continue with Google" }).focus();
  await page.mouse.move(0, 0);
  await expect(satellites.first()).toHaveCSS("animation-play-state", "running");
  await expect(page.locator(".hero-logo")).toHaveCSS(
    "animation-name",
    "shield-enter, shield-float",
  );
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(satellites.first()).toHaveCSS("animation-name", "none");
  await expect(
    page.getByText("Designed & developed by Snehangshu De."),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/signin-light.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.screenshot({
    path: "test-results/signin-dark.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: "test-results/signin-mobile.png",
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toBeInViewport();
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/api\/auth\/google$/);
  expect(errors).toEqual([]);
});
