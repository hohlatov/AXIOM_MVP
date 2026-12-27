import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type APIRequestContext, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { flowTokens } from "../lib/look";
import { record, replay, type TapeLook } from "./api";

/**
 * Эталонные снимки экранов ученика: 3 ширины, 2 темы. Как запускать, обновлять и перезаписывать данные: README.md рядом.
 * Ученики из axiom-backend/app/demo_seed.py: «Маша» занимается месяц, «Дима» только что задал цель.
 */
const RECORD = process.env.VISUAL_RECORD === "1";
const API_URL = process.env.VISUAL_API_URL ?? "http://localhost:8001";
const WIDTHS = [375, 768, 1440];
/** Дизайн-концепция (styles/README.md): снимки складываются в test-results/concepts для просмотра, с эталоном не сравниваются. */
const CONCEPT = process.env.VISUAL_CONCEPT;
const THEMES = ["light", "dark"] as const;
type Theme = (typeof THEMES)[number];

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

async function openContext(browser: Browser, screen: Screen, theme: Theme, width: number) {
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
  const narrow = await list.evaluate((el) => [...el.querySelectorAll("li a")].filter((x) => getComputedStyle(x).display.startsWith("inline")).map((x) => x.textContent!.trim().slice(0, 40)));
  expect(narrow, "строка темы сжалась по тексту").toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "прокрутка вбок").toBeLessThanOrEqual(0);
  await list.screenshot({ path: `test-results/concepts/${CONCEPT}/trajectory-${width}.png`, animations: "disabled", style: readFileSync(join(__dirname, "hide.css"), "utf8") });
  await context.close();
});

/** Свой ответ сервера вместо записанного. */
const answerWith = (page: Page, url: string, body: () => unknown, method?: string) => page.route(url, async (route) => {
  if (route.request().method() === "OPTIONS" || (method && route.request().method() !== method)) return route.fallback();
  const origin = (await route.request().headerValue("origin")) ?? "*";
  await route.fulfill({ json: body(), headers: { "access-control-allow-origin": origin, "access-control-allow-credentials": "true" } });
});

// Урок и тренажёр на телефоне: по номерам и знакам легко попасть, широкие формулы не обрезаны и не двигают страницу.
// В записанных данных формулы короткие, поэтому подставляем самые широкие из банков заданий
const WIDE = [
  String.raw`Постройте график функции \[y=\begin{cases}-x^2-10x-20,&x\ge -7,\\x+8,&x<-7.\end{cases}\] и ответьте на вопрос.`,
  String.raw`Пары: $(4;6),(5;5),(6;4),(1;6),(2;5),(3;4),(4;3),(5;2),(6;1)$.`,
  String.raw`Найдите $\sqrt{\dfrac{\dfrac{a^2+2ab+b^2}{a-b}+\dfrac{a^2-2ab+b^2}{a+b}}{\dfrac{1}{a^2-b^2}+\dfrac{1}{a^2+b^2}}+\dfrac{1234567}{89}}$ и запишите ответ.`,
].join(" ");
for (const [name, field, grid] of [["practice", "statement", ".skillsNumberGrid"], ["task", "question", ".numberGrid"]] as const) for (const options of [false, true]) {
  test(`study-${name}${options ? "-options" : ""}-375`, async ({ browser }) => {
    test.skip(RECORD || !CONCEPT, "только для концепций");
    const screen = SCREENS.find((s) => s.name === name)!;
    const { context, page } = await openContext(browser, screen, "light", 375);
    await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
    await replay(page, name);
    const key = name === "practice" ? "POST /api/v1/practice/6/next" : "GET /api/v1/oge/numbers/9";
    await answerWith(page, `**${key.split(" ")[1]}`, () => {
      const tape = JSON.parse(readFileSync(join(__dirname, "data", `${name}.json`), "utf8"));
      const body = JSON.parse(tape.replies[key][0].body);
      const task = body.tasks?.[0] ?? body;
      task[field] = WIDE;
      if (options) task.options = [WIDE, "$1$"];
      return body;
    });
    if (options) {
      await page.goto(name === "practice" ? "/practice" : "/oge?number=9");
      await expect(page.locator("article").getByText("Пары:").nth(1)).toBeVisible();
    } else await screen.open(page);
    await expect(page.locator("html")).toHaveAttribute("data-concept", CONCEPT!);
    await page.evaluate(() => document.fonts.ready);

    await expect(page.locator(`${grid} button`)).toHaveCount(name === "practice" ? 25 : 21);
    const small = await page.locator(`${grid} button, .mathTextToolbar button, .practiceDifficulty button, article ol button`).evaluateAll((all) =>
      all.map((b) => ({ text: b.textContent, r: b.getBoundingClientRect() })).filter(({ r }) => r.width < 43.9 || r.height < 43.9).map(({ text }) => text));
    expect(small, "кнопки меньше 44 px").toEqual([]);

    const formulas = await page.locator("article .katex-base").evaluateAll((all) => all.map((base) => {
      let box = base.parentElement!;
      while (!/auto|scroll/.test(getComputedStyle(box).overflowX)) { if (box === document.body) return "нет прокрутки"; box = box.parentElement!; }
      const f = base.getBoundingClientRect(), b = box.getBoundingClientRect();
      const reachable = f.right - b.left + box.scrollLeft <= box.scrollWidth + 1;
      const whole = f.top >= b.top - 0.5 && f.bottom <= b.bottom + 0.5 && box.scrollHeight <= box.clientHeight + 1;
      return !reachable ? "справа не долистать" : !whole ? `срезана по высоте: ${box.scrollHeight} из ${box.clientHeight}` : box.scrollWidth > box.clientWidth ? "прокрутка" : "целиком";
    }));
    expect(formulas).toContain("прокрутка"); // широкая формула на месте, иначе проверять нечего
    expect(formulas.filter((x) => !["прокрутка", "целиком"].includes(x))).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "прокрутка вбок").toBeLessThanOrEqual(0);
    await page.screenshot({ path: `test-results/concepts/${CONCEPT}/study-${name}${options ? "-options" : ""}-375.png`, fullPage: true, animations: "disabled", style: readFileSync(join(__dirname, "hide.css"), "utf8") });
    await context.close();
  });
}

