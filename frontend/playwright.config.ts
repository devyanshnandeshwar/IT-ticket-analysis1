import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45000,
  use: { baseURL: "http://localhost:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], channel: process.env.PLAYWRIGHT_CHANNEL } }],
  webServer: [
    {
      command:
        "cd .. && APP_MODE=demo OPENAI_API_KEY= DATABASE_URL= .venv/bin/python -m uvicorn backend.tests.intake_fixture:browser_app --factory --host 127.0.0.1 --port 8000",
      url: "http://localhost:8000/health",
      reuseExistingServer: false,
      timeout: 30000,
    },
    {
      command:
        "cd .. && .venv/bin/python -m http.server 3000 --bind 127.0.0.1 --directory frontend/out",
      url: "http://localhost:3000",
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
});
