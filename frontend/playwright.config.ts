import { defineConfig, devices } from "@playwright/test";

const run = `storage/e2e-${Date.now()}`;
const local = "http://127.0.0.1:5187";
const backend = "http://127.0.0.1:8017";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  retries: 0,
  timeout: 45_000,
  expect: { timeout: 12_000 },
  use: {
    baseURL: process.env.E2E_BASE_URL || local,
    trace: "retain-on-failure",
  },
  webServer: process.env.E2E_BASE_URL ? undefined : [
    {
      command: (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python") +
        " -m uvicorn app.main:app --port 8017",
      cwd: "../backend",
      url: backend + "/api/v1/ready",
      env: {
        APP_ENV: "testing",
        DATABASE_URL: `sqlite:///./${run}/demo.db`,
        STORAGE_DIR: run,
        CHECKPOINT_DB_PATH: `${run}/checkpoints.db`,
        CORS_ORIGINS: local,
        OLLAMA_BASE_URL: "http://127.0.0.1:1",
      },
    },
    {
      command: "npm run dev -- --port 5187 --strictPort",
      url: local,
      env: { VITE_API_BASE_URL: backend },
    },
  ],
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"], channel: process.env.CHROME_CHANNEL || undefined } },
  ],
});