// Одно главное действие: до ответа «Проверить», после верного ответа «Следующее задание». Вердикт с формулой – с теми же полями, что и без неё
test("study-next-action", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "practice")!;
  const { context, page } = await openContext(browser, screen, "light", 1440);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  const tape = JSON.parse(readFileSync(join(__dirname, "data", `${screen.name}.json`), "utf8"));
  const progress = JSON.parse(tape.replies["GET /api/v1/practice/6/progress?branch=guided"][0].body);
  await answerWith(page, "**/api/v1/practice/6/check", () => ({ correct: true, verdict: "Верно: $\\frac{4}{5}$", first_try: true, progress }));
  await screen.open(page);
  const color = (name: string) => page.getByRole("button", { name }).evaluate((b) => getComputedStyle(b).backgroundColor);
  const main = await color("Проверить");
  expect(await color("Следующее задание")).not.toBe(main);
  await page.getByLabel("Ответ", { exact: true }).fill("4/5");
  await page.getByRole("button", { name: "Проверить" }).click();
  const verdict = page.locator(".okFeedback");
  await expect(verdict).toBeVisible();
  expect(await verdict.evaluate((p) => getComputedStyle(p).paddingTop)).toBe("10px");
  await page.mouse.move(0, 0);
  await expect.poll(() => color("Следующее задание")).toBe(main);
  await context.close();
});

// Диалог «Решаем вместе» с формулами прокручивается вверх, к прежним репликам
test("study-together", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "task")!;
  const { context, page } = await openContext(browser, screen, "light", 375);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  await answerWith(page, "**/api/v1/oge/together", () => ({ reply: `${WIDE} ${WIDE}`, step_ok: null, done: false, ai_used: true }));
  await screen.open(page);
  await page.getByRole("button", { name: "Решаем вместе" }).click();
  const list = page.getByRole("region", { name: "Решаем вместе" }).locator("ol");
  await expect(list.locator(".katex").first()).toBeAttached();
  expect(await list.evaluate((ol) => ({ y: getComputedStyle(ol).overflowY, long: ol.scrollHeight > ol.clientHeight, wide: ol.scrollWidth > ol.clientWidth }))).toEqual({ y: "auto", long: true, wide: false });
  await context.close();
});

