import { defineConfig, devices } from "@playwright/test";

/**
 * Эталонные снимки экранов (e2e-visual/README.md). Отдельная настройка, чтобы обычный `npm run test:e2e` и CI их не запускали:
 * снимок зависит от шрифтов системы, на Windows и Linux он разный. Сервер, база и ИИ-сервис не нужны.
 */
const PORT = 3100; // не 3000: там может работать стенд docker compose

process.env.NO_PROXY = ["localhost", "127.0.0.1", process.env.NO_PROXY].filter(Boolean).join(",");

const record = process.env.VISUAL_RECORD === "1";

export default defineConfig({
  testDir: "./e2e-visual",
  timeout: 90_000,
  expect: {
    timeout: 15_000,
    // Стандартный допуск 0.2 не замечает сдвига фирменного цвета на несколько единиц; 0.01 прощает 2–7 ступеней из 255, смотря по каналу.
    // maxDiffPixels – сглаживание на скруглениях: от прогона к прогону меняется несколько десятков пикселей
    toHaveScreenshot: { animations: "disabled", caret: "hide", threshold: 0.01, maxDiffPixels: 100, stylePath: "./e2e-visual/hide.css" },
  },
  fullyParallel: !record,
  workers: record ? 1 : 4, // при записи экраны идут по порядку и делят одного ученика
  reporter: "list",
  outputDir: "test-results/visual",
  updateSnapshots: "none", // нет эталона – ошибка, а не молчаливая запись нового; снять эталон: --update-snapshots=all
  snapshotPathTemplate: "{testDir}/snapshots/{platform}/{arg}{ext}",
  use: {
    baseURL: `http://localhost:${PORT}`,
    locale: "ru-RU",
    timezoneId: "Europe/Moscow",
    channel: process.env.PW_CHANNEL || undefined,
  },
  // без видеокарты: градиенты и размытие на ней от раза к разу чуть отличаются
  projects: [{
    name: "chromium",
    use: { ...devices["Desktop Chrome"], launchOptions: { args: ["--disable-gpu", "--force-color-profile=srgb"] } },
  }],
  webServer: {
    command: `npm run start -- -p ${PORT}`,
    url: `http://localhost:${PORT}/login`,
    reuseExistingServer: false, // чужое приложение на порту – ошибка, а не проверка старой сборки
    timeout: 120_000,
  },
});
