import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "e2e-password-123";

interface TestUser {
  username: string;
  email: string;
  password: string;
}

function uniqueUser(prefix = "e2e"): TestUser {
  const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
  const username = `${prefix}_${suffix}`;
  return {
    username,
    email: `${prefix}.${suffix}@example.com`,
    password: PASSWORD,
  };
}

async function registerViaUi(page: Page, user: TestUser): Promise<void> {
  await page.goto("/register");
  await page.locator("#register-username").fill(user.username);
  await page.locator("#register-email").fill(user.email);
  await page.locator("#register-password").fill(user.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".site-header").getByRole("button", { name: "Log out" })).toBeVisible();
}

async function loginViaUi(page: Page, user: TestUser): Promise<void> {
  await page.goto("/login");
  await page.locator("#login-username").fill(user.username);
  await page.locator("#login-password").fill(user.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".site-header").getByRole("button", { name: "Log out" })).toBeVisible();
}

async function createPublishedStory(page: Page, title: string, content: string, tags = "e2e"): Promise<void> {
  await page.locator(".site-header").getByRole("link", { name: "Write", exact: true }).click();
  await expect(page).toHaveURL(/\/articles\/new$/);
  await page.locator("#article-title").fill(title);
  await page.locator("#article-content").fill(content);
  await page.locator("#article-tags").fill(tags);
  await page.locator("#article-published").check();
  await page.getByRole("button", { name: "Save article" }).click();
  await expect(page).toHaveURL(/\/articles\/\d+$/);
  await expect(page.locator(".article-head h1")).toHaveText(title);
}

function headerLogoutButton(page: Page) {
  return page.locator(".site-header").getByRole("button", { name: "Log out" });
}

async function clickLogoutExpectingConfirm(page: Page, action: "accept" | "dismiss") {
  const messages: string[] = [];
  page.once("dialog", async (dialog) => {
    messages.push(dialog.message());
    if (action === "accept") await dialog.accept();
    else await dialog.dismiss();
  });
  await headerLogoutButton(page).click();
  await expect.poll(() => messages.length).toBe(1);
  expect(messages[0]).toContain("unsaved changes");
}

test("registers, publishes a story with anchored TOC, comments, likes and saves it", async ({ page }) => {
  const user = uniqueUser("story");
  const title = `Smoke story ${user.username}`;
  const commentText = `Smoke comment ${Date.now()}`;
  const filler =
    "This paragraph gives the reading view enough vertical space to scroll through the story " +
    "so table-of-contents links have somewhere to travel. ".repeat(3);
  const content = [
    "## Overview",
    "Opening paragraph for the smoke test story.",
    "",
    "## Overview",
    "A repeated heading must still get a unique anchor.",
    "",
    "## Comments",
    "A heading named like a page section must not collide with the comments section.",
    "",
    "## Details",
    Array.from({ length: 12 }, (_, index) => `Detail paragraph ${index + 1}. ${filler}`).join("\n\n"),
  ].join("\n");

  await registerViaUi(page, user);
  await page.locator(".site-header").getByRole("link", { name: "Write", exact: true }).click();
  await expect(page).toHaveURL(/\/articles\/new$/);

  await page.locator("#article-title").fill(title);
  await page.locator("#article-content").fill(content);
  await page.locator("#article-tags").fill("e2e, smoke");
  await page.locator("#article-published").check();
  await page.getByRole("button", { name: "Save article" }).click();
  await expect(page).toHaveURL(/\/articles\/\d+$/);
  await expect(page.locator(".article-head h1")).toHaveText(title);

  const headingIds = await page.locator(".prose h2").evaluateAll((headings) => headings.map((heading) => heading.id));
  expect(headingIds).toEqual([
    "article-heading-overview",
    "article-heading-overview-2",
    "article-heading-comments",
    "article-heading-details",
  ]);
  await expect(page.locator("#comments")).toHaveCount(1);
  await expect(page.locator('.toc-block a[href="#article-heading-comments"]')).toBeVisible();
  await expect(page.locator('.toc-block a[href="#comments"]')).toHaveCount(0);

  await page.locator('.toc-block a[href="#article-heading-details"]').click();
  await expect(page).toHaveURL(/#article-heading-details$/);
  await expect
    .poll(() =>
      page.locator("#article-heading-details").evaluate((heading) => {
        const rect = heading.getBoundingClientRect();
        return rect.top >= 0 && rect.top < window.innerHeight;
      }),
    )
    .toBe(true);

  const likeButton = page.locator(".article-actions .like-btn");
  await likeButton.click();
  await expect(likeButton).toHaveAttribute("aria-pressed", "true");
  await expect(likeButton).toContainText("1 like");

  await page.getByRole("button", { name: "Save this story for later" }).click();
  await expect(page.getByRole("button", { name: "Remove this story from saved" })).toBeVisible();

  await page.getByLabel("Write a comment").fill(commentText);
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.locator(".comment-text", { hasText: commentText })).toBeVisible();

  await page.locator(".site-header").getByRole("link", { name: "Saved", exact: true }).click();
  await expect(page).toHaveURL(/\/saved$/);
  await expect(page.locator(".story-row", { hasText: title })).toBeVisible();

  await headerLogoutButton(page).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".site-header").getByRole("link", { name: "Sign in", exact: true })).toBeVisible();

  await page.goto("/saved");
  await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)saved/);
});

