import { defineConfig } from "@playwright/test";

/**
 * Playwright user-story suite for the console UI.
 *
 * Expects the dev stack already running:
 *   backend  -> 127.0.0.1:8767
 *   frontend -> 127.0.0.1:3000 (Vite proxy injects X-API-Key)
 *
 * Uses the system Google Chrome (channel "chrome") so no browser download is
 * needed. Artifacts go to frontend/test-results/.
 */
export default defineConfig({
  testDir: ".",
  testMatch: "**/*.spec.ts",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:3000",
    channel: "chrome",
    headless: true,
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  outputDir: "../../test-results",
});