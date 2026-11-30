import { expect, test, type Page } from "@playwright/test";

/**
 * Read-only user stories against the real dev stack. They never submit a
 * pipeline or send a chat message, so the database is not mutated.
 */

const SHOT_DIR = "/tmp/lingua-e2e";

const consoleErrors = new WeakMap<Page, string[]>();
const apiFailures = new WeakMap<Page, string[]>();

test.beforeEach(async ({ page, context }) => {
  await context.addCookies([
    { name: "ls_guide_seen", value: "1", url: "http://127.0.0.1:3000" },
    { name: "ls_theme", value: "light", url: "http://127.0.0.1:3000" },
  ]);

  const errors: string[] = [];
  const failures: string[] = [];
  consoleErrors.set(page, errors);
  apiFailures.set(page, failures);

  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 400 && response.url().includes("/api/v1/")) {
      failures.push(`${response.status()} ${response.url()}`);
    }
  });
});

test.afterEach(async ({ page }) => {
  expect(consoleErrors.get(page) ?? [], "console/page errors").toEqual([]);
  expect(apiFailures.get(page) ?? [], "failed API responses").toEqual([]);
});

async function expectHealthyLayout(page: Page) {
  const metrics = await page.evaluate(() => {
    const main = document.querySelector<HTMLElement>(".dl-main");
    return {
      mainScroll: main?.scrollWidth ?? 0,
      mainClient: main?.clientWidth ?? 0,
      docScroll: document.documentElement.scrollWidth,
      docClient: document.documentElement.clientWidth,
      h1: [...document.querySelectorAll("main h1")].filter(
        (element) => (element as HTMLElement).offsetParent !== null,
      ).length,
    };
  });

  expect(metrics.mainScroll, "main horizontal overflow").toBeLessThanOrEqual(
    metrics.mainClient + 1,
  );
  expect(metrics.docScroll, "document horizontal overflow").toBeLessThanOrEqual(
    metrics.docClient + 1,
  );
  expect(metrics.h1, "one visible h1").toBe(1);
}

async function shot(page: Page, name: string) {
  await page.screenshot({ path: `${SHOT_DIR}/${name}.png` });
}

async function openRoute(page: Page, path: string) {
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await expect(page.locator(".dl-header")).toBeVisible();
}

async function setTaskQueue(page: Page, open: boolean) {
  const button = page.locator(".cv-tq-btn");
  const queue = page.locator("aside[aria-label='Task queue']");
  const current = (await button.getAttribute("aria-pressed")) === "true";
  if (current !== open) await button.click();
  if (open) {
    await expect(queue).toBeVisible();
  } else {
    await expect(queue).toBeHidden();
  }
}

test.describe("Researcher: evidence discovery", () => {
  test("browses variants, filters, opens a variant and its bilingual evidence", async ({
    page,
  }) => {
    await openRoute(page, "/evidence-db");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Evidence Database",
    );

    const rows = page.locator(".viv-row");
    await expect(rows.first()).toBeVisible();
    await expect(page.locator(".viv-skeleton")).toHaveCount(0);
    expect(await rows.count()).toBeGreaterThan(0);
    await expectHealthyLayout(page);
    await shot(page, "evidence-db-1440");

    await page.getByPlaceholder(/Search by gene or variant/).fill("PINK1");
    await expect(page.locator(".viv-row-gene").first()).toHaveText("PINK1");

    await page.locator(".viv-clear-btn").click();
    await expect(page.getByPlaceholder(/Search by gene or variant/)).toHaveValue(
      "",
    );

    const headers = page.locator(".viv-list-header > *");
    const headerCount = await headers.count();
    await page.getByRole("button", { name: "Columns" }).click();
    await page.locator(".ant-dropdown-menu-item").first().click();
    await expect(headers).not.toHaveCount(headerCount);

    await rows.first().click();
    await expect(page).toHaveURL(/\/evidence-db\/.+/);
    await expect(page.locator("main h1")).toBeVisible();
    await expect(page.locator(".vdv-lit-card").first()).toBeVisible();
    await expectHealthyLayout(page);
    await shot(page, "variant-detail-1440");

    await page.locator(".vdv-lit-card").first().click();
    await expect(page).toHaveURL(/\/evidence-db\/.+\/.+/);
    await expect(page.locator("main h1")).toHaveText(
      "Bilingual full-text document",
    );
    await expectHealthyLayout(page);
    await shot(page, "bilingual-1440");
  });
});

