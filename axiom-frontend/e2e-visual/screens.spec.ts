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

/** Свой ответ сервера вместо записанного. */
const answerWith = (page: Page, url: string, body: () => unknown) => page.route(url, async (route) => {
  if (route.request().method() === "OPTIONS") return route.fallback();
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
