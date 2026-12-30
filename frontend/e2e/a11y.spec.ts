import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "e2e-a11y-password-123";

function uniqueUsername(): string {
  const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  return `a11y_${suffix}`;
}

async function expectNoSeriousViolations(page: Page, context: string): Promise<void> {
  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter(
    (violation) => violation.impact === "serious" || violation.impact === "critical",
  );
  const summary = serious
    .map(
      (violation) =>
        `${violation.id} (${violation.helper}): ${violation.nodes
          .slice(0, 5)
          .map((node) => node.target.join(" "))
          .join(", ")}`,
    )
    .join(" | ");
  expect(serious, `${context}: ${summary}`).toEqual([]);
}

async function checkPage(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expectNoSeriousViolations(page, path);
}

async function register(page: Page, username: string): Promise<void> {
  await page.goto("/register");
  await page.locator("#register-username").fill(username);
  await page.locator("#register-email").fill(`${username}@example.com`);
  await page.locator("#register-password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".site-header").getByRole("button", { name: "Log out" })).toBeVisible();
}

test("key pages have no serious accessibility violations", async ({ page }) => {
  await checkPage(page, "/login");
  await checkPage(page, "/register");
  await checkPage(page, "/");
  await checkPage(page, "/writers");
  await checkPage(page, "/about");

  const username = uniqueUsername();
  await register(page, username);

  await checkPage(page, "/saved");
  await checkPage(page, "/following");
  await checkPage(page, "/notifications");
  await checkPage(page, "/articles/new");
  await checkPage(page, "/admin");
  await expect(page.getByRole("heading", { name: "Admin access required" })).toBeVisible();

  const title = `Accessibility story ${username}`;
  await page.goto("/articles/new");
  await page.locator("#article-title").fill(title);
  await page.locator("#article-content").fill("Accessibility story body.\n\n## Section\nMore body.");
  const coverPng = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    "base64",
  );
  await page.locator("#article-cover").setInputFiles({
    name: "cover.png",
    mimeType: "image/png",
    buffer: coverPng,
  });
  await expect(page.locator(".cover-preview img")).toBeVisible();
  await page.locator("#article-published").check();
  await page.getByRole("button", { name: "Save article" }).click();
  await expect(page).toHaveURL(/\/articles\/\d+$/);
  await page.waitForLoadState("networkidle");
  await expect(page.locator(".article-cover img")).toBeVisible();
  await expectNoSeriousViolations(page, "/articles/:id");

  await page.getByLabel("Write a comment").fill("Accessibility check comment");
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.locator(".comment-text", { hasText: "Accessibility check comment" })).toBeVisible();
  await expectNoSeriousViolations(page, "/articles/:id (with comment)");

  await page.getByRole("button", { name: `Reply to ${username}` }).click();
  await page.getByRole("textbox", { name: `Reply to ${username}` }).fill("Accessibility check reply");
  await page.getByRole("button", { name: "Post reply" }).click();
  await expect(page.locator(".comment-replies .comment-text", { hasText: "Accessibility check reply" })).toBeVisible();
  await expectNoSeriousViolations(page, "/articles/:id (with reply)");

  await page.locator(".site-header .nav-user").click();
  await expect(page).toHaveURL(/\/users\/\d+$/);
  await page.getByRole("button", { name: "Edit profile" }).click();
  await expect(page.locator(".sessions-list")).toBeVisible();
  await expectNoSeriousViolations(page, "/users/:id (settings)");
});