test.describe("Researcher: literature search", () => {
  test("searches by gene/variant, opens a literature record, shows empty state", async ({
    page,
  }) => {
    await openRoute(page, "/evidence?gene=PINK1&variant=c.1231G%3EA");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Literature Evidence",
    );

    const rows = page.locator(".edb-table-row");
    await expect(rows.first()).toBeVisible();
    expect(await rows.count()).toBeGreaterThan(0);
    await expect(page.locator(".edb-th").first()).toHaveText("Literature");
    await expectHealthyLayout(page);
    await shot(page, "literature-search-1440");

    await rows.first().click();
    await expect(page).toHaveURL(/\/evidence\/detail/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Literature Detail",
    );
    await expect(
      page.getByRole("heading", { name: "Extracted evidence fields" }),
    ).toBeVisible();
    await expectHealthyLayout(page);
    await shot(page, "literature-detail-1440");

    await openRoute(page, "/evidence?gene=ZZZZNOPE&variant=ZZZZNOPE");
    await expect(page.getByText("No literature matched this search")).toBeVisible();
    await expect(page.getByRole("button", { name: "Clear" }).last()).toBeVisible();
    await expectHealthyLayout(page);
  });
});

test.describe("Researcher: search label normalization", () => {
  test("accepts a Chinese gene suffix and an empty variant filter", async ({
    page,
  }) => {
    await openRoute(page, "/evidence?gene=GLA%E5%9F%BA%E5%9B%A0&variant=");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Literature Evidence",
    );

    const rows = page.locator(".edb-table-row");
    await expect(rows.first()).toBeVisible();
    expect(await rows.count()).toBeGreaterThan(0);
    await expect(rows.first()).toContainText("GLA");
    await expectHealthyLayout(page);
  });
});

test.describe("Operator: pipeline monitoring", () => {
  test("filters runs and inspects a completed run", async ({ page }) => {
    await openRoute(page, "/pipeline");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Task Pipeline",
    );

    const rows = page.locator(".rli-link");
    await expect(rows.first()).toBeVisible();
    expect(await rows.count()).toBeGreaterThan(0);
    await expectHealthyLayout(page);

    await page.getByText("Completed", { exact: true }).first().click();
    await expect(rows.first()).toBeVisible();
    await shot(page, "pipeline-1440");

    await rows.first().click();
    await expect(page).toHaveURL(/\/pipeline\/.+/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Pipeline Status",
    );
    for (const phase of [
      "Document Acquisition",
      "Document Parsing",
      "Evidence Extraction",
      "Entity Standardization",
    ]) {
      await expect(page.getByRole("heading", { name: phase })).toBeVisible();
    }
    await expectHealthyLayout(page);
    await shot(page, "pipeline-run-1440");
  });

  test("groups duplicate runs and expands the full history", async ({ page }) => {
    await openRoute(page, "/pipeline");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Task Pipeline",
    );

    const rows = page.locator(".rli-link");
    await expect(rows.first()).toBeVisible();
    await expect(page.getByText(/^×\d+$/).first()).toBeVisible();
    const totalBadge = page.locator("h2:has-text('Pipeline Runs') + span");
    const groupedTotal = await totalBadge.innerText();

    await page.getByText("Grouped runs", { exact: true }).click();
    await expect(page.getByText("All runs", { exact: true })).toBeVisible();
    await expect.poll(() => totalBadge.innerText()).not.toBe(groupedTotal);

    await page.getByText("All runs", { exact: true }).click();
    await expect(page.getByText("Grouped runs", { exact: true })).toBeVisible();
    await expect.poll(() => totalBadge.innerText()).toBe(groupedTotal);
    await expectHealthyLayout(page);
  });

});

test.describe("Reviewer: audit trail", () => {
  test("opens an event and the evidence review drawer", async ({ page }) => {
    await openRoute(page, "/audit");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Audit Trail",
    );

    const rows = page.locator(".ant-table-row");
    await expect(rows.first()).toBeVisible();
    await expectHealthyLayout(page);
    await shot(page, "audit-1440");

    await rows.first().click();
    await expect(
      page.getByText("Audit Event Detail", { exact: true }),
    ).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(
      page.getByText("Audit Event Detail", { exact: true }),
    ).toBeHidden();

    await page.getByRole("button", { name: /Review Evidence/ }).click();
    await expect(page.locator(".ant-drawer").last()).toBeVisible();
    await page.keyboard.press("Escape");
  });
});

test.describe("Analyst: knowledge graph", () => {
  test("queries a gene and renders the subgraph", async ({ page }) => {
    await openRoute(page, "/graphrag");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Knowledge Graph",
    );

    await page.locator("#gene").fill("GLA");
    await page.getByRole("button", { name: /Explore/ }).click();
    await expect(page.getByText(/Related knowledge graph/)).toBeVisible();
    await expect(page.getByText(/nodes? ·/)).toBeVisible();
    expect(await page.locator("canvas").count()).toBeGreaterThan(0);
    await expectHealthyLayout(page);
    await shot(page, "graphrag-1440");
  });
});