// Неверный ответ: один спокойный вид в тренажёре и в задании ОГЭ, без красного
test("result-miss", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const look = (page: Page) => page.locator(".answerMiss").evaluate((p) => { const s = getComputedStyle(p); return [s.color, s.backgroundColor, s.borderColor, s.borderRadius, s.paddingTop, s.fontSize]; });
  const seen: string[][] = [];
  for (const name of ["practice", "task-wrong"]) {
    const screen = SCREENS.find((s) => s.name === name)!;
    const { context, page } = await openContext(browser, screen, "light", 375);
    await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
    await replay(page, name);
    if (name === "practice") {
      const tape = JSON.parse(readFileSync(join(__dirname, "data", "practice.json"), "utf8"));
      const progress = JSON.parse(tape.replies["GET /api/v1/practice/6/progress?branch=guided"][0].body);
      await answerWith(page, "**/api/v1/practice/6/check", () => ({ correct: false, verdict: "Пока неверно", hint: "Сложи числители.", first_try: false, progress }));
    }
    await screen.open(page);
    if (name === "practice") {
      await page.getByLabel("Ответ", { exact: true }).fill("1");
      await page.getByRole("button", { name: "Проверить" }).click();
      await expect(page.getByRole("note", { name: "Подсказка" })).toBeVisible(); // следующий шаг на месте
    }
    await expect(page.locator(".answerMiss")).toBeVisible();
    seen.push(await look(page));
    await page.screenshot({ path: `test-results/concepts/${CONCEPT}/miss-${name}-375.png`, fullPage: true, animations: "disabled", style: readFileSync(join(__dirname, "hide.css"), "utf8") });
    await context.close();
  }
  expect(seen[1]).toEqual(seen[0]);
  expect(seen[0].slice(0, 3).filter((c) => /^rgb/.test(c)).filter((c) => { const [r, g, b] = c.match(/[\d.]+/g)!.map(Number); return r > g + 60 && r > b + 60; }), "красное").toEqual([]);
});

// Тренировка по номерам: пока ответа нет, главное – «Проверить», после верного ответа – «Следующий»
test("result-oge-next", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "task")!;
  const { context, page } = await openContext(browser, screen, "light", 1440);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  const reply = JSON.parse(JSON.parse(readFileSync(join(__dirname, "data", "task-wrong.json"), "utf8")).replies["POST /api/v1/oge/answer"][0].body);
  await answerWith(page, "**/api/v1/oge/answer", () => ({ ...reply, is_correct: true, error_title: null, error_hint: null }));
  await screen.open(page);
  const color = (name: RegExp) => page.getByRole("button", { name }).evaluate((b) => getComputedStyle(b).backgroundColor);
  const main = await color(/^Проверить$/);
  expect(await color(/^Следующий/)).not.toBe(main);
  await card(page).getByLabel("Ответ на задание 9").fill("1");
  await card(page).getByRole("button", { name: "Проверить" }).click();
  await expect(card(page).getByText("Верно", { exact: true })).toBeVisible();
  await page.mouse.move(0, 0);
  await expect.poll(() => color(/^Следующий/)).toBe(main);
  await context.close();
});

/** Подписи кнопок цвета главной: сколько их и какие. */
const mainButtons = async (page: Page) => {
  await page.mouse.move(0, 0);
  return page.locator(".appMain button").evaluateAll((all) => {
    const probe = document.createElement("i");
    probe.style.color = "rgb(var(--signal))";
    document.body.append(probe);
    const signal = getComputedStyle(probe).color;
    probe.remove();
    return all.filter((b) => b.checkVisibility() && !b.closest(".numberGrid") && getComputedStyle(b).backgroundColor === signal).map((b) => b.textContent!.trim());
  });
};

// После варианта с ошибками главный шаг один – перерешать их; на невысоком телефоне он виден без прокрутки
test("result-next-step", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "result")!;
  const { context, page } = await openContext(browser, screen, "light", 375);
  await page.setViewportSize({ width: 375, height: 667 });
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  await screen.open(page);
  await page.evaluate(() => { window.scrollTo(0, 0); return document.fonts.ready; });
  expect(await mainButtons(page)).toEqual(["Перерешать ошибки (10)"]);
  const button = (await page.getByRole("button", { name: /^Перерешать ошибки/ }).boundingBox())!, tabs = (await page.locator(".mobileTabs").boundingBox())!;
  expect(button.y + button.height).toBeLessThanOrEqual(tabs.y);
  // перерешивание: сначала ответ (похожее задание в записи не загружается, остаётся исходное)
  await page.getByRole("button", { name: /^Перерешать ошибки/ }).click();
  await expect(page.getByRole("button", { name: "Проверить" })).toBeVisible();
  await expect.poll(() => mainButtons(page)).toEqual(["Проверить"]);
  await context.close();
});

