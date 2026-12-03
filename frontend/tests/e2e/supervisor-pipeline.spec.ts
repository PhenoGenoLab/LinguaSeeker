import { expect, test } from "@playwright/test";

const sessionId = "bbd7ce8c-8a99-4652-9a51-349167f9f9ce";
const runId = "b40c7b35-7ce8-4f34-90a9-5c18d2ec383d";
const session = { chat_session_id: sessionId, processing_run_id: null, title: "Source review", created_at: "2026-01-01T00:00:00Z", message_count: 0 };
const requestStatus = `/api/v1/pipeline/runs/${runId}/status`;

for (const width of [1440, 390]) {
  test(`Supervisor confirms and tracks one task at ${width}px`, async ({ context, page }, testInfo) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    await context.addCookies([{ name: "ls_guide_seen", value: "1", url: "http://127.0.0.1:3000" }]);
    await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: { authenticated: false, account_type: "public", user_id: null } }));
    await page.route(/\/api\/v1\/pipeline\/runs\?/, (route) => route.fulfill({ json: { items: [], total: 0 } }));
    await page.route("**/api/v1/chat/sessions", (route) => route.fulfill({ json: session }));
    await page.route(`**/api/v1/chat/session-details/${sessionId}`, (route) => route.fulfill({ json: session }));
    await page.route(`**/api/v1/chat/sessions/${sessionId}/messages*`, (route) => route.fulfill({ json: route.request().method() === "GET" ? [] : {} }));
    await page.route(`**/api/v1/chat/sessions/${sessionId}/stream?*`, (route) => route.fulfill({
      contentType: "text/event-stream",
      body: [
        { type: "text", content: "Please review the source and target." },
        { type: "action", intent: "confirm-pipeline", slots: { source_type: "online", identifiers: "12345678", gene_symbol: "BRCA1", workflow: "bilingual-source-review" } },
        { type: "done" },
      ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
    }));
    const starts: unknown[] = [];
    await page.route("**/api/v1/pipeline/run", (route) => {
      starts.push(route.request().postDataJSON());
      return route.fulfill({ status: 202, json: { processing_run_id: runId, source_document_id: "paper", status: "accepted", status_url: requestStatus } });
    });
    const { promise: statusGate, resolve: releaseStatus } = Promise.withResolvers<void>();
    await page.route(`**${requestStatus}`, async (route) => {
      await statusGate;
      await route.fulfill({ json: {
        processing_run_id: runId, source_document_id: "paper", pipeline_status: "failed", error_phase: 1,
        phases: { acquisition: { status: "failed", error: { code: "model_configuration", retryable: false } }, parsing: { status: "pending" } },
      } });
    });

    try {
      await page.goto("/chat");
      const composer = page.getByPlaceholder(/Ask Supervisor/);
      await composer.fill("Review PMID 12345678 in both languages for BRCA1.");
      await composer.press("Enter");
      await expect(page.getByText("Ready to start pipeline", { exact: true })).toHaveCount(1);
      await expect(page.getByText("Bilingual source review", { exact: true })).toBeVisible();
      expect(starts).toHaveLength(0);
      await expect(page.getByTestId("chat-action-bubble")).toHaveCount(0);
      const gene = page.getByRole("textbox", { name: "Gene", exact: true });
      await expect(gene).toHaveValue("BRCA1");
      await gene.fill("BRCA2");
      await page.screenshot({ path: testInfo.outputPath("confirmation.png") });

      await page.getByRole("button", { name: "Confirm & Start" }).click();
      await expect(page.getByText("Waiting for the task to start.")).toBeVisible();
      await expect(page.getByRole("button", { name: "Confirm & Start" })).toHaveCount(0);
      expect(starts).toEqual([expect.objectContaining({ identifiers: ["12345678"], target: { gene_symbol: "BRCA2" } })]);
      await page.screenshot({ path: testInfo.outputPath("queued.png") });
      releaseStatus();

      await expect(page.getByText("Failed phase: Acquisition.")).toBeVisible();
      await expect(page.getByText(/Ask an administrator to check the model settings/)).toBeVisible();
      await expect(page.getByText(/Not run/)).toHaveCount(3);
      await expect(page.getByRole("link", { name: "View run details" })).toHaveAttribute("href", `/pipeline/${runId}`);
      await expect(page.getByRole("button", { name: "Copy run ID" })).toHaveCount(1);
      await expect(page.getByText(/Pipeline started\. Run ID/)).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath("acquisition-failed.png") });
    } finally {
      releaseStatus();
    }
  });
}
