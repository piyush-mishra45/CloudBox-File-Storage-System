import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
const win = process.platform === "win32",
  python = win ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python";
const baseURL = "http://localhost:5178";
const root = ".private/e2e-" + randomUUID();
export default defineConfig({
  testDir: "tests",
  testMatch: "*.spec.ts",
  workers: 1,
  timeout: 60000,
  use: { baseURL, channel: win ? "msedge" : undefined },
  webServer: [
    {
      command:
        python +
        " -m alembic upgrade head && " +
        python +
        " -m uvicorn app.main:app --port 8018 --no-access-log",
      cwd: "../backend",
      url: "http://127.0.0.1:8018/api/v1/readiness",
      env: {
        APP_ENV: "test",
        SESSION_SECRET: randomUUID(),
        STORAGE_BACKEND: "local",
        DATABASE_URL: "sqlite:///" + root + "/app.db",
        LOCAL_STORAGE_ROOT: root + "/objects",
        REDIS_URL: "",
        FRONTEND_ORIGIN: baseURL,
      },
    },
    {
      command: "node node_modules/vite/bin/vite.js --port 5178",
      url: baseURL,
      env: { CB_API: "http://127.0.0.1:8018" },
    },
  ],
});