// То же для задания с выбором ответа: пока вариант не выбран, «Следующее задание» не зовёт его пропустить
test("result-retry-options", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "result")!;
  const { context, page } = await openContext(browser, screen, "light", 1440);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  const tape = JSON.parse(readFileSync(join(__dirname, "data", "result.json"), "utf8"));
  const review = JSON.parse(tape.replies[Object.keys(tape.replies).find((k) => k.endsWith("/review"))!][0].body);
  review.items[0].task.options = ["1", "2"];
  review.items = review.items.slice(0, 1); // ошибка одна, она же последняя
  const reply = JSON.parse(JSON.parse(readFileSync(join(__dirname, "data", "task-wrong.json"), "utf8")).replies["POST /api/v1/oge/answer"][0].body);
  await answerWith(page, "**/api/v1/oge/answer", () => ({ ...reply, is_correct: true, error_title: null, error_hint: null }));
  await answerWith(page, "**/oge/variants/*/review", () => review);
  await screen.open(page);
  await page.getByRole("button", { name: /^Перерешать ошибки/ }).click();
  await expect(page.getByRole("list", { name: "Варианты ответа" })).toBeVisible();
  await expect.poll(() => mainButtons(page)).toEqual([]);
  await page.getByRole("list", { name: "Варианты ответа" }).getByRole("button").first().click();
  await expect.poll(() => mainButtons(page)).toEqual(["← К разбору"]);
  await context.close();
});

// Идущий вариант: «Проверить», после верного ответа и у решённого номера – «Следующее задание», у решённого последнего – «Завершить»
test("result-variant-next", async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  const screen = SCREENS.find((s) => s.name === "result")!;
  const { context, page } = await openContext(browser, screen, "light", 1440);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  await replay(page, screen.name);
  const read = (name: string) => JSON.parse(readFileSync(join(__dirname, "data", `${name}.json`), "utf8")).replies;
  const variant = JSON.parse(read("result")["GET /api/v1/oge/variants/current"][0].body);
  await answerWith(page, "**/oge/variants/current", () => ({ ...variant, solved: [...variant.solved, 25], part2: { "25": 2 } }));
  // решение на полный балл осталось от тренировки: в варианте №20 ещё не проверен
  await answerWith(page, "**/oge/tasks/*/submission", () => ({ work: null, result: {
    score: 2, max_score: 2, ai_used: true, verdict: "", strengths: [], issues: [], next_step: "", structural: { status: "not_applicable", findings: [] }, reference_solution: null, xp_awarded: 0, variant_points: null,
  } }));
  const reply = JSON.parse(read("task-wrong")["POST /api/v1/oge/answer"][0].body);
  await answerWith(page, "**/api/v1/oge/answer", () => ({ ...reply, is_correct: true, counted: true, error_title: null, error_hint: null }));
  await page.goto("/oge");
  const pick = (n: number) => page.getByRole("button", { name: new RegExp(`^Задание ${n}(,|$)`) }).click();
  await pick(6);
  await expect.poll(() => mainButtons(page)).toEqual(["Проверить"]);
  await page.getByLabel("Ответ на задание 6").fill("1");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect.poll(() => mainButtons(page)).toEqual(["Следующее задание →"]);
  await pick(8);
  await expect.poll(() => mainButtons(page)).toEqual(["Следующее задание →"]);
  await pick(20);
  await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeEnabled();
  await expect.poll(() => mainButtons(page)).toEqual(["Проверить ещё раз"]);
  await pick(25);
  await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeEnabled();
  await expect.poll(() => mainButtons(page)).toEqual(["Завершить"]);
  await context.close();
});

// ---------- доступность: каждый экран на шести ширинах, крупный текст, клавиатура ----------
type Found = { rule: string; what: string };
type AccessScreen = Screen & { tape: string };

