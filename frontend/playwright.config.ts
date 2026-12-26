import { defineConfig, devices } from "@playwright/test";

// E2E runs the real API (fresh seeded database, scripts/e2e-api.sh) behind the built
// app served by `vite preview` with its same-origin proxy. Tests share one database, so they run serially.
const WEB = "http://127.0.0.1:5174";
const API = "http://127.0.0.1:8001";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: WEB, trace: "retain-on-failure" },
  projects: [
    { name: "chromium-desktop", use: { ...devices["Desktop Chrome"] } },
    {
      name: "webkit-mobile",
      use: { ...devices["iPhone 13"], viewport: { width: 375, height: 812 } },
    },
  ],
  webServer: [
    {
      command: "../scripts/e2e-api.sh",
      url: `${API}/api/v1/health/ready`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      // Production build + preview (same-origin /api proxy), not the dev server: hot
      // module reloads during a run made WebKit clicks flaky (DECISIONS D32).
      command:
        "npx vite build --logLevel warn && npx vite preview --port 5174 --strictPort --bypass-lock",
      url: WEB,
      env: { KITCHEN_API_PROXY: API },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
