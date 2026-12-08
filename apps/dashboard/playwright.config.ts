import { defineConfig } from "@playwright/test";

// The E2E starts the API and the dashboard itself; see scripts/run_e2e.py for the servers.
export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  retries: 0,
  workers: process.env.CI ? 2 : undefined,
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
  },
  reporter: [["list"]],
});