/** Вторая часть ОГЭ после проверки: критерии и образец раскрыты, видны редакторы решения. Записи нет, ответы подставляем. */
const part2 = (n: number): AccessScreen => ({ name: `part2-${n}`, tape: "result", student: "masha", open: async (page) => {
  await answerWith(page, "**/oge/tasks/*/submission", () => ({ work: null, result: {
    score: 1, max_score: 2, ai_used: true, verdict: "Ход решения верный, в ответе ошибка.", strengths: ["Верно выбран способ"], issues: ["Проверь знак"], next_step: "Пересчитай последний шаг.",
    structural: { status: "not_applicable", findings: [] }, reference_solution: "Образец решения: $x=5$.", xp_awarded: 0, variant_points: null,
  } }));
  await page.goto("/oge");
  await page.getByRole("button", { name: new RegExp(`^Задание ${n}(,|$)`) }).click();
  await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeEnabled();
  for (const name of ["Критерии оценивания", "Образец решения"]) {
    const block = page.locator("details", { has: page.locator("summary", { hasText: name }) });
    if (await block.getAttribute("open") === null) await block.locator("summary").click();
  }
} });
/** Завершения: урок пройден, тема освоена. Записи нет, ответы подставляем. */
const lessonDone: AccessScreen = { name: "lesson-done", tape: "lesson", student: "masha", open: async (page) => {
  const { replies } = JSON.parse(readFileSync(join(__dirname, "data", "lesson.json"), "utf8"));
  const lesson = JSON.parse(replies["POST /api/v1/topic-lessons"][0].body);
  await answerWith(page, "**/api/v1/topic-lessons", () => ({ ...lesson, title: "Производительность", position: { step: 999, index: 0, results: [] } }), "POST");
  await answerWith(page, "**/api/v1/topic-lessons/*/finish", () => ({ correct: 3, total: 3 }));
  await page.goto("/lessons");
  await page.getByRole("button", { name: "Начать урок" }).first().click();
  await page.getByRole("button", { name: "Завершить урок" }).click();
  await expect(page.getByText("Урок пройден")).toBeVisible();
} };
const topicScreen = (before: string): AccessScreen => ({ name: "topic-done", tape: "home", student: "masha", open: async (page) => {
  const none = { done: 0, target: 3 };
  await answerWith(page, "**/api/v1/trainer/skill-map?*", () => []);
  await answerWith(page, "**/api/v1/lessons", () => ({ id: "done", topic: "Неравенства", mode: "lesson", phase: "done", task: null, branch: null,
    progress: { check: none, training: none, block: 1, blocks: 1, control: none, review: none, active_seconds: 600 } }));
  await answerWith(page, "**/api/v1/lessons/done/finish", () => ({ id: "done", topic: "Неравенства", mode: "lesson", outcome: "passed", status_before: before, status_after: "mastered",
    tasks_answered: 12, correct_answers: 10, xp_earned: 80, active_minutes: 20, counted: true, not_counted_reason: null, mistakes_opened: 0, mistakes_fixed: 1,
    level: 6, level_up: false, postpone_to: null, next_topic: "Системы", rhythm: { goal: 3, done_this_week: 2 } }));
  await page.goto(`/lesson?topic=${encodeURIComponent("Неравенства")}`);
  await page.getByRole("button", { name: /Начать|Продолжить/ }).first().click();
  await expect(page.getByRole("link", { name: "Дальше: «Системы»" })).toBeVisible();
} });
const topicDone = topicScreen("in_progress");
const ACCESS_SCREENS: AccessScreen[] = [...SCREENS.map((s) => ({ ...s, tape: s.name })), part2(20), part2(22), part2(23), lessonDone, topicDone];

/** Экран в концепции без анимаций. Если концепция не включилась или ответа нет в записи, тест падает, а не проверяет другую страницу. */
async function openConcept(browser: Browser, screen: AccessScreen, theme: Theme, width: number, look?: TapeLook) {
  const { context, page } = await openContext(browser, screen, theme, width);
  await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
  const unknown = await replay(page, screen.tape, look);
  await screen.open(page);
  await page.waitForLoadState("networkidle");
  await page.addStyleTag({ content: "*, *::before, *::after { animation: none !important; transition: none !important; }" });
  await page.evaluate(() => document.fonts.ready);
  expect(await page.locator("html").getAttribute("data-concept")).toBe(CONCEPT);
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  expect(unknown, "запросы, которых нет в записи").toEqual([]);
  return { context, page };
}

