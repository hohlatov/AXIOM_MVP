import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type APIRequestContext, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { record, replay } from "./api";

/**
 * Эталонные снимки экранов ученика: 3 ширины, 2 темы. Как запускать, обновлять и перезаписывать данные: README.md рядом.
 * Ученики из axiom-backend/app/demo_seed.py: «Маша» занимается месяц, «Дима» только что задал цель.
 */
const RECORD = process.env.VISUAL_RECORD === "1";
const API_URL = process.env.VISUAL_API_URL ?? "http://localhost:8001";
const WIDTHS = [375, 768, 1440];
/** Дизайн-концепция (styles/README.md): снимки складываются в test-results/concepts для просмотра, с эталоном не сравниваются. */
const CONCEPT = process.env.VISUAL_CONCEPT;
const THEMES = CONCEPT ? (["light"] as const) : (["light", "dark"] as const);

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
    if (!CONCEPT) await page.locator("summary", { hasText: "Темы по порядку" }).click(); // в концепциях траектория открыта сразу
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
      if (CONCEPT) await page.addInitScript((id) => sessionStorage.setItem("axiom-concept", id), CONCEPT);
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
      if (CONCEPT) {
        // цвет страницы берётся из концепции: без флага в сборке или при сбое переключателя тест падает, а не снимает нынешний вид
        expect(await page.locator("html").getAttribute("data-concept")).toBe(CONCEPT);
        await expect(page.locator(".conceptSwitch")).toHaveCount(1);
        await page.screenshot({ path: `test-results/concepts/${CONCEPT}/${name}.png`, fullPage: true, animations: "disabled", style: readFileSync(join(__dirname, "hide.css"), "utf8") });
      } else await expect.soft(page).toHaveScreenshot(`${name}.png`, { fullPage: true });
      expect(unknown, "запросы, которых нет в записи").toEqual([]);
      await context.close();
    });
  }
}

test("no-concepts-in-build", () => {
  test.skip(RECORD || !!CONCEPT || process.env.NEXT_PUBLIC_CONCEPT_PREVIEW === "1", "сборка для сравнения концепций");
  const root = join(__dirname, "..", ".next", "static");
  const files = readdirSync(root, { recursive: true, encoding: "utf8" }).filter((f) => /\.(js|css)$/.test(f));
  expect(files.length).toBeGreaterThan(0);
  expect(files.filter((f) => /data-concept|conceptSwitch|axiom-concept/.test(readFileSync(join(root, f), "utf8")))).toEqual([]);
});

// Критерий кабинета: на невысоком телефоне главное действие видно без прокрутки. Нынешний вид его не проходит, поэтому только концепции
for (const [name, action] of [["home", "Начать урок"], ["home-new", "Начать"]] as const) {
  test(`main-action-${name}`, async ({ browser }) => {
    test.skip(RECORD || !CONCEPT, "только для концепций");
    const screen = SCREENS.find((s) => s.name === name)!;
    const { context, page } = await openContext(browser, screen, "light", 375);
    await page.setViewportSize({ width: 375, height: 667 });
    await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
    const unknown = await replay(page, name);
    await screen.open(page);
    await expect(page.locator("html")).toHaveAttribute("data-concept", CONCEPT!);
    await expect(page.locator(".homeHero .gLevel")).toBeVisible(); // шапка догрузилась, кнопка на своём месте
    await page.evaluate(() => document.fonts.ready);
    const button = (await page.locator(".homeActions .primary", { hasText: action }).boundingBox())!;
    const tabs = (await page.locator(".mobileTabs").boundingBox())!;
    expect(button.y + button.height).toBeLessThanOrEqual(tabs.y);
    expect(unknown, "запросы, которых нет в записи").toEqual([]);
    await context.close();
  });
}

// Пять статусов различаются подписью и значком, а не только цветом. В записанных данных нет закрытой темы, поэтому подменяем одну
for (const width of [...WIDTHS, 1024, 1366]) test(`trajectory-statuses-${width}`, async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "home-topics")!;
  const { context, page } = await openContext(browser, screen, "light", width);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  await page.route("**/api/v1/path", async (route) => {
    const tape = JSON.parse(readFileSync(join(__dirname, "data", `${screen.name}.json`), "utf8"));
    const body = JSON.parse(tape.replies["GET /api/v1/path"][0].body);
    body.steps[5].status = "locked";
    const origin = (await route.request().headerValue("origin")) ?? "*";
    await route.fulfill({ json: body, headers: { "access-control-allow-origin": origin, "access-control-allow-credentials": "true" } });
  });
  await screen.open(page);
  const list = page.getByRole("list", { name: "Темы по порядку" });
  const seen = await list.locator("li").evaluateAll((items) => items.map((li) => {
    const mark = li.querySelector(".trajectoryMark")!, icon = getComputedStyle(mark, "::before");
    const icons = icon.content === "none" ? (mark.textContent === "✓" ? "✓" : "номер") : icon.maskImage;
    return { status: li.getAttribute("data-status"), label: li.querySelector(".trajectoryStatus")!.textContent, icons };
  }));
  const byStatus = new Map(seen.map((s) => [s.status, s]));
  expect(byStatus.size).toBe(5);
  for (const key of ["label", "icons"] as const) expect(new Set([...byStatus.values()].map((s) => s[key])).size, key).toBe(5);
  await expect(list.locator('[aria-current="step"]')).toHaveCount(1);
  // подписи не налезают друг на друга
  const broken = await list.locator("li").evaluateAll((items) => items.filter((li) => {
    const title = li.querySelector(".trajectoryTitle")!, t = title.getBoundingClientRect(), s = li.querySelector(".trajectoryStatus")!.getBoundingClientRect();
    return title.scrollWidth > title.clientWidth || (s.left < t.right && t.left < s.right && s.top < t.bottom - 1 && t.top < s.bottom - 1);
  }).map((li) => li.textContent));
  expect(broken, "подписи налезают").toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "прокрутка вбок").toBeLessThanOrEqual(0);
  await list.screenshot({ path: `test-results/concepts/${CONCEPT}/trajectory-${width}.png`, animations: "disabled", style: readFileSync(join(__dirname, "hide.css"), "utf8") });
  await context.close();
});

test("concept-switch", async ({ browser }) => {
  test.skip(RECORD || process.env.NEXT_PUBLIC_CONCEPT_PREVIEW !== "1", "в обычной сборке переключателя нет");
  const context = await browser.newContext({ colorScheme: "dark" });
  const page = await context.newPage();
  await replay(page, "login");
  await page.goto("/login");
  const html = page.locator("html");
  const button = (name: string) => page.getByRole("group", { name: "Дизайн-концепция" }).getByRole("button", { name });
  await expect(button("Сейчас")).toHaveAttribute("aria-pressed", "true");
  await button("Flow").click();
  await expect(html).toHaveAttribute("data-concept", "flow");
  await expect(html).toHaveAttribute("data-theme", "light"); // концепции есть только в светлой теме
  await page.reload();
  await expect(button("Flow")).toHaveAttribute("aria-pressed", "true");
  await page.evaluate(() => localStorage.setItem("axiom-theme", "dark")); // тёмную тему включили в другой вкладке
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "light");
  const other = await context.newPage(); // у другой вкладки свой выбор
  await replay(other, "login");
  await other.goto("/login");
  await expect(other.locator("html")).not.toHaveAttribute("data-concept", /./);
  await button("Сейчас").click();
  await expect(html).not.toHaveAttribute("data-concept", /./);
  await context.close();
});