test("restores an autosaved draft and honours cancel/confirm on logout", async ({ page }) => {
  const user = uniqueUser("draft");
  const title = `Draft title ${user.username}`;
  const content = "Autosaved draft body that should survive a reload and a cancelled logout.";

  await registerViaUi(page, user);
  await page.goto("/articles/new");
  await page.locator("#article-title").fill(title);
  await page.locator("#article-content").fill(content);
  await expect(page.locator(".editor-status")).toContainText("Draft saved locally");

  await page.reload();
  await expect(page.locator(".editor-restore")).toContainText("Local draft restored");
  await expect(page.locator("#article-title")).toHaveValue(title);
  await expect(page.locator("#article-content")).toHaveValue(content);

  const draftKeyPrefix = "content-hub:article-draft:";
  const draftKeys = () =>
    page.evaluate((prefix) => {
      const keys: string[] = [];
      for (let index = 0; index < window.localStorage.length; index += 1) {
        const key = window.localStorage.key(index);
        if (key?.startsWith(prefix)) keys.push(key);
      }
      return keys;
    }, draftKeyPrefix);
  expect((await draftKeys()).length).toBeGreaterThan(0);

  await clickLogoutExpectingConfirm(page, "dismiss");
  await expect(page).toHaveURL(/\/articles\/new$/);
  await expect(headerLogoutButton(page)).toBeVisible();
  await expect(page.locator("#article-title")).toHaveValue(title);
  expect((await draftKeys()).length).toBeGreaterThan(0);

  await clickLogoutExpectingConfirm(page, "accept");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".site-header").getByRole("link", { name: "Sign in", exact: true })).toBeVisible();
  expect(await draftKeys()).toEqual([]);

  await loginViaUi(page, user);
  await page.goto("/articles/new");
  await expect(page.locator("#article-title")).toHaveValue("");
  await expect(page.locator(".editor-restore")).toHaveCount(0);
});

test("serves robots.txt and sitemap.xml through the frontend origin", async ({ request }) => {
  const robotsResponse = await request.get("/robots.txt");
  expect(robotsResponse.status()).toBe(200);
  expect(robotsResponse.headers()["content-type"]).toContain("text/plain");
  expect(robotsResponse.headers()["cache-control"]).toBe("public, max-age=300");
  const robots = await robotsResponse.text();
  expect(robots).toContain("User-agent: *");
  expect(robots).toContain("Disallow: /saved");
  expect(robots).toMatch(/Sitemap: https?:\/\/[^\s]+\/sitemap\.xml/);

  const sitemapResponse = await request.get("/sitemap.xml");
  expect(sitemapResponse.status()).toBe(200);
  expect(sitemapResponse.headers()["content-type"]).toContain("xml");
  expect(sitemapResponse.headers()["cache-control"]).toBe("public, max-age=300");
  const sitemap = await sitemapResponse.text();
  expect(sitemap).toContain("<urlset");
  expect(sitemap).toContain("/writers");

  const chunkResponse = await request.get("/sitemap/1.xml");
  expect(chunkResponse.status()).toBe(200);
  expect(chunkResponse.headers()["content-type"]).toContain("xml");
  expect(chunkResponse.headers()["cache-control"]).toBe("public, max-age=300");
  const chunk = await chunkResponse.text();
  expect(chunk).toContain("<urlset");
  expect(chunk).toContain("/writers");

  const missingChunkResponse = await request.get("/sitemap/0.xml");
  expect(missingChunkResponse.status()).toBe(404);
});

