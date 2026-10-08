import { defineConfig, devices } from "@playwright/test";

/**
 * Сквозные тесты ключевого пути (e2e/). Нужен работающий backend на :8000 с БД и Redis (локально — `docker compose up`,
 * в CI его поднимает задание e2e). Фронтенд поднимается отсюда же (`npm run start`, нужна готовая сборка `npm run build`).
 *
 * Локально без скачивания браузера Playwright: PW_CHANNEL=chrome (или msedge) npm run test:e2e
 */
const PORT = 3000;

// Если в окружении задан системный прокси (HTTP_PROXY), проверка готовности веб-сервера уходит через него и даже к localhost
// не достучится: локальные адреса идут напрямую.
process.env.NO_PROXY = ["localhost", "127.0.0.1", process.env.NO_PROXY].filter(Boolean).join(",");

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1, // тесты файла идут по порядку и делят одного ученика
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    channel: process.env.PW_CHANNEL || undefined,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run start",
    url: `http://localhost:${PORT}/login`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
