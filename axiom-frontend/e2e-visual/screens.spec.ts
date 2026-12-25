import { readFileSync } from "node:fs";

import { expect, test, type APIRequestContext, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { record, replay } from "./api";

/**
 * Эталонные снимки экранов ученика: 3 ширины, 2 темы. Как запускать, обновлять и перезаписывать данные: README.md рядом.
 * Ученики из axiom-backend/app/demo_seed.py: «Маша» занимается месяц, «Дима» только что задал цель.
 */
const RECORD = process.env.VISUAL_RECORD === "1";
const API_URL = process.env.VISUAL_API_URL ?? "http://localhost:8001";
const WIDTHS = [375, 768, 1440];
const THEMES = ["light", "dark"] as const;

type Student = "masha" | "dima";
type Screen = { name: string; student?: Student; open: (page: Page) => Promise<void>; prepare?: (api: APIRequestContext) => Promise<void> };

const goto = (url: string, ready: (page: Page) => Promise<void>) => async (page: Page) => {
  await page.goto(url);
  await ready(page);
};
const sees = (text: string | RegExp) => (page: Page) => expect(page.getByText(text).first()).toBeVisible();
const heading = (name: string | RegExp) => (page: Page) => expect(page.getByRole("heading", { name }).first()).toBeVisible();

const card = (page: Page) => page.getByRole("article", { name: "Задание 9" });
const openTask = goto("/oge?number=9", (page) => expect(card(page).getByLabel("Ответ на задание 9")).toBeVisible());
const wrongAnswer = async (page: Page) => {
  await openTask(page);
  await card(page).getByLabel("Ответ на задание 9").fill("-99999");
  await card(page).getByRole("button", { name: "Проверить" }).click();
  await expect(card(page).getByText(/Не сошлось/)).toBeVisible();
};

/** Вариант с ответами на 6–19: каждый третий неверный. Верные ответы берутся из тестовой базы, см. README.md. */
async function answeredVariant(api: APIRequestContext) {
  const answers = JSON.parse(readFileSync(process.env.VISUAL_ANSWERS ?? "", "utf8")) as Record<string, string>;
  const variant = await (await api.post(`${API_URL}/api/v1/oge/variants`)).json();
  const tasks = (variant.tasks as { id: string; number: number }[]).filter((t) => t.number >= 6 && t.number <= 19);
  expect(tasks).toHaveLength(14);
  for (const t of tasks) {
    const res = await api.post(`${API_URL}/api/v1/oge/answer`,
      { data: { task_id: t.id, variant_id: variant.id, answer: t.number % 3 === 0 ? "-99999" : answers[t.id] } });
    expect(res.ok(), await res.text()).toBe(true);
  }
}

// Порядок важен при записи: ошибка в задании попадает в журнал, который снимается позже.
const SCREENS: Screen[] = [
  { name: "landing", open: goto("/", heading(/Знай, где ты стоишь/)) },
  { name: "login", open: goto("/login", async (page) => expect(page.getByLabel("Email")).toBeVisible()) },
  { name: "login-error", open: async (page) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill("nobody@example.com");
    await page.getByLabel("Пароль").fill("wrong-password-1");
    await page.getByRole("button", { name: "Войти", exact: true }).click();
    await sees("Неверный email или пароль")(page);
  } },
  { name: "register", open: goto("/register", async (page) => expect(page.getByLabel("Email")).toBeVisible()) },
  { name: "home-new", student: "dima", open: goto("/path", heading("Узнать свой уровень")) },
  { name: "me-new", student: "dima", open: goto("/me", sees("Витрина")) },
  { name: "home", student: "masha", open: goto("/path", sees("Задания дня")) },
  { name: "home-topics", student: "masha", open: goto("/path", async (page) => {
    await page.locator("summary", { hasText: "Темы по порядку" }).click();
    await expect(page.getByRole("list", { name: "Темы по порядку" })).toBeVisible();
  }) },
  { name: "lessons", student: "masha", open: goto("/lessons", heading("Следующий урок")) },
  { name: "lesson", student: "masha", open: async (page) => {
    await page.goto("/lessons");
    await page.getByRole("button", { name: "Начать урок" }).first().click();
    await expect(page.getByRole("button", { name: "Прервать, продолжу позже" })).toBeVisible();
  } },
  { name: "practice", student: "masha", open: goto("/practice", sees("Твой путь")) },
  { name: "task", student: "masha", open: openTask },
  { name: "task-wrong", student: "masha", open: wrongAnswer },
  { name: "task-solution", student: "masha", open: async (page) => {
    await wrongAnswer(page);
    await card(page).getByRole("button", { name: "Показать решение" }).click();
    await expect(card(page).getByText(/Ответ:/).first()).toBeVisible();
  } },
  { name: "mistakes", student: "masha", open: goto("/mistakes", sees("Твой ответ:")) },
  { name: "result", student: "masha", prepare: answeredVariant, open: async (page) => {
    await page.goto("/oge");
    await page.getByRole("button", { name: "Завершить" }).click();
    await sees("Вариант завершён")(page);
    await heading("Разбор варианта")(page);
  } },
  { name: "me", student: "masha", open: goto("/me", sees("Витрина")) },
  { name: "achievements", student: "masha", open: goto("/me?tab=achievements", sees(/Достижения · \d+ из/)) },
  { name: "assistant", student: "masha", open: goto("/assistant", heading("AI-репетитор")) },
];

