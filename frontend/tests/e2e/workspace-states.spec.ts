import { expect, test } from "@playwright/test";

const EMPTY_RUNS = { items: [], total: 0 };

test.beforeEach(async ({ context, page }) => {
  await context.addCookies([
    { name: "ls_guide_seen", value: "1", url: "http://127.0.0.1:3000" },
  ]);
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({
    json: { authenticated: false, account_type: "public", user_id: null },
  }));
  await page.route(/\/api\/v1\/pipeline\/runs\?/, (route) => route.fulfill({ json: EMPTY_RUNS }));
});

test("review and pipeline audit failures recover independently", async ({ page }) => {
  let reviewReady = false;
  let timelineReady = false;
  await page.route(/\/api\/v1\/delta-audit\/\?/, (route) => (
    reviewReady ? route.fulfill({ json: [] }) : route.fulfill({ status: 503 })
  ));
  await page.route(/\/api\/v1\/pipeline\/audit\?/, (route) => (
    timelineReady ? route.fulfill({ json: { items: [], total: 0 } }) : route.fulfill({ status: 503 })
  ));
  await page.goto("/audit");
  const review = page.getByRole("alert").filter({ hasText: "Couldn’t load review events" });
  const timeline = page.getByRole("alert").filter({ hasText: "Couldn’t load pipeline events" });
  await expect(review).toBeVisible();
  await expect(timeline).toBeVisible();
  await expect(page.getByText("No audit events found.")).toHaveCount(0);

  reviewReady = true;
  await review.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("No audit events found.")).toBeVisible();
  await expect(timeline).toBeVisible();

  timelineReady = true;
  await timeline.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("No pipeline events matched the filters")).toBeVisible();
});

test("narrow task history keeps filters usable and explains a filtered empty list", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/pipeline");
  await expect(page.getByText("No runs yet")).toBeVisible();
  const grouping = page.getByRole("button", { name: "Group duplicate runs by source and target" });
  const archived = page.getByRole("button", { name: "Show archived" });
  await expect(grouping).toHaveAttribute("aria-pressed", "true");
  await grouping.click();
  await expect(grouping).toHaveAttribute("aria-pressed", "false");
  await archived.click();
  await expect(page.getByRole("button", { name: "Hide archived" })).toHaveAttribute("aria-pressed", "true");

  const search = page.getByRole("textbox", { name: /Search by title/ });
  await search.fill("unmatched");
  await expect(page.getByText("No matching runs")).toBeVisible();
  await expect(page.getByText("Try a different search or status filter.")).toBeVisible();
  const main = await page.locator(".dl-main").evaluate((element) => ({ width: element.clientWidth, scroll: element.scrollWidth }));
  expect(main.scroll).toBeLessThanOrEqual(main.width);
});