test.describe("User: chat workspace", () => {
  test("loads the composer and toggles the task queue", async ({ page }) => {
    await openRoute(page, "/chat");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Supervisor");
    await expect(page.getByPlaceholder(/Ask Supervisor/)).toBeVisible();
    await expect(
      page.getByText("Start an evidence workflow"),
    ).toBeVisible();

    await setTaskQueue(page, true);
    await setTaskQueue(page, false);

    await expectHealthyLayout(page);
    await shot(page, "chat-1440");
  });
});

test.describe("Mobile: 390px journeys", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("navigates through the drawer and opens a run", async ({ page }) => {
    await openRoute(page, "/evidence-db");
    await expect(page.locator(".viv-row").first()).toBeVisible();
    await expect(page.locator(".viv-skeleton")).toHaveCount(0);
    await expectHealthyLayout(page);
    await shot(page, "evidence-db-390");

    await page.locator(".dl-mobile-btn").click();
    await expect(page.locator(".dl-drawer-panel")).toBeVisible();
    await page.locator(".dl-drawer-panel").getByRole("link", { name: "Tasks" }).click();
    await expect(page).toHaveURL(/\/pipeline$/);
    await expect(page.locator(".dl-drawer-panel")).toBeHidden();

    const rows = page.locator(".rli-link");
    await expect(rows.first()).toBeVisible();
    await expectHealthyLayout(page);

    await rows.first().click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Pipeline Status",
    );
    await expectHealthyLayout(page);
    await shot(page, "pipeline-run-390");
  });

  test("chat keeps the composer visible when panels are open", async ({ page }) => {
    await openRoute(page, "/chat");
    await expect(page.getByPlaceholder(/Ask Supervisor/)).toBeVisible();
    await expectHealthyLayout(page);

    await page.locator(".cv-conv-toggle").click();
    await expect(page.locator(".chat-conv-list")).toBeVisible();
    await expectHealthyLayout(page);

    await setTaskQueue(page, true);
    await expect(page.locator(".chat-conv-list")).toBeHidden();

    await page.locator(".cv-conv-toggle").click();
    await expect(page.locator("aside[aria-label='Task queue']")).toBeHidden();
    await expect(page.locator(".chat-conv-list")).toBeVisible();

    await expectHealthyLayout(page);
    await shot(page, "chat-390");
  });
});

test.describe("Narrow mobile: 320px", () => {
  test.use({ viewport: { width: 320, height: 720 } });

  test("evidence database stays within the viewport", async ({ page }) => {
    await openRoute(page, "/evidence-db");
    await expect(page.locator(".viv-row").first()).toBeVisible();
    await expectHealthyLayout(page);

    await page.locator(".dl-mobile-btn").click();
    await expect(page.locator(".dl-drawer-panel")).toBeVisible();
    await page.locator(".dl-drawer-panel").getByRole("link", { name: "Audit" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Audit Trail");
    await expectHealthyLayout(page);
  });
});

test.describe("Touch targets", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("icon controls are at least 24px", async ({ page }) => {
    for (const path of ["/evidence-db", "/pipeline", "/audit", "/chat"]) {
      await openRoute(page, path);
      await page.waitForTimeout(900);
      const undersized = await page.evaluate(() =>
        [...document.querySelectorAll("main button")]
          .map((element) => {
            const box = element.getBoundingClientRect();
            return {
              label: (element.getAttribute("aria-label") || element.textContent || "")
                .trim()
                .slice(0, 30),
              width: Math.round(box.width),
              height: Math.round(box.height),
            };
          })
          .filter((item) => item.width > 0 && item.height > 0)
          .filter((item) => item.width < 24 || item.height < 24),
      );
      expect(undersized, path).toEqual([]);
    }
  });
});

test.describe("Keyboard", () => {
  test("focus ring is visible on a sidebar link", async ({ page }) => {
    await openRoute(page, "/evidence-db");
    await page.locator("body").click({ position: { x: 4, y: 4 } });

    for (let i = 0; i < 6; i += 1) {
      await page.keyboard.press("Tab");
      const outline = await page.evaluate(() => {
        const active = document.activeElement as HTMLElement | null;
        if (!active) return null;
        const style = getComputedStyle(active);
        return {
          tag: active.tagName,
          outline: style.outline,
          width: style.outlineWidth,
        };
      });
      if (outline?.tag === "A" && outline.outline.includes("rgb(91, 88, 255)")) {
        expect(outline.width).toBe("2px");
        return;
      }
    }
    throw new Error("no sidebar link received the 2px accent focus ring");
  });
});