type Session = Awaited<ReturnType<BrowserContext["storageState"]>>;
const sessions: Partial<Record<Student, Session>> = {};

async function signIn(context: BrowserContext, student: Student) {
  if (!RECORD) {
    // при воспроизведении достаточно маркера «сессия есть» (lib/api.ts, hasSession): настоящего входа нет
    await context.addCookies([{ name: "axiom_session", value: "1", domain: "localhost", path: "/" }]);
    return;
  }
  if (!sessions[student]) {
    const res = await context.request.post(`${API_URL}/api/v1/auth/login`,
      { data: { email: `demo_${student}@example.com`, password: process.env.DEMO_PASSWORD } });
    expect(res.ok(), await res.text()).toBe(true);
    sessions[student] = await context.storageState();
  }
  await context.addCookies(sessions[student]!.cookies);
}

async function openContext(browser: Browser, screen: Screen, theme: "light" | "dark", width: number) {
  const context = await browser.newContext({
    colorScheme: theme,
    viewport: { width, height: width < 768 ? 812 : 900 },
    extraHTTPHeaders: RECORD ? { "X-Requested-With": "axiom" } : undefined,
  });
  if (screen.student) await signIn(context, screen.student);
  return { context, page: await context.newPage() };
}

for (const screen of SCREENS) {
  if (RECORD) {
    test(`запись: ${screen.name}`, async ({ browser }) => {
      const { context, page } = await openContext(browser, screen, "light", 1440);
      await screen.prepare?.(context.request);
      const save = record(page, screen.name, !!screen.student);
      await screen.open(page);
      await page.waitForLoadState("networkidle");
      await save();
      await context.close();
    });
    continue;
  }
  for (const theme of THEMES) for (const width of WIDTHS) {
    const name = `${screen.name}-${theme}-${width}`;
    test(name, async ({ browser }) => {
      // каждая ширина с чистой страницы: после смены размера в той же вкладке остаются следы прежней отрисовки
      const { context, page } = await openContext(browser, screen, theme, width);
      const unknown = await replay(page, screen.name);
      await screen.open(page);
      await page.waitForLoadState("networkidle");
      await page.mouse.move(0, 0);
      await page.evaluate(async () => {
        (document.activeElement as HTMLElement | null)?.blur();
        window.scrollTo(0, 0);
        await document.fonts.ready;
      });
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect.soft(over, "прокрутка вбок").toBeLessThanOrEqual(0);
      await expect.soft(page).toHaveScreenshot(`${name}.png`, { fullPage: true });
      expect(unknown, "запросы, которых нет в записи").toEqual([]);
      await context.close();
    });
  }
}