/** Мелкий текст, мелкие цели нажатия и обрезанный текст. */
const measure = (page: Page, phone: boolean) => page.evaluate((onPhone): Found[] => {
  const out: Found[] = [];
  const name = (e: Element) => `${e.tagName.toLowerCase()}.${String(e.getAttribute("class") ?? "").split(/\s+/).slice(0, 3).join(".")} «${(e.getAttribute("aria-label") ?? e.textContent ?? "").trim().slice(0, 40)}»`;
  const shown = (e: Element) => e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && !e.closest(".conceptSwitch, .sr-only, .katex, svg, [aria-hidden=true]");
  const min = onPhone ? 44 : 24;
  for (const e of document.querySelectorAll("body *")) {
    if (!shown(e)) continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1 || s.clipPath === "inset(50%)" || s.clip !== "auto") continue; // спрятано для диктора
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim());
    if (own && parseFloat(s.fontSize) < 12) out.push({ rule: "текст мельче 12 px", what: `${s.fontSize} ${name(e)}` });
    if (own && s.textOverflow !== "ellipsis" && s.overflowX === "hidden" && e.scrollWidth > e.clientWidth + 1) out.push({ rule: "текст обрезан сбоку", what: name(e) });
    if (own && s.overflowY === "hidden" && e.scrollHeight > e.clientHeight + 3) out.push({ rule: "текст обрезан снизу", what: name(e) });
    if (e.matches("a[href], button, input, select, textarea, summary, [role=button], [role=tab]")) {
      const label = e.matches("input") ? e.closest("label")?.getBoundingClientRect() : undefined;
      const around = getComputedStyle(e, "::after"); // область нажатия больше самого значка
      const extra = around.content !== "none" && around.position === "absolute" ? Math.max(0, -parseFloat(around.top)) * 2 : 0;
      const w = Math.max(r.width + extra, label?.width ?? 0), h = Math.max(r.height + extra, label?.height ?? 0);
      const inText = e.matches("a") && s.display === "inline" && e.parentElement!.textContent!.trim() !== e.textContent!.trim();
      if (!inText && (h < min - 0.1 || w < min - 0.1)) out.push({ rule: `цель нажатия меньше ${min} px`, what: `${Math.round(w)}×${Math.round(h)} ${name(e)}` });
    }
  }
  return out;
}, phone);

/** Что вылезает за правый край: иначе по одному числу причину не найти. */
const outside = (page: Page) => page.evaluate(() => [...document.querySelectorAll(".appMain *, main *")]
  .filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1 && !e.closest(".katex"))
  .slice(0, 5).map((e) => `${e.tagName.toLowerCase()}.${String(e.getAttribute("class") ?? "").slice(0, 60)}`).join(" > "));

const axe = () => readFileSync(join(__dirname, "..", "node_modules", "axe-core", "axe.min.js"), "utf8");
const runAxe = async (page: Page) => {
  await page.evaluate(axe());
  return page.evaluate(async () => {
    type Rule = { id: string; nodes: { target: string[]; failureSummary: string }[] };
    const r = await (window as unknown as { axe: { run: (c: object, o: object) => Promise<{ violations: Rule[]; incomplete: Rule[] }> } }).axe
      // прокручиваемые блоки Chrome и Firefox сами делают доступными с клавиатуры, axe этого не учитывает. В Safari не так: там не проверено
      .run({ exclude: [[".conceptSwitch"]] }, { rules: { "scrollable-region-focusable": { enabled: false } }, runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] });
    return {
      bad: r.violations.flatMap((v) => v.nodes.slice(0, 4).map((n) => `${v.id} ${n.target.join(" ")} ${/contrast of [\d.]+/.exec(n.failureSummary)?.[0] ?? ""}`)),
      unsure: r.incomplete.filter((v) => v.id === "color-contrast").flatMap((v) => v.nodes.map((n) => n.target.join(" "))),
    };
  });
};
const lines = (found: Found[]) => [...new Set(found.map((f) => `${f.rule}: ${f.what}`))];