test("renders the writers directory with initial badges instead of avatar images", async ({ page }) => {
  const user = uniqueUser("writer");
  await registerViaUi(page, user);

  await page.goto(`/writers?q=${encodeURIComponent(user.username)}`);
  const row = page.locator(".writer-row", { hasText: user.username });
  await expect(row).toBeVisible();
  const badge = row.locator(".avatar-badge");
  await expect(badge).toBeVisible();
  await expect(badge.locator("img")).toHaveCount(0);
  await expect(badge).toHaveText(/^[A-Z0-9?]{1,2}$/);
});

test("updates profile settings, lists active sessions and changes password", async ({ page }) => {
  const user = uniqueUser("settings");
  const newPassword = `${PASSWORD}-new`;
  await registerViaUi(page, user);

  await page.locator(".site-header .nav-user").click();
  await expect(page).toHaveURL(/\/users\/\d+$/);
  await page.getByRole("button", { name: "Edit profile" }).click();

  const sessionsList = page.locator(".sessions-list");
  await expect(sessionsList.locator(".session-row")).toHaveCount(1);
  await expect(sessionsList.locator(".session-current")).toHaveText("This device");
  await expect(sessionsList.getByRole("button", { name: "Sign out this device" })).toBeVisible();

  const bio = `Updated bio ${user.username}`;
  await page.locator("#settings-bio").fill(bio);
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.locator(".alert-success", { hasText: "Profile updated." })).toBeVisible();
  await expect(page.locator(".profile-bio")).toContainText(bio);

  await page.locator("#settings-new-password").fill(newPassword);
  await page.locator("#settings-password-current").fill(user.password);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page).toHaveURL(/\/login\?changed=1/);
  await loginViaUi(page, { ...user, password: newPassword });
});

test("revokes the current session from profile settings", async ({ page }) => {
  const user = uniqueUser("revoke");
  await registerViaUi(page, user);

  await page.locator(".site-header .nav-user").click();
  await page.getByRole("button", { name: "Edit profile" }).click();

  const row = page.locator(".session-row", { hasText: "This device" });
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Sign out this device" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.locator(".site-header").getByRole("link", { name: "Sign in", exact: true })).toBeVisible();

  await page.goto("/saved");
  await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)saved/);
});

test("searches, sorts and filters published stories by tag", async ({ page }) => {
  const user = uniqueUser("feed");
  const suffix = Date.now().toString(36);
  const title = `Feed discovery ${suffix}`;
  const tag = `e2etag${suffix}`;
  await registerViaUi(page, user);
  await createPublishedStory(page, title, "Discovery test story body.", tag);

  await page.goto("/");
  await page.locator("#stories-search").fill(title);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/[?&]q=/);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();

  await page.locator("#stories-sort").selectOption("top");
  await expect(page).toHaveURL(/sort=top/);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();

  await page.goto(`/?tag=${tag}`);
  await expect(page).toHaveURL(new RegExp(`tag=${tag}`));
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
});

test("edits a comment and switches comment sort order", async ({ page }) => {
  const user = uniqueUser("comments");
  const title = `Comment tools ${user.username}`;
  await registerViaUi(page, user);
  await createPublishedStory(page, title, "Story for comment editing.");

  const stamp = Date.now();
  const first = `First comment ${stamp}`;
  const second = `Second comment ${stamp + 1}`;
  await page.getByLabel("Write a comment").fill(first);
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.locator(".comment-text", { hasText: first })).toBeVisible();

  await page.getByLabel("Write a comment").fill(second);
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.locator(".comment-text", { hasText: second })).toBeVisible();

  await expect(page.locator(".comment-text").first()).toHaveText(first);
  await page.getByRole("button", { name: "Newest", exact: true }).click();
  await expect(page.locator(".comment-text").first()).toHaveText(second);
  await page.getByRole("button", { name: "Oldest", exact: true }).click();
  await expect(page.locator(".comment-text").first()).toHaveText(first);

  const edited = `${first} edited`;
  const firstItem = page.locator("li.comment", { hasText: first });
  await firstItem.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Edit comment").fill(edited);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.locator(".comment-text", { hasText: edited })).toBeVisible();
});
