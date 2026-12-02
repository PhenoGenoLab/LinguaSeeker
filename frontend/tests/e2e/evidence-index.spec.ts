import { expect, test } from "@playwright/test";

const PUBLIC_ACCOUNT = {
  authenticated: false,
  account_type: "public",
  user_id: null,
  username: null,
  display_name: "Public account",
};

const EMPTY_INDEX = {
  items: [],
  total: 0,
  page: 1,
  page_size: 24,
  stats: {
    total_variants: 0,
    total_evidence_groups: 0,
    total_literature: 0,
    avg_confidence: 0,
    unmapped_variants: 0,
    classification_distribution: {},
  },
  candidates: { genes: [], variants: [], diseases: [] },
};

test.beforeEach(async ({ context }) => {
  await context.addCookies([
    { name: "ls_guide_seen", value: "1", url: "http://127.0.0.1:3000" },
  ]);
});

for (const failingResource of ["account", "variants"] as const) {
  test(`recovers when ${failingResource} becomes available`, async ({ page }) => {
    let recovered = false;
    await page.route("**/api/v1/auth/me", (route) => (
      failingResource === "account" && !recovered
        ? route.fulfill({ status: 503 })
        : route.fulfill({ json: PUBLIC_ACCOUNT })
    ));
    const requestedGenes: string[] = [];
    await page.route("**/api/v1/evidence/variants?**", (route) => {
      requestedGenes.push(new URL(route.request().url()).searchParams.get("gene") ?? "");
      return failingResource === "variants" && !recovered
        ? route.fulfill({ status: 503 })
        : route.fulfill({ json: EMPTY_INDEX });
    });

    await page.goto("/evidence-db");
    const search = page.getByRole("combobox", { name: "Search by gene or variant…" });
    await search.fill("MECP2");
    await expect(page.getByRole("alert")).toContainText("Couldn’t load variants");
    await expect(page.getByRole("group", { name: "Database summary" })).not.toContainText("0 variants");
    if (failingResource === "account") expect(requestedGenes).toEqual([]);

    recovered = true;
    await page.getByRole("button", { name: "Retry", exact: true }).click();
    await expect(page.getByText("Try adjusting your search filters")).toBeVisible();
    await expect(search).toHaveValue("MECP2");
    expect(requestedGenes.at(-1)).toBe("MECP2");
    await page.getByRole("button", { name: "Clear all" }).click();
    await expect(page.getByText("Variants appear here after evidence is extracted.")).toBeVisible();
    await expect(search).toHaveValue("");
  });
}

test("narrow navigation keeps focus inside the drawer and restores it on Escape", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: PUBLIC_ACCOUNT }));
  await page.route("**/api/v1/evidence/variants?**", (route) => route.fulfill({ json: EMPTY_INDEX }));
  await page.goto("/evidence-db");
  const trigger = page.getByRole("button", { name: "Open navigation menu" });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const drawer = page.getByRole("dialog");
  await expect(drawer.getByRole("link", { name: "Evidence Database" })).toBeFocused();
  for (let i = 0; i < 8; i += 1) await page.keyboard.press("Tab");
  await expect(page.locator("main :focus")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(trigger).toHaveAttribute("aria-expanded", "false");

  await page.getByRole("button", { name: "切换为中文" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("证据数据库");
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
});

test("downloads the current page from the compact evidence toolbar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: PUBLIC_ACCOUNT }));
  await page.route("**/api/v1/evidence/variants?**", (route) => route.fulfill({
    json: {
      ...EMPTY_INDEX,
      total: 1,
      items: [{
        variant_slug: "test-variant",
        gene: "MECP2",
        variant: "c.1A>G",
        disease: "Fixture phenotype",
        classification: "Pathogenic",
        classification_level: "pathogenic",
        avg_confidence: 0.9,
        literature_count: 1,
        evidence_group_count: 1,
        field_count: 1,
        category_distribution: {},
        review_status: "provisional",
        review_progress: { total: 1, reviewed: 0 },
        source_languages: ["en"],
        group_document_pairs: [],
        representative: {},
      }],
      stats: { ...EMPTY_INDEX.stats, total_variants: 1 },
    },
  }));
  await page.goto("/evidence-db");
  await expect(page.getByRole("link", { name: /MECP2.*c\.1A>G/ })).toBeVisible();
  for (const format of ["csv", "json"] as const) {
    await page.getByRole("button", { name: "Download current page" }).click();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("menuitem", { name: `Download ${format.toUpperCase()}` }).click(),
    ]);
    expect(download.suggestedFilename()).toMatch(new RegExp(`^evidence-db-.*\\.${format}$`));
    expect(await download.failure()).toBeNull();
  }
});