for (const theme of THEMES) for (const screen of ACCESS_SCREENS) test(`a11y-${screen.name}-${theme}`, async ({ browser }, info) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  test.setTimeout(120_000);
  const problems: string[] = [];
  // 720 – это 1440 при масштабе страницы 200 %. Тёмная тема меняет только цвета, поэтому для неё хватает ширин, где считается контраст
  for (const width of theme === "light" ? [320, 375, 720, 768, 1024, 1440] : [375, 1440]) {
    const { context, page } = await openConcept(browser, screen, theme, width);
    const aside = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (await aside() > 0) problems.push(`${width}: прокрутка вбок ${await aside()} px: ${await outside(page)}`);
    problems.push(...lines(await measure(page, width < 768)).map((x) => `${width}: ${x}`));
    if ((width === 375 || width === 1440) && screen.name.endsWith("-done")) { // остальные экраны снимают тесты выше
      await page.screenshot({ path: `test-results/concepts/${CONCEPT}/${screen.name}-${theme}-${width}.png`, style: readFileSync(join(__dirname, "hide.css"), "utf8") });
    }
    if (width === 375 || width === 1440) {
      const found = await runAxe(page);
      problems.push(...found.bad.map((x) => `${width}: axe ${x}`));
      // контраст на градиенте axe не считает: не ошибка, но список виден в отчёте (--reporter=json)
      for (const x of found.unsure) info.annotations.push({ type: "контраст проверить глазами", description: `${width}: ${x}` });
      // крупный шрифт в настройках браузера: растут размеры в rem, размеры в px остаются – для них проверяется ширина 720
      await page.addStyleTag({ content: "html { font-size: 200% !important; }" });
      if (await aside() > 0) problems.push(`${width}, текст 200 %: прокрутка вбок ${await aside()} px: ${await outside(page)}`);
      problems.push(...lines((await measure(page, width < 768)).filter((f) => f.rule.startsWith("текст обрезан"))).map((x) => `${width}, текст 200 %: ${x}`));
    }
    await context.close();
  }
  expect(problems).toEqual([]);
});

// С клавиатуры, от первого элемента до последнего: при фокусе появляется видимая рамка, шапка и нижнее меню элемент не закрывают, фокус не ходит по кругу
for (const theme of THEMES) for (const screen of ACCESS_SCREENS) test(`keyboard-${screen.name}-${theme}`, async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  test.setTimeout(120_000);
  const problems: string[] = [];
  for (const width of [375, 1440]) {
    const { context, page } = await openConcept(browser, screen, theme, width);
    await page.evaluate(() => {
      // обход – с начала страницы, а не с места последнего нажатия
      const start = document.createElement("button");
      document.body.prepend(start);
      start.focus();
      start.remove();
      window.scrollTo(0, 0);
      // вид без фокуса: обычная тень кнопки – не рамка
      const look = (e: Element) => { const s = getComputedStyle(e); return { outline: `${s.outlineStyle} ${s.outlineWidth} ${s.outlineColor}`, shadow: s.boxShadow }; };
      const before = new Map([...document.querySelectorAll("body *")].map((e) => [e, look(e)]));
      Object.assign(window, { focusLook: look, focusBefore: before, focusSeen: new Set() });
    });
    let last = "", done = false, count = 0;
    for (let i = 0; i < 300 && !done; i++) {
      await page.keyboard.press("Tab");
      const f = await page.evaluate(() => {
        const w = window as unknown as { focusLook: (e: Element) => { outline: string; shadow: string }; focusBefore: Map<Element, { outline: string; shadow: string }>; focusSeen: Set<Element> };
        const e = document.activeElement as HTMLElement;
        if (!e || e === document.body) return null;
        const again = w.focusSeen.has(e);
        w.focusSeen.add(e);
        const s = getComputedStyle(e), r = e.getBoundingClientRect(), now = w.focusLook(e), was = w.focusBefore.get(e) ?? { outline: "", shadow: "none" };
        const seen = (color: string) => (color.match(/(rgba?|color)\([^)]*\)/g) ?? []).some((c) => { const n = c.match(/[\d.]+/g)!; return n.length < 4 || Number(n[3]) > 0.5; });
        const at = document.elementFromPoint(Math.min(Math.max(r.left + r.width / 2, 0), innerWidth - 1), Math.min(Math.max(r.top + r.height / 2, 0), innerHeight - 1));
        const over = at?.closest(".mobileTop, .mobileTabs");
        return { id: `${e.tagName} «${(e.getAttribute("aria-label") ?? e.textContent ?? "").trim().slice(0, 40)}»`, own: !!e.closest(".conceptSwitch, nextjs-portal"), again,
          ring: (now.outline !== was.outline && s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2 && seen(s.outlineColor)) || (now.shadow !== was.shadow && seen(now.shadow)),
          hidden: !!over && !over.contains(e) };
      });
      if (!f) { done = true; break; }
      if (f.again) { problems.push(`${width}: фокус вернулся на ${f.id} после ${last}`); break; }
      last = f.id;
      if (f.own) continue;
      count++;
      if (!f.ring) problems.push(`${width}: нет рамки ${f.id}`);
      if (f.hidden) problems.push(`${width}: закрыт меню ${f.id}`);
    }
    if (!done) problems.push(`${width}: обход не дошёл до конца, последний ${last}`);
    if (count < 3) problems.push(`${width}: с клавиатуры доступно только ${count}`);
    await context.close();
  }
  expect([...new Set(problems)]).toEqual([]);
});

// Купленное оформление: яркий цвет, «Монохром», тёмные и светлые обои, разные стили имени. Контраст самих цветов считает lib/look.test.ts
const LOOKS: Record<string, TapeLook> = {
  lime: { accent: "accent.lime", page_wallpaper: "wall.neon", wallpaper: "wall.neon", frame: "frame.glow", name_style: "name.gradient" },
  mono: { accent: "accent.mono", page_wallpaper: "wall.fog", wallpaper: "wall.cosmos", frame: "frame.holo", name_style: "name.chrome" },
  red: { accent: "accent.red", page_wallpaper: "wall.cosmos", wallpaper: "wall.dawn", frame: "frame.gold", name_style: "name.rainbow" },
};
for (const [id, look] of Object.entries(LOOKS)) for (const theme of THEMES) test(`look-${id}-${theme}`, async ({ browser }) => {
  test.skip(RECORD || !CONCEPT, "только для концепций");
  test.setTimeout(180_000);
  const problems: string[] = [];
  for (const name of ["home", "me", "practice", "result", "lesson-done", "part2-20", "part2-23"]) for (const width of [375, 1440]) {
    const { context, page } = await openConcept(browser, ACCESS_SCREENS.find((s) => s.name === name)!, theme, width, look);
    // цвет ученика сильнее цветов дизайна, подложка обоев подобрана
    const token = (name: string) => page.evaluate((n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim(), name);
    expect(await token("--signal")).toBe(flowTokens(look.accent, theme)["--signal"].join(" "));
    expect(Number(await token("--wall-scrim"))).toBeLessThan(1);
    await expect(page.locator(".appBackdropImage")).toHaveCSS("background-image", /^url/);
    problems.push(...(await runAxe(page)).bad.map((x) => `${name} ${width}: ${x}`));
    await page.screenshot({ path: `test-results/concepts/${CONCEPT}/look-${id}-${name}-${theme}-${width}.png`, style: readFileSync(join(__dirname, "hide.css"), "utf8") });
    await context.close();
  }
  expect(problems).toEqual([]);
});

// Линия до галочки: впервые освоенная тема, пройденный урок и балл. После повторения её нет, при отключённых анимациях рисунок сразу готов
test("flow-finish-line", async ({ browser }) => {
  test.skip(RECORD || CONCEPT !== "flow", "только для Flow");
  test.setTimeout(60_000);
  const line = async (screen: AccessScreen, selector: string, pseudo: string, reducedMotion: "reduce" | "no-preference") => {
    const { context, page } = await openContext(browser, screen, "light", 375);
    await page.emulateMedia({ reducedMotion });
    await page.addInitScript((c) => sessionStorage.setItem("axiom-concept", c), CONCEPT!);
    await replay(page, screen.tape);
    await screen.open(page);
    await page.waitForLoadState("networkidle"); // стили концепции грузятся отдельным файлом
    await expect(page.locator("html")).toHaveAttribute("data-concept", CONCEPT!);
    const s = await page.locator(selector).evaluate((e, p) => { const x = getComputedStyle(e, p); return { drawn: x.content !== "none", animation: x.animationName }; }, pseudo);
    await context.close();
    return s;
  };
  const result = { ...SCREENS.find((s) => s.name === "result")!, tape: "result" };
  for (const [screen, selector, pseudo] of [[lessonDone, ".lessonComplete", "::before"], [topicDone, ".topicMove", "::before"], [result, ".examScore", "::after"]] as const) {
    expect(await line(screen, selector, pseudo, "no-preference"), selector).toEqual({ drawn: true, animation: "flow-draw" });
    expect(await line(screen, selector, pseudo, "reduce"), selector).toEqual({ drawn: true, animation: "none" });
  }
  expect(await line(topicScreen("review_due"), ".topicMove", "::before", "no-preference")).toEqual({ drawn: false, animation: "none" });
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
  await expect(html).toHaveAttribute("data-theme", "dark"); // тему выбирает ученик, а не концепция
  await page.reload();
  await expect(button("Flow")).toHaveAttribute("aria-pressed", "true");
  await page.evaluate(() => localStorage.setItem("axiom-theme", "light")); // светлую тему включили в другой вкладке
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
