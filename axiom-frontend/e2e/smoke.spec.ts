import { mkdirSync } from "node:fs";
import { dirname } from "node:path";

import { expect, test as base, type Page } from "@playwright/test";

/**
 * Ключевой путь ученика в настоящем браузере против настоящего backend:
 * регистрация → цель → путь → вход/выход → занятие → ошибка → журнал ошибок → свободная практика,
 * плюс свойства сессии в httpOnly-cookie (docs/security/session-cookies.md).
 *
 * Один ученик на весь файл (регистрация ограничена лимитом по IP). Вход на один адрес ограничен 5 попытками
 * за 15 минут, поэтому в интерфейсе вход выполняется только там, где проверяется сам вход, а остальные тесты стартуют
 * с сохранённой сессией (storageState после регистрации). Префикс e2e_ в адресе отличает тестовых учеников от настоящих
 * (чистка — docs/qa/e2e.md); зона .test не годится: backend отклоняет служебные домены.
 */
const stamp = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
const EMAIL = `e2e_smoke_${stamp}@example.com`;
const PASSWORD = "e2e-password-123";
const STATE_FILE = "test-results/e2e-session.json"; // каталог игнорируется git и очищается Playwright перед прогоном

type Fixtures = { session: Page };

/** `session` — страница в новом контексте браузера, уже вошедшая как ученик из теста регистрации. */
const test = base.extend<Fixtures>({
  session: async ({ browser }, run) => {
    // параметр назван run, а не use: правила React-хуков в линтере принимают `use` за хук
    const context = await browser.newContext({ storageState: STATE_FILE });
    await run(await context.newPage());
    await context.close();
  },
});

test.describe.configure({ mode: "serial" });

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page).toHaveURL(/\/path$/);
}

// Проверка части 2 настоящей моделью (единый стенд) идёт 5–15 с и дольше; в CI (демо-режим) — мгновенно.
const AI_GRADE_TIMEOUT = 60_000;

test("без входа защищённая страница ведёт на /login", async ({ page }) => {
  await page.goto("/path");
  await expect(page).toHaveURL(/\/login$/);
});

test("главная читается без JavaScript, вошедшему вместо неё «Загрузка…»", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Знай, где ты стоишь");
  for (const name of ["Знакомо?", "Как это работает", "Кто проверяет ответы", "Родителям и учителям", "Команда AXIOM"]) {
    await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  }
  await expect(page.getByRole("status")).toHaveCount(0);
  await page.goto("/?deleted=1");
  await expect(page.getByRole("status")).toContainText("Аккаунт и все данные удалены");

  await context.addCookies([{ name: "axiom_session", value: "1", url: baseURL! }]);
  await page.goto("/");
  await expect(page.getByText("Загрузка…")).toBeVisible();
  await expect(page.getByRole("heading")).toHaveCount(0);
  await context.close();
});

test("посещение главной считается один раз, просроченный вход её не прячет", async ({ page, baseURL }) => {
  let views = 0;
  page.on("request", (r) => { if (r.method() === "POST" && r.postData()?.includes('"landing_viewed"')) views += 1; });
  await page.context().addCookies([{ name: "axiom_session", value: "1", url: baseURL! }]);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(views).toBe(1);
});

test("метки utm из адреса главной уходят в её просмотр и запоминаются", async ({ page }) => {
  const viewed = page.waitForRequest((r) => r.method() === "POST" && !!r.postData()?.includes('"landing_viewed"'));
  await page.goto("/?utm_source=tg&utm_medium=post&utm_campaign=oge");
  const utm = { utm_source: "tg", utm_medium: "post", utm_campaign: "oge" };
  expect((await viewed).postDataJSON().properties).toMatchObject(utm);
  // отсюда их возьмёт событие регистрации
  expect(JSON.parse((await page.evaluate(() => localStorage.getItem("axiom_utm")))!)).toEqual(utm);
});

test("в поиск просятся только главная, прогноз и помощь", async ({ request }) => {
  const sitemap = await (await request.get("/sitemap.xml")).text();
  const urls = [...sitemap.matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => new URL(m[1]).pathname);
  expect(urls).toEqual(["/", "/quiz", "/help"]);
  expect(await (await request.get("/robots.txt")).text()).toMatch(/Disallow: \/api\/\s+Sitemap: http\S+\/sitemap\.xml/);

  const titles = new Set<string>();
  for (const url of urls) {
    const html = await (await request.get(url)).text();
    expect(html, url).not.toMatch(/<meta name="robots"/);
    const canonical = html.match(/<link rel="canonical" href="([^"]+)"/)?.[1];
    expect(new URL(canonical!).pathname).toBe(url);
    titles.add(html.match(/<title>(.*?)<\/title>/)![1]);
  }
  expect(titles.size).toBe(urls.length);
  for (const url of ["/path", "/account", "/admin", "/login", "/register", "/privacy", "/s/n/20"]) {
    expect(await (await request.get(url)).text(), url).toMatch(/<meta name="robots" content="noindex/);
  }
});

/** Диагностика с подставными ответами сервера: одно задание, дальше – по сценарию. */
async function placement(page: Page, replies: { start: unknown[]; answer?: string; finish: number[]; result?: unknown }) {
  await page.route("**/api/v1/placement**", async (route) => {
    const request = route.request();
    const headers = { "access-control-allow-origin": (await request.headerValue("origin")) ?? "*", "access-control-allow-credentials": "true",
      "access-control-allow-headers": (await request.headerValue("access-control-request-headers")) ?? "*" };
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    const url = request.url();
    if (url.endsWith("/answer")) {
      return replies.answer ? route.fulfill({ status: 409, headers, json: { detail: replies.answer } })
        : route.fulfill({ headers, json: PLACEMENT_DONE });
    }
    if (url.endsWith("/finish")) {
      const status = replies.finish.shift()!;
      return route.fulfill({ status, headers, json: status === 200 ? replies.result ?? PLACEMENT_RESULT : { detail: status === 409 ? PLACEMENT_CLOSED : "нет связи" } });
    }
    return route.fulfill({ headers, json: replies.start.shift() });
  });
  await page.goto("/placement");
  await page.getByRole("button", { name: "Поехали" }).click();
}
const PLACEMENT_STEP = { id: "p", task: { id: "t", topic: "Уравнения", question: "Реши x + 1 = 3", options: null }, question: null,
  answered: 27, total: 28, remaining_minutes: 1, comment: null, done: false };
const PLACEMENT_DONE = { ...PLACEMENT_STEP, task: null, answered: 28, remaining_minutes: 0, done: true };
const PLACEMENT_RESULT = { id: "p", scores: {}, strong: ["Уравнения"], growth: [], comment: "Готово", xp_awarded: 0, oge: null };
const PLACEMENT_TITLE = "Вот что мы узнали";

// основной режим – по номерам ОГЭ: вопрос приходит в question, итог – в oge
const PLACEMENT_CLOSED = "Эта проверка закрыта без итога. Начни её заново";
const OGE_STEP = { ...PLACEMENT_STEP, task: null, question: { id: "oge:a", kind: "probe", number: 9, number_title: "Уравнения",
  reason: "Более простое задание.", oge: null, number_index: 4, numbers_total: 14,
  card: { id: "a", statement: "Реши уравнение x + 1 = 3", difficulty: 1, answer_type: "number", options: [], unit_help: "" } } };
const OGE_NUMBER = { number: 9, title: "Уравнения", status: "gap", status_title: "Пробел", note: "Нужно повторить", topic: "Уравнения", practice: true };
const OGE_RESULT = { ...PLACEMENT_RESULT, oge: { level: "Базовый", expected_points: 6, max_points: 14, checked_numbers: 14,
  geometry_risk: false, summary: "Скорее всего, ты решишь около 6 из 14.", route: [OGE_NUMBER], numbers: [OGE_NUMBER] } };
const OGE_TITLE = "Твой стартовый уровень";
const OGE_STRONG = { ...OGE_NUMBER, status: "strong", status_title: "Уверенно" };
const OGE_GEOMETRY = { number: 15, title: "Треугольники", status: "not_checked", status_title: "Не проверено", note: "Диагностика завершена до этого номера.",
  topic: null, practice: true };
const ogeResult = (numbers: unknown[]) => ({ ...OGE_RESULT, oge: { ...OGE_RESULT.oge, route: [], numbers } });

async function answerPlacement(page: Page) {
  await page.getByLabel("Ответ", { exact: true }).fill("2");
  await page.getByRole("button", { name: "Ответить" }).click();
}

test("неверный пароль: ошибка на форме, ученик остаётся на /login", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`e2e_nobody_${stamp}@example.com`);
  await page.getByLabel("Пароль").fill("wrong-password-1");
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page.locator("p.text-brick")).toBeVisible();
  await expect(page.locator("p.text-brick")).toHaveAttribute("role", "alert"); // ошибку произносит экранный диктор
  await expect(page).toHaveURL(/\/login$/);
});

test("страницы входа: заголовок и основная область", async ({ page }) => {
  for (const [url, title] of [["/login", "Вход"], ["/register", "Регистрация ученика"],
    ["/forgot-password", "Восстановление пароля"], ["/reset-password?token=e2e", "Новый пароль"]]) {
    await page.goto(url);
    await expect(page.getByRole("main").getByRole("heading", { level: 1, name: title })).toBeVisible();
  }
});

test("пароль можно показать и скрыть, на отправку формы это не влияет", async ({ page }) => {
  await page.goto("/login");
  const field = page.getByLabel("Пароль");
  await field.fill("wrong-password-1");
  await expect(field).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Показать" }).click();
  await expect(field).toHaveAttribute("type", "text");
  await expect(field).toHaveValue("wrong-password-1");
  await expect(page.locator("p.text-brick")).toHaveCount(0); // форма не отправилась
  await page.getByRole("button", { name: "Скрыть" }).click();
  await expect(field).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Показать" }).click();
  await page.getByRole("button", { name: "Войти", exact: true }).click(); // почта пуста: на сервер запрос не уходит
  await expect(page.locator("p.text-brick")).toHaveText("Заполните email и пароль");
  await expect(field).toHaveAttribute("type", "password"); // после отправки пароль снова скрыт
});

test("восстановление пароля: сбой связи – ошибка, а не «ссылка отправлена»", async ({ page }) => {
  let online = false; // сервер не трогаем: у него лимит 5 запросов в час с одного адреса
  await page.route("**/auth/password-reset/request", async (route) => {
    if (!online) return route.abort();
    const headers = {
      "access-control-allow-origin": (await route.request().headerValue("origin")) ?? "*",
      "access-control-allow-credentials": "true",
      "access-control-allow-headers": "content-type,x-requested-with,idempotency-key",
    };
    return route.fulfill({ status: 202, headers, json: { detail: "ok" } });
  });
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(`e2e_nobody_${stamp}@example.com`);
  await page.getByRole("button", { name: "Отправить ссылку" }).click();
  await expect(page.locator("p.text-brick")).toHaveText(/Не удалось отправить/);
  await expect(page.locator("p.text-brick")).toHaveAttribute("role", "alert");
  online = true;
  await page.getByRole("button", { name: "Отправить ссылку" }).click();
  await expect(page.getByRole("status")).toContainText("отправлена ссылка");
});

// Страница приходит готовой, и на медленной сети ученик начинает писать раньше, чем загрузятся скрипты.
for (const { path, button, api, fill, sent } of [
  { path: "/login", button: "Войти", api: "login", sent: { email: "early@example.com", password: PASSWORD },
    fill: async (page: Page) => page.getByLabel("Пароль").fill(PASSWORD) },
  { path: "/register", button: "Создать аккаунт", api: "register", sent: { email: "early@example.com", password: PASSWORD, grade: 8, parental_consent: true },
    fill: async (page: Page) => {
      await page.getByLabel("Пароль").fill(PASSWORD);
      await page.getByRole("combobox").selectOption("8");
      await page.getByRole("checkbox", { name: /согласие/i }).check();
    } },
  { path: "/forgot-password", button: "Отправить ссылку", api: "password-reset/request", sent: { email: "early@example.com" }, fill: async () => {} },
]) {
  test(`${path}: введённое до загрузки скриптов не теряется, раньше времени форма не отправляется`, async ({ page }) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route(/\/_next\/static\/.*\.js/, async (route) => { await held; await route.continue(); });
    await page.route(`**/api/v1/auth/${api}`, (route) => route.abort()); // настоящий запрос не нужен: лимиты по IP
    await page.goto(path, { waitUntil: "commit" });
    const submit = page.getByRole("button", { name: button, exact: true });
    await page.getByLabel("Email").fill("early@example.com");
    await fill(page);
    await expect(submit).toBeDisabled();
    await page.getByLabel("Email").press("Enter"); // раньше перезагружало страницу и стирало поля
    release();
    await expect(submit).toBeEnabled();
    const request = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith(`/auth/${api}`));
    await submit.click();
    expect((await request).postDataJSON()).toMatchObject(sent);
  });
}

test("регистрация: галочка «Я родитель», поставленная до загрузки скриптов, остаётся", async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route(/\/_next\/static\/.*\.js/, async (route) => { await held; await route.continue(); });
  await page.goto("/register", { waitUntil: "commit" });
  const parent = page.getByRole("checkbox", { name: "Я родитель, регистрирую ребёнка" });
  await parent.check();
  release();
  await expect(page.getByLabel("Почта ребёнка (логин)")).toBeVisible();
  await expect(parent).toBeChecked();
});

test("регистрация требует согласия родителя", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Email").fill(`e2e_nocheck_${stamp}@example.com`);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Создать аккаунт" }).click();
  await expect(page).toHaveURL(/\/register$/); // без галочки дальше не пускает
  await expect(page.locator("p.text-brick")).toBeVisible();
});

test("согласие и политика: ссылки из регистрации, открываются без входа", async ({ page }) => {
  await page.goto("/register");
  await expect(page.getByRole("link", { name: "согласие на обработку его персональных данных" }))
    .toHaveAttribute("href", "/consent");
  await expect(page.getByRole("link", { name: "политикой обработки персональных данных" }))
    .toHaveAttribute("href", "/privacy");
  await page.goto("/consent");
  await expect(page.getByRole("heading", { name: "Согласие на обработку персональных данных" })).toBeVisible();
  await expect(page.getByText("Срок и отзыв")).toBeVisible();
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "Политика обработки персональных данных" })).toBeVisible();
  await expect(page.getByText("GigaChat API", { exact: false }).first()).toBeVisible();   // получатели названы
});

test("прогноз ОГЭ без регистрации: с главной — 12 заданий и результат", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Узнать прогноз ОГЭ за 10 минут" }).click();
  await expect(page).toHaveURL(/\/quiz$/);
  await page.getByRole("button", { name: "Начать" }).click();
  await expect(page.getByText("Задание 1 из 12")).toBeVisible();
  for (let i = 0; i < 12; i++) {
    await page.getByRole("button", { name: "Не знаю, дальше →" }).click();
  }
  const result = page.getByRole("region", { name: "Результат" });
  await expect(result.getByText(/Часть 1: около/)).toBeVisible();
  await expect(result.getByRole("link", { name: "Сохранить результат и получить план" })).toBeVisible();
});

test("карточка «поделиться»: открыта без входа, картинка для ВКонтакте, приглашение ведёт в прогноз", async ({ page, request }) => {
  await page.goto("/s/n/15?r=ABCD2345");
  await expect(page.getByRole("heading", { name: "Задание №15 ОГЭ освоено" })).toBeVisible();
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", /\/s\/n\/15\/card\.png$/);
  const image = await request.get("/s/n/15/card.png");
  expect(image.status()).toBe(200);
  expect(image.headers()["content-type"]).toBe("image/png");
  expect((await request.get("/s/m/19-14/card.png")).status()).toBe(404);    // делимся только ростом
  await page.getByRole("link", { name: "Узнать свой прогноз ОГЭ за 10 минут" }).click();
  await expect(page).toHaveURL(/\/quiz$/);
  expect(await page.evaluate(() => localStorage.getItem("axiom_ref_code"))).toBe("ABCD2345");
});

test("значок сайта: вкладка, экран «Домой» и /favicon.ico отдают картинку", async ({ page, request }) => {
  await page.goto("/login");
  const hrefs = await page.locator('link[rel="icon"], link[rel="apple-touch-icon"]').evaluateAll((links) => links.map((l) => l.getAttribute("href")!));
  for (const name of ["/icon.svg", "/favicon.ico", "/apple-icon.png"]) {
    expect(hrefs.some((href) => href.startsWith(name)), `${name} подключён на странице`).toBe(true);
  }
  for (const href of [...hrefs, "/favicon.ico"]) {
    const response = await request.get(href);
    expect(response.status(), href).toBe(200);
    expect(response.headers()["content-type"], href).toMatch(/^image\//);
  }
});

test("я родитель: форма регистрации ребёнка с почтой для отчёта", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("checkbox", { name: "Я родитель, регистрирую ребёнка" }).check();
  await expect(page.getByLabel("Почта ребёнка (логин)")).toBeVisible();
  await expect(page.getByLabel("Пароль для ребёнка")).toBeVisible();
  await page.getByLabel("Почта ребёнка (логин)").fill(`e2e_kid_${stamp}@example.com`);
  await page.getByLabel("Пароль для ребёнка").fill(PASSWORD);
  await page.getByRole("checkbox", { name: /согласие на обработку/ }).check();
  await page.getByRole("button", { name: "Создать аккаунт" }).click();
  await expect(page.getByText("Укажите свою почту для еженедельного отчёта")).toBeVisible();   // без почты родителя — нет
});

test("регистрация → цель → путь математики", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("checkbox", { name: /согласие на обработку/ }).check();
  await page.getByRole("button", { name: "Создать аккаунт" }).click();

  await expect(page).toHaveURL(/\/goal$/);
  await page.getByRole("button", { name: "Пропустить" }).click();

  await expect(page).toHaveURL(/\/path$/);
  // новичок: одна кнопка «Узнать свой уровень», без плана, прогноза и карточек
  await expect(page.getByRole("heading", { name: "Давай знакомиться" })).toBeVisible();
  const first = page.getByRole("region", { name: "Первый шаг" });
  await expect(first.getByRole("link", { name: "Начать" })).toHaveAttribute("href", "/placement");
  await expect(page.getByRole("link", { name: "Пропустить проверку" })).toHaveAttribute("href", "/lessons");
  await expect(page.getByRole("region", { name: "Мой прогресс" })).toHaveCount(0);
  // меню из пяти разделов
  const nav = page.getByRole("navigation", { name: "Основная" });
  for (const item of ["Главная", "Уроки", "Практика", "AI-помощник", "Профиль"]) {
    await expect(nav.getByRole("link", { name: item })).toBeVisible();
  }

  mkdirSync(dirname(STATE_FILE), { recursive: true }); // в CI каталога ещё нет
  await page.context().storageState({ path: STATE_FILE }); // сессия для остальных тестов: повторный вход не нужен
});

test("выход и повторный вход возвращают на путь", async ({ page }) => {
  await signIn(page);
  await page.goto("/account");   // «Выйти» — в настройках профиля
  await page.getByRole("button", { name: "Выйти" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/path");
  await expect(page).toHaveURL(/\/login$/); // после выхода сессии нет
  await signIn(page);
  await expect(page.getByRole("heading", { name: /Давай знакомиться|С чего начнём|Сегодня ты уже в деле/ })).toBeVisible();
});

test("занятие: неверный ответ в тренировке попадает в журнал ошибок", async ({ session: page }) => {
  await page.goto("/path");
  // занятие по теме «Пути» открывается по ссылке (из «Журнала ошибок», писем и списка тем)
  const topic = await page.evaluate(async () => {
    const r = await fetch("http://localhost:8000/api/v1/path", { credentials: "include", headers: { "X-Requested-With": "axiom" } });
    return (await r.json()).steps[0].topic as string;
  });
  await page.goto(`/lesson?topic=${encodeURIComponent(topic)}`);
  await page.getByRole("button", { name: "Начать", exact: true }).click();

  // Чек — разведка (ответы там не засчитываются как ошибки): выбираем «тему совсем не знаю», чтобы дойти до тренировки.
  const skipCheck = page.getByRole("button", { name: "Я эту тему совсем не знаю" });
  await skipCheck.click();
  await expect(skipCheck).toBeHidden(); // дождаться, пока экран чека закроется: иначе поле его задания ещё видно

  // Ветка «с нуля»: разбор примера → «Понятно, дальше» → «Тренироваться». Кликаем вперёд, пока не появится поле ответа.
  const forward = page.getByRole("button", { name: /^(Понятно, дальше|Тренироваться)$/ });
  const answer = page.locator("#lesson-answer");
  await expect(async () => {
    if (await answer.isVisible()) return;
    await forward.first().click({ timeout: 2_000 });
    throw new Error("ещё не тренировка"); // заставляет toPass повторить проверку на следующем экране
  }).toPass({ timeout: 20_000 });
  await expect(answer).toBeVisible();

  await page.keyboard.press("/"); // горячая клавиша: фокус в поле ответа
  await expect(answer).toBeFocused();
  await answer.fill("-99999");
  await page.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByText(/Не сошлось/)).toBeVisible();
  // Панель «Что видит система»: тема, уровень из карты навыков и счёт этого занятия (чек в счёт не идёт).
  const panel = page.getByRole("complementary", { name: "Что видит система" });
  await expect(panel).toContainText(topic);
  await expect(panel).toContainText("Тренировка");
  await expect(panel.getByText("не сошлось", { exact: false })).toBeVisible();
  await expect(panel.getByRole("progressbar")).toBeVisible();
  await page.getByRole("button", { name: "Разобрать" }).click();
  await expect(page.getByText(/^Ответ:/).first()).toBeVisible();

  await page.getByRole("navigation", { name: "Основная" }).getByRole("link", { name: "Практика" }).click();
  await page.getByRole("link", { name: "Мои ошибки" }).click();
  await expect(page).toHaveURL(/\/mistakes$/);
  await expect(page.getByRole("heading", { name: "Журнал ошибок" })).toBeVisible();
  await expect(page.getByText(new RegExp(`Математика · ${topic}`)).first()).toBeVisible();
});

/** Подставить ответ сервера с заголовками CORS. */
async function reply(page: Page, url: string, method: string, status: number, json: () => unknown) {
  await page.route(url, async (route) => {
    const request = route.request();
    const headers = { "access-control-allow-origin": (await request.headerValue("origin")) ?? "*", "access-control-allow-credentials": "true",
      "access-control-allow-headers": (await request.headerValue("access-control-request-headers")) ?? "*" };
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    return request.method() === method ? route.fulfill({ status, headers, json: json() }) : route.fallback();
  });
}

test("занятие по карточкам: ошибка в журнале, там правило, пример и похожее задание", async ({ session: page }) => {
  await page.goto(`/lesson?topic=${encodeURIComponent("Уравнения")}`);
  await page.getByRole("button", { name: /^(Начать|Продолжить)$/ }).click();
  const skipCheck = page.getByRole("button", { name: "Я эту тему совсем не знаю" });
  await skipCheck.click();
  await expect(skipCheck).toBeHidden();
  const forward = page.getByRole("button", { name: /^(Понятно, дальше|Тренироваться)$/ });
  const answer = page.locator("#lesson-card-answer");
  await expect(async () => {
    if (await answer.isVisible()) return;
    await forward.first().click({ timeout: 2_000 });
    throw new Error("ещё не тренировка");
  }).toPass({ timeout: 30_000 });
  await answer.fill("-99999");
  await page.getByRole("button", { name: "Ответить" }).click();
  await page.getByRole("button", { name: "Разобрать" }).click();
  await expect(page.getByText("Ошибка в журнале. Завтра дадим похожее задание.")).toBeVisible();

  await page.goto("/mistakes");
  const item = page.getByRole("listitem").filter({ hasText: /Математика · №9 · / });
  await expect(item).toHaveCount(1);
  await expect(item.getByText("-99999")).toBeVisible();
  await item.getByRole("button", { name: "Разобрать" }).click();
  await expect(item.getByText("Пример", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(item.getByText("Похожее задание", { exact: true })).toBeVisible();
  await item.getByRole("textbox", { name: "Ответ" }).fill("-99999");
  await item.getByRole("button", { name: "Проверить" }).click();
  await expect(item.getByRole("status")).toContainText("неверно");
  await item.getByRole("button", { name: "Обновить журнал" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: /Математика · №9 · / })).toHaveCount(1);   // ошибка осталась
});

test("пятиминутка: похожая карточка закрывает ошибку, а сбой проверки не мешает решить остальное", async ({ session: page }) => {
  const card = { id: "kb:1", statement: "Какой рисунок показывает x > 2?", skill: "читать прямую", topic: "Неравенства", difficulty: 1, answer_type: "choice",
    workspace_type: "short", requires_solution: false, graph_spec: null, diagram: null, reason: "", options: [], unit_help: "",
    option_graphs: [1, 2].map((x) => ({ type: "number_line", x_range: [0, 4], ticks: [{ x, label: String(x) }], points: [{ x, filled: false }], shading: [] })) };
  const own = { id: "11111111-1111-4111-8111-111111111111", source: "bank", reason: "weak", topic: "Проценты", question: "Найди 10% от 50", options: null,
    oge_number: null, visual: null, answered: null as boolean | null };
  const similar = { ...own, id: card.id, source: "card", reason: "mistake", topic: "Неравенства", question: card.statement, oge_number: 13, card };
  let tasks = [similar, { ...similar, id: "kb:2", card: { ...card, id: "kb:2" } }, own];
  await reply(page, "**/api/v1/daily", "GET", 200, () => ({ date: "2026-12-31", tasks, done: tasks.filter((t) => t.answered !== null).length, completed: false, streak: 0 }));
  const done = { correct_answer: "", explanation: "", verdict: "Верно!", hint: "", lesson: null, xp_awarded: 35, mistakes_fixed: 1, done: 1, completed: false, streak: 0 };
  await reply(page, "**/api/v1/daily/answer", "POST", 200, () => ({ ...done, is_correct: true }));
  await page.goto("/daily");
  const first = page.getByRole("article", { name: "Задание 1 из 3" });
  await expect(first).toContainText("Похожее на ошибку");
  await expect(first.getByRole("list", { name: "Варианты" }).getByRole("img")).toHaveCount(2);      // варианты-рисунки видны
  await first.getByRole("button", { name: /^2/ }).click();
  await expect(first.getByRole("textbox", { name: "Ответ" })).toHaveValue("2");
  await first.getByRole("button", { name: "Ответить" }).click();
  await expect(first.getByText("Ошибка из журнала закрыта!")).toBeVisible();
  await first.getByRole("button", { name: "Дальше →" }).click();

  // вторую карточку проверить нельзя: сервер убрал её из набора, страница перечитывает набор и говорит почему
  await page.unroute("**/api/v1/daily/answer");
  await reply(page, "**/api/v1/daily/answer", "POST", 409, () => ({ detail: "Это задание сейчас не проверить. Реши остальные." }));
  tasks = [{ ...similar, answered: true }, own];
  const second = page.getByRole("article", { name: "Задание 2 из 3" });
  await second.getByRole("textbox", { name: "Ответ" }).fill("1");
  await second.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByRole("status").filter({ hasText: "сейчас не проверить" })).toBeVisible();
  const last = page.getByRole("article", { name: "Задание 2 из 2" });
  await expect(last).toContainText("Найди 10% от 50");
  await page.unroute("**/api/v1/daily/answer");
  await reply(page, "**/api/v1/daily/answer", "POST", 200, () => ({ ...done, is_correct: true, mistakes_fixed: 0, done: 2, completed: true, streak: 1 }));
  await last.getByRole("textbox", { name: "Ответ" }).fill("5");
  await last.getByRole("button", { name: "Ответить" }).click();
  await last.getByRole("button", { name: "Готово" }).click();
  await expect(page.getByRole("region", { name: "Итог пятиминутки" })).toContainText("2 / 2");
});

test("навыки: номер → тема → подтема, ответ проверяется, старая «Практика» ведёт сюда", async ({ session: page }) => {
  await page.goto("/trainer");
  await expect(page).toHaveURL(/\/skills$/);
  await page.goto("/path");
  await page.getByRole("navigation", { name: "Основная" }).getByRole("link", { name: "Практика" }).click();
  await expect(page).toHaveURL(/\/practice$/);
  await page.getByRole("link", { name: "Темы и теория" }).click();
  await expect(page.getByRole("heading", { name: "Навыки" })).toBeVisible();
  await page.getByRole("button", { name: "Задание 9", exact: true }).click();
  await page.getByRole("region", { name: "Темы" }).getByRole("button").first().click();
  await page.getByRole("region", { name: "Объём тренировки" }).getByRole("button", { name: /Вся тема/ }).click();
  const card = page.getByRole("article", { name: "Задание навыка" });
  await expect(card).toBeVisible();
  // в теме бывают задания с проверкой моделью — листаем до задания, которое проверяется без неё (бесплатно и детерминированно)
  for (let i = 0; i < 12 && (await card.getAttribute("data-checked-by")) !== "auto"; i++) {
    await card.getByRole("button", { name: "Другое задание" }).click();
  }
  await card.getByRole("textbox", { name: "Ответ" }).fill("-99999");
  await card.getByRole("button", { name: "Проверить" }).click();
  const result = card.getByRole("region", { name: "Результат проверки" });
  await expect(result.getByText(/Пока неверно|Самопроверка/)).toBeVisible();
  await expect(result.getByText("Ответ и решение")).toBeVisible();
  await expect(card.getByRole("button", { name: "Следующее задание →" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Теория:/ })).toBeVisible();   // теория — рядом с заданием (справа или под ним)
});

test("на телефоне (375 px) страницы не уезжают вбок", async ({ browser }) => {
  const context = await browser.newContext({ storageState: STATE_FILE, viewport: { width: 375, height: 800 } });
  const page = await context.newPage();
  for (const path of ["/path", "/lessons", "/practice", "/practice?number=13", "/practice?number=22", "/oge", "/oge?number=1", "/skills", "/mistakes", "/assistant", "/me", "/me?tab=look", "/me?tab=gifts", "/account"]) {
    await page.goto(path);
    await expect(page.getByRole("navigation").first()).toBeVisible();
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width, `${path}: ширина страницы ${width}px`).toBeLessThanOrEqual(375);
  }
  await context.close();
});

// --- Защитные заголовки и CSP (docs/security/csp.md) ----------------------------------------------------------------

/** Собирает нарушения CSP из консоли страницы: браузер пишет их как ошибки «Content Security Policy». */
function trackCspViolations(page: Page): string[] {
  const violations: string[] = [];
  page.on("console", (m) => {
    if (/content security policy/i.test(m.text())) violations.push(m.text().slice(0, 200));
  });
  return violations;
}

test("CSP и защитные заголовки: есть на ответе, публичные страницы работают без нарушений", async ({ page }) => {
  const violations = trackCspViolations(page);
  const response = await page.goto("/login");
  const headers = response!.headers();
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["content-security-policy"]).toContain("object-src 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");

  for (const path of ["/", "/login", "/register", "/forgot-password"]) {
    await page.goto(path);
    await expect(page.locator("body")).toBeVisible();
  }
  expect(violations, "собственные страницы не должны нарушать политику").toEqual([]);
});

test("CSP режет внешний скрипт, подсунутый в страницу", async ({ page }) => {
  const violations = trackCspViolations(page);
  await page.goto("/login");
  await page.evaluate(() => {
    const s = document.createElement("script");
    s.src = "https://evil.example/steal.js"; // как если бы XSS вставил внешний скрипт
    document.head.appendChild(s);
  });
  await expect.poll(() => violations.length).toBeGreaterThan(0);
});

test("CSP: экраны ученика (путь, практика, ошибки, занятие) работают без нарушений", async ({ session: page }) => {
  const violations = trackCspViolations(page);
  for (const path of ["/path", "/lessons", "/practice", "/practice?number=1", "/oge", "/skills", "/mistakes", "/assistant", "/me", "/me?tab=look", "/me?tab=gifts", "/account"]) {
    await page.goto(path);
    await expect(page.getByRole("navigation").first()).toBeVisible();
  }
  await page.goto("/path");
  const lesson = await page.locator('a[href^="/lesson?"]').first().getAttribute("href");   // темы — в свёрнутой строке
  await page.goto(lesson!);
  await expect(page).toHaveURL(/\/lesson\?/);
  await expect(page.getByRole("button", { name: /^(Начать|Продолжить)$/ })).toBeVisible();
  expect(violations, "формулы (KaTeX), шрифты и запросы к API не должны нарушать политику").toEqual([]);
});

// --- Сессия в httpOnly-cookie (docs/security/session-cookies.md) ---------------------------------------------------

const SESSION_COOKIES = ["axiom_access", "axiom_refresh", "axiom_session"];

test("токены недоступны скрипту: ни в localStorage, ни в document.cookie, а в cookie стоят защитные флаги", async ({ session: page }) => {
  await page.goto("/path");
  const visible = await page.evaluate(() => ({
    storage: Object.entries(localStorage).map(([k, v]) => `${k}=${v}`).join("\n"),
    cookie: document.cookie,
  }));
  expect(visible.storage.toLowerCase()).not.toContain("token");
  expect(visible.storage).not.toMatch(/eyJ[\w-]+\./); // JWT
  expect(visible.cookie).toContain("axiom_session=1"); // читаемый маркер: не секрет
  expect(visible.cookie).not.toContain("axiom_access");
  expect(visible.cookie).not.toContain("axiom_refresh");

  const jar = Object.fromEntries((await page.context().cookies()).map((c) => [c.name, c]));
  expect(jar.axiom_access).toMatchObject({ httpOnly: true, sameSite: "Lax", path: "/" });
  expect(jar.axiom_refresh).toMatchObject({ httpOnly: true, sameSite: "Lax", path: "/api/v1/auth" });
  expect(jar.axiom_session).toMatchObject({ httpOnly: false });
});

test("сессия переживает перезагрузку страницы", async ({ session: page }) => {
  await page.goto("/path");
  await page.reload();
  await expect(page).toHaveURL(/\/path$/);
  await expect(page.getByRole("heading", { name: /Давай знакомиться|С чего начнём|Сегодня ты уже в деле/ })).toBeVisible();
});

test("ссылка из письма без входа: после входа — на ту же страницу", async ({ session: page, browser }) => {
  await page.goto("/path");                                    // общий ученик уже зарегистрирован фикстурой
  const ctx = await browser.newContext();
  const guest = await ctx.newPage();
  await guest.goto("/mistakes");
  await expect(guest).toHaveURL(/\/login\?next=%2Fmistakes$/);
  await guest.getByLabel(/email|почта/i).first().fill(EMAIL);
  await guest.getByLabel(/пароль/i).first().fill(PASSWORD);
  await guest.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(guest).toHaveURL(/\/mistakes$/);
  await ctx.close();
});

test("истёкший access-токен тихо восстанавливается через refresh", async ({ session: page }) => {
  const context = page.context();
  await page.goto("/path");
  await context.clearCookies({ name: "axiom_access" }); // как будто прошёл час
  expect((await context.cookies()).some((c) => c.name === "axiom_access")).toBe(false);

  await page.reload(); // /auth/me → 401 → маркер сессии есть → /auth/refresh по refresh-cookie → повтор
  await expect(page).toHaveURL(/\/path$/);
  await expect(page.getByRole("heading", { name: /Давай знакомиться|С чего начнём|Сегодня ты уже в деле/ })).toBeVisible();
  expect((await context.cookies()).some((c) => c.name === "axiom_access")).toBe(true);
});

test("без refresh-cookie истёкшая сессия ведёт на вход, а лишних попыток обновления нет", async ({ session: page }) => {
  const context = page.context();
  await context.clearCookies({ name: "axiom_access" });
  await context.clearCookies({ name: "axiom_refresh" });

  const refreshCalls: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/auth/refresh")) refreshCalls.push(r.url());
  });
  await page.goto("/path"); // маркер ещё есть, refresh-cookie уже нет: одна попытка, она отвечает 401 и стирает маркер
  await expect(page).toHaveURL(/\/login$/);
  expect(refreshCalls.length).toBeLessThanOrEqual(1);
  expect((await context.cookies()).some((c) => c.name === "axiom_session")).toBe(false);

  refreshCalls.length = 0;
  await page.goto("/path"); // маркера нет: обновление больше не пробуется
  await expect(page).toHaveURL(/\/login$/);
  expect(refreshCalls).toHaveLength(0);
});

test("выход стирает cookie сессии", async ({ session: page }) => {
  await page.goto("/account");
  await page.getByRole("button", { name: "Выйти" }).click();
  await expect(page).toHaveURL(/\/login$/);
  const left = (await page.context().cookies()).filter((c) => SESSION_COOKIES.includes(c.name));
  expect(left).toEqual([]);
  await page.goto("/path");
  await expect(page).toHaveURL(/\/login$/);
});

test("защита от CSRF: запрос с cookie, но без защитного заголовка, отклоняется", async ({ session: page }) => {
  await page.goto("/path");
  const status = await page.evaluate(async () => {
    const res = await fetch("http://localhost:8000/api/v1/feedback", {
      method: "POST",
      credentials: "include", // cookie уйдёт сама, как ушла бы с чужого сайта
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: "csrf-проверка" }),
    });
    return res.status;
  });
  expect(status).toBe(403);
});

// --- Варианты ОГЭ (docs/architecture/valentina-ui-migration.md) ---------------------------------------------------------

test("варианты ОГЭ: вариант с общим условием 1–5, ответ проверяется и сохраняется на сервере", async ({ session: page }) => {
  await page.goto("/oge");
  await page.getByRole("button", { name: /^(Начать вариант|Новый вариант)$/ }).first().click();
  await expect(page.getByRole("region", { name: "Общее условие заданий 1–5" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Задание 1" })).toBeVisible();

  await page.getByRole("button", { name: "Задание 9", exact: true }).click();
  const task9 = page.getByRole("article", { name: "Задание 9" });
  await task9.getByLabel("Ответ на задание 9").fill("-99999");
  await task9.getByRole("button", { name: "Проверить" }).click();
  await expect(task9.getByText(/Не сошлось/)).toBeVisible();
  const solution = page.waitForResponse((r) => /\/oge\/variants\/[^/]+\/solution$/.test(r.url()) && r.request().method() === "POST");
  await task9.getByRole("button", { name: "Показать решение" }).click();
  const right = (await (await solution).json()).correct_answer as string;
  await expect(task9.getByText(/^Ответ:/)).toBeVisible();

  // верный ответ после просмотра решения балла не даёт — и после перезагрузки тоже (проверка счёта ниже)
  await task9.getByRole("button", { name: "Ещё раз" }).click();
  await task9.getByLabel("Ответ на задание 9").fill(right);
  await task9.getByRole("button", { name: "Проверить" }).click();
  await expect(task9.getByText(/без балла: решение уже открыто/i)).toBeVisible();

  // «Сообщить об ошибке»: достаточно выбрать категорию, сообщение уходит с заданием и ответом ученика
  await task9.getByRole("button", { name: "Сообщить об ошибке в задании" }).click();
  const send = task9.getByRole("button", { name: "Отправить" });
  await expect(send).toBeDisabled();
  await task9.getByLabel("Непонятное или ошибочное условие").check();
  await send.click();
  await expect(task9.getByText("Спасибо! Сообщение получено.")).toBeVisible();

  await page.reload(); // вариант продолжается с того же места: он хранится на сервере
  await expect(page.getByRole("button", { name: "Завершить" })).toBeVisible();
  await expect(page.getByText(/0 из 31/)).toBeVisible(); // 19 заданий части 1 по баллу + 6 × 2 за часть 2
  await page.getByRole("button", { name: "Задание 9", exact: true }).click();
  await expect(task9.getByText("Без балла: решение уже открыто.")).toBeVisible();
});

test("варианты ОГЭ: разбор после завершения, перерешивание без ответа, разбор открывается после перезагрузки", async ({ session: page }) => {
  await page.goto("/oge");
  // от прошлых тестов может остаться незаконченный вариант: завершаем, иначе ответ успеет уйти в старый, пока грузится новый
  const start = page.getByRole("button", { name: /^(Начать вариант|Новый вариант)$/ }).first();
  await expect(start).toBeVisible();
  const finish = page.getByRole("button", { name: "Завершить" });
  if (await finish.isVisible()) {
    await finish.click();
    await expect(page.getByText("Вариант завершён")).toBeVisible();
  }
  await start.click();
  await page.getByRole("button", { name: "Задание 9", exact: true }).click();
  const task9 = page.getByRole("article", { name: "Задание 9" });
  await task9.getByLabel("Ответ на задание 9").fill("-99999");
  await task9.getByRole("button", { name: "Проверить" }).click();
  await expect(task9.getByText(/Не сошлось/)).toBeVisible();
  await page.getByRole("button", { name: "Завершить" }).click();

  const review = page.getByRole("region", { name: "Разбор варианта" });
  await expect(review.getByText("Твой ответ:")).toBeVisible();
  await expect(review.getByText("-99999")).toBeVisible();
  await page.setViewportSize({ width: 375, height: 800 });   // длинные формулы в разборе не растягивают страницу
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await page.setViewportSize({ width: 1280, height: 720 });
  await review.getByRole("button", { name: /^Перерешать ошибки \(19\)$/ }).click();   // вся часть 1 не сдана
  const retry = page.getByRole("region", { name: "Перерешивание ошибок" });
  await expect(retry.getByRole("article", { name: "Задание 1" })).toBeVisible();
  await expect(retry.getByText(/Правильный ответ/)).toHaveCount(0);
  await expect(retry.getByText(/^Похожее на/)).toHaveCount(0);   // у 1–5 общее условие, похожих нет
  const next = retry.getByRole("button", { name: "Следующее задание →" });
  for (let n = 2; n <= 6; n++) await next.click();
  await expect(retry.getByText("Похожее на пропущенное задание №6")).toBeVisible();
  await expect(retry.getByRole("article", { name: "Задание 6" })).toBeVisible();
  for (let n = 7; n <= 9; n++) await next.click();
  await expect(retry.getByText("Похожее на твою ошибку в №9")).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: "Разбор последнего варианта" }).click();
  await expect(page.getByRole("region", { name: "Разбор варианта" })).toBeVisible();
});

test("варианты ОГЭ: после ошибки в тренировке — похожее задание, после решения то же не предлагается", async ({ session: page }) => {
  await page.goto("/oge?number=9");
  const card = page.getByRole("article", { name: "Задание 9" });
  const answer = card.getByLabel("Ответ на задание 9");
  await answer.fill("-99999");
  const original = await card.locator("p").first().textContent();
  await card.getByRole("button", { name: "Проверить" }).click();
  await card.getByRole("button", { name: "Исправить ответ" }).click();
  await expect(answer).toHaveValue("-99999");   // правим описку, а не вводим заново
  await answer.fill("-99998");
  await card.getByRole("button", { name: "Проверить" }).click();
  await card.getByRole("button", { name: "Показать решение" }).click();
  await expect(card.getByRole("button", { name: "Исправить ответ" })).toHaveCount(0);
  await card.getByRole("button", { name: "Решить похожее" }).click();

  await expect(page.getByText("Похожее задание", { exact: true })).toBeVisible();
  await expect(answer).toHaveValue("");
  expect(await card.locator("p").first().textContent()).not.toBe(original);
  await page.setViewportSize({ width: 375, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await page.getByRole("button", { name: "← К исходному" }).click();
  await expect(page.getByText("Похожее задание", { exact: true })).toHaveCount(0);
  expect(await card.locator("p").first().textContent()).toBe(original);
  await expect(card.getByText(/^Ответ:/)).toBeVisible();   // решение уже открыто: решить исходное по памяти нельзя
  await expect(answer).toHaveCount(0);
});

test("варианты ОГЭ: тренировка по номерам рисует рисунок №13", async ({ session: page }) => {
  await page.goto("/oge");
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 13", exact: true }).click();
  const task = page.getByRole("article", { name: "Задание 13" });
  await expect(task).toBeVisible();
  // листаем до варианта с координатной прямой в условии («На рисунке изображено множество решений…»).
  // Варианты с выбором из четырёх рисунков сейчас сняты с выдачи: в банке у них нет самого неравенства.
  const figure = task.getByRole("img", { name: "Рисунок к заданию" }).first();
  for (let i = 0; i < 30 && !(await figure.isVisible()); i++) {
    await page.getByRole("button", { name: "Следующий →" }).click();
    await expect(page.getByText(new RegExp(`вариант\\s*${i + 2}\\s*из`))).toBeVisible();
  }
  await expect(figure).toBeVisible();
});

test("варианты ОГЭ, часть 2: решение №20 в редакторе формул проверяется, сохраняется на сервере, CSP не нарушен", async ({ session: page }) => {
  test.slow(); // проверка решения настоящей моделью — до AI_GRADE_TIMEOUT
  const violations = trackCspViolations(page);
  await page.goto("/oge");
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 20", exact: true }).click();
  const task = page.getByRole("article", { name: "Задание 20" });
  await expect(task.getByText("Критерии оценивания")).toBeVisible();

  await task.getByRole("button", { name: "Проверить решение" }).click(); // пустое решение не отправляется
  await expect(task.getByText("Сначала запиши решение.")).toBeVisible();

  const field = task.locator("math-field").first();
  await expect(field).toBeVisible(); // mathlive загрузился и зарегистрировал элемент
  // Ввод через панель символов редактора: нажатия клавиш headless-Chromium в Linux (CI) в поле mathlive не доходят,
  // а панель вставляет формулу его же командой — тот же путь до нашего состояния и сервера.
  await task.getByRole("button", { name: "±", exact: true }).click();
  await expect.poll(() => field.evaluate((el) => (el as HTMLElement & { value: string }).value)).toBe(String.raw`\pm`);
  await task.getByRole("button", { name: "Проверить решение" }).click();
  const result = task.getByRole("region", { name: "Результат проверки" });
  // CI — демо-режим («Без оценки»), единый стенд — настоящая модель («Предварительно: N из 2», 5–15 с и дольше)
  await expect(result.getByText(/^(Без оценки|Предварительно:)/)).toBeVisible({ timeout: AI_GRADE_TIMEOUT });
  await expect(result.getByText(/Образец решения/)).toBeVisible();

  await page.reload(); // решение и результат подтягиваются с сервера
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 20", exact: true }).click();
  await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeVisible();
  expect(violations, "mathlive и редакторы не должны нарушать политику").toEqual([]);
});

test("варианты ОГЭ, часть 2: в №22 есть редактор графика, в №23 — чертёжный редактор", async ({ session: page }) => {
  test.slow(); // проверка решения настоящей моделью — до AI_GRADE_TIMEOUT
  const violations = trackCspViolations(page);
  await page.goto("/oge");
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 22", exact: true }).click();
  const t22 = page.getByRole("article", { name: "Задание 22" });
  await expect(t22.getByRole("heading", { name: "График функции" })).toBeVisible();
  await t22.getByRole("button", { name: "● Точка" }).click();
  await t22.locator("svg.plane").click({ position: { x: 200, y: 120 } });
  await expect(t22.locator("svg.plane .graphPointClosed")).toHaveCount(1);
  await t22.getByRole("button", { name: "Проверить решение" }).click(); // одна точка на графике — уже решение
  await expect(t22.getByRole("region", { name: "Результат проверки" })).toBeVisible({ timeout: AI_GRADE_TIMEOUT });

  await page.getByRole("button", { name: "Задание 23", exact: true }).click();
  const t23 = page.getByRole("article", { name: "Задание 23" });
  const canvas = t23.locator("svg.geometry-canvas");
  await expect(canvas).toBeVisible();
  // точка ставится ровно под курсором: холст держит пропорции viewBox, иначе клик пересчитывался бы со смещением
  await t23.getByRole("button", { name: "● Свободная точка" }).click();
  await canvas.scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  await canvas.click({ position: { x: box.width * 0.25, y: box.height * 0.75 } });
  const dot = (await t23.locator("circle.point").first().boundingBox())!;
  const after = (await canvas.boundingBox())!; // подсказка над холстом меняется после клика и сдвигает его
  expect(Math.abs(dot.x + dot.width / 2 - (after.x + after.width * 0.25))).toBeLessThan(3);
  expect(Math.abs(dot.y + dot.height / 2 - (after.y + after.height * 0.75))).toBeLessThan(3);
  await expect(t23.getByRole("heading", { name: "Решение и обоснование" })).toBeVisible();
  expect(violations).toEqual([]);
});

test("фаза 4: подсказка после ошибки, прогноз на пути, тема и готовый вопрос в ассистенте", async ({ session: page }) => {
  await page.goto("/oge");
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 10", exact: true }).click();
  const task = page.getByRole("article", { name: "Задание 10" });
  const input = task.getByLabel("Ответ на задание 10");
  const options = task.getByRole("list", { name: "Варианты ответа" });
  await expect(input.or(options)).toBeVisible();   // задание загрузилось: поле ответа или варианты
  if (await input.count()) {
    await input.fill("-99999");
    await task.getByRole("button", { name: "Проверить" }).click();
  } else {
    await options.getByRole("button").first().click();
  }
  const hint = task.getByRole("region", { name: "Подсказка" });
  await hint.getByRole("button", { name: "Подсказка" }).click();
  await expect(hint.getByText(/подсказка [1-4]\/4/)).toBeVisible({ timeout: 30_000 });   // настоящая модель — бывает дольше 10 с

  // прогноз: число на главной
  await page.goto("/path");
  await expect(page.getByRole("region", { name: "Мой прогресс" }).getByText(/баллов ОГЭ из 31|прогноз после 10 заданий/)).toBeVisible();

  // правую панель можно убрать вбок — рабочая зона во всю ширину; выбор переживает перезагрузку; вкладка возвращает
  await page.goto("/mistakes");
  const rail = page.getByRole("complementary", { name: "Сводка по ошибкам" });
  await expect(rail).toBeVisible();
  await page.getByRole("button", { name: "Скрыть панель «Сводка по ошибкам»" }).click();
  await expect(rail).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Журнал ошибок" })).toBeVisible();
  await expect(rail).toHaveCount(0);
  await page.getByRole("button", { name: "Показать панель «Сводка по ошибкам»" }).click();
  await expect(rail).toBeVisible();

  await page.goto("/assistant");
  await page.getByText("Выбрать тему разговора").click();
  await page.getByLabel("Тема", { exact: true }).selectOption({ index: 1 });
  await page.getByLabel("Подтема").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Покажи алгоритм решения по шагам" }).click();
  await expect(page.getByRole("log", { name: "Диалог с помощником" }).getByText("AXIOM", { exact: true }))
    .toHaveCount(2, { timeout: 30_000 });   // ответ настоящей модели — до 30 с
});

test("решаем вместе: пошаговый разбор задания открывается и отвечает на шаг", async ({ session: page }) => {
  await page.goto("/oge");
  await page.getByRole("button", { name: "Тренировка по номерам" }).click();
  await page.getByRole("button", { name: "Задание 9", exact: true }).click();
  const task = page.getByRole("article", { name: "Задание 9" });
  await task.getByRole("button", { name: "Решаем вместе" }).click();
  const together = task.getByRole("region", { name: "Решаем вместе" });
  await expect(together.locator("li").first()).toBeVisible({ timeout: 30_000 });   // первая реплика (модель — до 30 с)
  await together.getByLabel("Твой шаг").fill("не знаю, с чего начать");
  await together.getByRole("button", { name: "Дальше" }).click();
  await expect(together.locator("li")).toHaveCount(3, { timeout: 30_000 });   // вопрос, шаг ученика, следующая реплика
});

test("диагностика: связь пропала после последнего ответа – «Поехали» показывает итог", async ({ session: page }) => {
  await placement(page, { start: [PLACEMENT_DONE], finish: [200] });
  await expect(page.getByRole("heading", { name: PLACEMENT_TITLE })).toBeVisible();
});

test("диагностика: итог не посчитался с первого раза – его можно открыть кнопкой", async ({ session: page }) => {
  await placement(page, { start: [PLACEMENT_STEP], finish: [500, 200] });
  await page.getByLabel("Ответ").fill("2");
  await page.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByRole("heading", { name: "Все ответы сохранены" })).toBeVisible();
  await expect(page.getByText("Не получилось подвести итог")).toBeVisible();
  await page.getByRole("button", { name: "Показать итог" }).click();
  await expect(page.getByRole("heading", { name: PLACEMENT_TITLE })).toBeVisible();
});

test("диагностика: ответ сохранился, а подтверждение потерялось – проверка продолжается с нужного места", async ({ session: page }) => {
  const next = { ...PLACEMENT_STEP, answered: 26, task: { ...PLACEMENT_STEP.task, id: "t2", question: "Следующее задание" } };
  await placement(page, { start: [PLACEMENT_STEP, next], answer: "Это задание сейчас не выдано", finish: [] });
  await page.getByLabel("Ответ").fill("2");
  await page.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByText("Следующее задание")).toBeVisible();
  await expect(page.getByLabel("Ответ")).toHaveValue("");
});

test("диагностика: её уже завершили в другой вкладке – ответ открывает итог", async ({ session: page }) => {
  await placement(page, { start: [PLACEMENT_STEP], answer: "Диагностика уже завершена", finish: [200] });
  await page.getByLabel("Ответ").fill("2");
  await page.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByRole("heading", { name: PLACEMENT_TITLE })).toBeVisible();
});

test("диагностика по номерам: задание, ответ с id вопроса и итог по номерам", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], finish: [200], result: OGE_RESULT });
  await expect(page.getByText("Номер 9 · Уравнения")).toBeVisible();
  await expect(page.getByText("Реши уравнение")).toBeVisible();
  const sent = page.waitForRequest((r) => r.url().endsWith("/answer") && r.method() === "POST");
  await answerPlacement(page);
  expect((await sent).postDataJSON()).toEqual({ question_id: "oge:a", answer: "2" });
  await expect(page.getByRole("heading", { name: OGE_TITLE })).toBeVisible();
  await expect(page.getByText("≈ 6 из 14")).toBeVisible();
  await expect(page.getByRole("region", { name: "Результат по номерам" })).toContainText("№9");
});

test("диагностика по номерам: задание ОГЭ с рисунком и вариантами, уходит номер варианта", async ({ session: page }) => {
  const oge = { id: "t7", number: 7, topic: "Числа", subtopic: null, difficulty: 1, question: "Какое утверждение верно?",
    options: ["первое", "второе"], visual: { points: [[-2.2, "a"]], range: [-3, 1], axis_marks: [-3, -2, -1, 0, 1] },
    answer_format: null, context_key: null, criteria: null };
  const step = { ...OGE_STEP, question: { ...OGE_STEP.question, id: "oge:t7", kind: "oge", number: 7, number_title: "Числа", oge, card: null } };
  await placement(page, { start: [step], finish: [200], result: OGE_RESULT });
  await expect(page.getByText("Какое утверждение верно?")).toBeVisible();
  await expect(page.getByRole("img", { name: "Рисунок к заданию" })).toBeVisible();
  const sent = page.waitForRequest((r) => r.url().endsWith("/answer") && r.method() === "POST");
  await page.getByRole("list", { name: "Варианты ответа" }).getByRole("button", { name: /второе/ }).click();
  await page.getByRole("button", { name: "Ответить" }).click();
  expect((await sent).postDataJSON()).toEqual({ question_id: "oge:t7", answer: "2" });
  await expect(page.getByRole("heading", { name: OGE_TITLE })).toBeVisible();
});

test("диагностика по номерам: итог не посчитался с первого раза – его можно открыть кнопкой", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], finish: [500, 200], result: OGE_RESULT });
  await answerPlacement(page);
  await expect(page.getByText("Не получилось подвести итог")).toBeVisible();
  await page.getByRole("button", { name: "Показать итог" }).click();
  await expect(page.getByRole("heading", { name: OGE_TITLE })).toBeVisible();
});

test("диагностика по номерам: подтверждение ответа потерялось – проверка продолжается с нужного места", async ({ session: page }) => {
  const next = { ...OGE_STEP, question: { ...OGE_STEP.question, id: "oge:b", card: { ...OGE_STEP.question.card, statement: "Следующее задание" } } };
  await placement(page, { start: [OGE_STEP, next], answer: "Это задание сейчас не выдано", finish: [] });
  await answerPlacement(page);
  await expect(page.getByText("Следующее задание")).toBeVisible();
  await expect(page.getByLabel("Ответ", { exact: true })).toHaveValue("");
});

test("диагностика по номерам: её уже завершили в другой вкладке – ответ открывает итог", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], answer: "Диагностика уже завершена", finish: [200], result: OGE_RESULT });
  await answerPlacement(page);
  await expect(page.getByRole("heading", { name: OGE_TITLE })).toBeVisible();
});

test("диагностика по номерам: проверка обновилась – первый экран с объяснением", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], answer: "Проверка обновилась. Начни её заново", finish: [] });
  await answerPlacement(page);
  await expect(page.getByText("Проверка обновилась. Начни её заново")).toBeVisible();
  await expect(page.getByRole("button", { name: "Поехали" })).toBeEnabled();
});

test("диагностика: закрыта по сроку – старая вкладка зовёт начать заново, а не показывает пустой итог", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], answer: "Диагностика уже завершена", finish: [409] });
  await answerPlacement(page);
  await expect(page.getByText(PLACEMENT_CLOSED)).toBeVisible();
  await expect(page.getByRole("button", { name: "Поехали" })).toBeEnabled();
  await expect(page.getByText("Проверка пройдена")).toHaveCount(0);
});

test("диагностика: новая проверка после закрытой начинается с чистого экрана", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP, { ...OGE_STEP, answered: 0 }], finish: [409] });
  await page.getByLabel("Ответ", { exact: true }).fill("2");
  await page.getByRole("button", { name: "Завершить досрочно" }).click();
  await page.getByRole("button", { name: "Показать результат" }).click();
  await expect(page.getByText(PLACEMENT_CLOSED)).toBeVisible();
  await page.getByRole("button", { name: "Поехали" }).click();
  await expect(page.getByLabel("Ответ", { exact: true })).toHaveValue("");
  await expect(page.getByRole("button", { name: "Показать результат" })).toHaveCount(0);
});

const ogeStepAt = (number_index: number, answered: number) => ({ ...OGE_STEP, answered, question: { ...OGE_STEP.question, number_index } });

for (const answered of [0, 1]) test(`диагностика: первый номер не проверен, ответов ${answered} – есть только «Прервать»`, async ({ session: page }) => {
  await placement(page, { start: [ogeStepAt(1, answered)], finish: [] });
  await expect(page.getByRole("link", { name: "Прервать" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Завершить досрочно" })).toHaveCount(0);
});

test("диагностика: после первого номера её можно завершить досрочно", async ({ session: page }) => {
  await placement(page, { start: [ogeStepAt(2, 2)], finish: [] });
  await page.getByRole("button", { name: "Завершить досрочно" }).click();
  await expect(page.getByText("Номера, которые не проверены до конца, будут отмечены как «Не проверено»")).toBeVisible();
});

test("диагностика: геометрия проверена частично – сколько номеров, а не вывод о риске", async ({ session: page }) => {
  const strong = [15, 16].map((number) => ({ ...OGE_STRONG, number }));
  const skipped = [17, 18, 19].map((number) => ({ ...OGE_GEOMETRY, number }));
  await placement(page, { start: [OGE_STEP], finish: [200], result: ogeResult([...strong, ...skipped]) });
  await answerPlacement(page);
  await expect(page.getByText("Проверено 2 из 5")).toBeVisible();
  await expect(page.getByText(/В зоне риска|Без явного риска|Не проверена/)).toHaveCount(0);
});

test("диагностика: геометрия проверена целиком и слабая – «В зоне риска»", async ({ session: page }) => {
  const result = ogeResult([15, 16, 17, 18, 19].map((number) => ({ ...OGE_NUMBER, number })));
  await placement(page, { start: [OGE_STEP], finish: [200], result: { ...result, oge: { ...result.oge, geometry_risk: true } } });
  await answerPlacement(page);
  await expect(page.getByText("В зоне риска")).toBeVisible();
});

test("диагностика: завершил досрочно – о непроверенных номерах выводов нет", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], finish: [200], result: ogeResult([OGE_STRONG, OGE_GEOMETRY]) });
  await page.getByRole("button", { name: "Завершить досрочно" }).click();
  await page.getByRole("button", { name: "Показать результат" }).click();
  await expect(page.getByRole("heading", { name: OGE_TITLE })).toBeVisible();
  await expect(page.getByText("Проверка завершена досрочно")).toBeVisible();
  await expect(page.getByText("Не проверена", { exact: true })).toBeVisible();
  await expect(page.getByText("Проверенные номера решены уверенно")).toBeVisible();
  await expect(page.getByText("Остальные можно проверить на вариантах ОГЭ")).toBeVisible();
  await expect(page.getByText(/Первая часть решается уверенно|Без явного риска|Проверка пройдена/)).toHaveCount(0);
});

test("диагностика: пройдена до конца и всё верно – прежний итог", async ({ session: page }) => {
  await placement(page, { start: [OGE_STEP], finish: [200], result: ogeResult([9, 15, 16, 17, 18, 19].map((number) => ({ ...OGE_STRONG, number }))) });
  await answerPlacement(page);
  for (const text of ["Проверка пройдена", "Первая часть решается уверенно", "Без явного риска"]) await expect(page.getByText(text)).toBeVisible();
});

test("пятиминутка: с главной одной кнопкой — пять заданий по одному, итог и серия", async ({ session: page }) => {
  await page.goto("/path");
  const today = page.getByRole("article").filter({ hasText: "Пятиминутка" })      // рядом с уроком
    .or(page.getByRole("region", { name: "На сегодня" }).filter({ hasText: "Пятиминутка" }));   // уроки закрыты
  await today.getByRole("link", { name: /^(Начать|Продолжить)/ }).click();
  await expect(page).toHaveURL(/\/daily$/);
  for (let i = 1; i <= 5; i++) {
    const card = page.getByRole("article", { name: `Задание ${i} из 5` });
    await expect(card).toBeVisible();
    const options = card.getByRole("list", { name: "Варианты ответа" });
    if (await options.count()) await options.getByRole("button").first().click();
    else {
      await card.getByRole("textbox", { name: "Ответ" }).fill("-99999");
      await card.getByRole("button", { name: "Ответить" }).click();
    }
    await card.getByRole("button", { name: i === 5 ? "Готово" : "Дальше →" }).click();
  }
  const done = page.getByRole("region", { name: "Итог пятиминутки" });
  await expect(done).toBeVisible();
  await expect(done.getByText(/Серия:/)).toBeVisible();
});

test("напоминания: включаются в профиле и запоминают час", async ({ session: page }) => {
  await page.goto("/path");
  await page.getByRole("link", { name: "Профиль" }).click();
  await page.getByRole("link", { name: "Настройки" }).click();
  await expect(page).toHaveURL(/\/account$/);
  const card = page.getByRole("region", { name: "Напоминания" });
  await card.getByRole("switch").check();
  await card.getByRole("combobox").selectOption("8");
  await page.reload();
  await expect(card.getByRole("switch")).toBeChecked();
  await expect(card.getByRole("combobox")).toHaveValue("8");
  await card.getByRole("switch").uncheck();
});

test("кабинет учителя: класс, вступление ученика по коду, тепловая карта без почты", async ({ session: page, browser }) => {
  const teacherCtx = await browser.newContext();
  const teacher = await teacherCtx.newPage();
  const temail = `e2e_teacher_${Date.now().toString(36)}@example.com`;
  await teacher.request.post("http://localhost:8000/api/v1/auth/register", { data: { email: temail, password: PASSWORD, grade: 9, parental_consent: true } });
  await teacher.goto("/login");
  await teacher.getByLabel(/email|почта/i).first().fill(temail);
  await teacher.getByLabel(/пароль/i).first().fill(PASSWORD);
  await teacher.getByRole("button", { name: "Войти", exact: true }).click();
  await teacher.waitForURL(/\/(goal|path)/);
  await teacher.goto("/teacher");
  await teacher.getByLabel("Название класса").fill("9Б e2e");
  await teacher.getByRole("button", { name: "Создать" }).click();
  const code = (await teacher.getByLabel("Код класса").textContent())!.trim();
  expect(code).toHaveLength(8);
  // приглашение ссылкой: QR и ссылка /join?code=… — ученику не нужно вводить код
  await expect(teacher.getByRole("img", { name: "QR-код приглашения в класс" })).toBeVisible();
  await expect(teacher.getByText(`/join?code=${code}`)).toBeVisible();

  await page.goto(`/join?code=${code}`);
  await expect(page).toHaveURL(/\/account#class$/);                 // вошедший ученик — сразу к карточке класса в профиле
  const card = page.getByRole("region", { name: "Класс" });
  await expect(card.getByText("Тебя пригласили в класс")).toBeVisible();
  await expect(card.getByLabel("Код класса")).toHaveValue(code);
  await card.getByLabel("Имя для учителя").fill("Ученик E2E");
  await card.getByRole("button", { name: "Вступить" }).click();
  await expect(card.getByText("9Б e2e")).toBeVisible();

  await teacher.reload();
  const table = teacher.getByRole("table", { name: "Тепловая карта класса" });
  await expect(table.getByText("Ученик E2E")).toBeVisible();
  await expect(teacher.getByText(EMAIL)).toHaveCount(0);          // почту ученика учитель не видит

  // классный челлендж (R7): общая цель, ученик видит счёт класса и свой вклад
  const challenge = teacher.getByRole("region", { name: "Челлендж класса" });
  await challenge.getByLabel("Цель: верных ответов").fill("30");
  await challenge.getByRole("button", { name: "Запустить" }).click();
  await expect(challenge.getByText(/из 30 верных ответов/)).toBeVisible();
  await page.reload();
  const mine = page.getByRole("region", { name: "Челлендж класса 9Б e2e" });
  await expect(mine.getByText(/из 30 верных ответов/)).toBeVisible();
  await expect(mine.getByText(/Твой вклад/)).toBeVisible();
  await teacherCtx.close();
});

// --- Удаление аккаунта (152-ФЗ). Последний тест файла: удаляет общего ученика ---------------------------------------

test("план недели: три номера ОГЭ, клик открывает тренировку этого номера", async ({ session: page }) => {
  await page.goto("/path");
  await expect(page.getByRole("link", { name: "Пробник месяца" })).toBeVisible();   // R2: напоминание или «было → стало»
  const plan = page.getByRole("region", { name: "План на неделю" });
  await expect(plan).toBeHidden();                                   // строка свёрнута: главная не перегружена
  await page.getByText("Мой план на неделю").click();
  await expect(plan.getByText(/до ОГЭ \d+ дн\./)).toBeVisible();
  const first = plan.getByRole("link").filter({ hasText: /№\d+/ }).first();
  const number = (await first.locator("span.font-mono").first().textContent())!.replace("№", "").trim();
  await first.click();
  await expect(page).toHaveURL(new RegExp(`/oge\\?number=${number}$`));
  await expect(page.getByRole("button", { name: "Тренировка по номерам" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("article", { name: `Задание ${number}` })).toBeVisible();
});

test("уроки: рекомендация на главной, урок по шагам, место сохраняется, другой урок из каталога", async ({ session: page }) => {
  await page.goto("/path");
  await page.getByRole("region", { name: "На сегодня" }).getByRole("link", { name: "Начать урок" }).click();
  await expect(page).toHaveURL(/\/lessons$/);
  await expect(page.getByRole("heading", { name: "Зачем это нужно" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Подумать и посмотреть решение" }).click();
  // медленная связь: место сохраняется секунду, а ученик уходит и возвращается сразу
  await page.route("**/topic-lessons/*/position", async (route) => {
    await new Promise((r) => setTimeout(r, 1000));
    await route.continue();
  });
  await page.getByRole("button", { name: "Дальше", exact: true }).click();
  await expect(page.getByRole("heading", { name: "О чём урок" })).toBeVisible();
  await page.getByRole("button", { name: "Начать", exact: true }).click();
  await expect(page.getByRole("heading", { name: "О чём урок" })).toHaveCount(0);
  const heading = await page.locator(".lessonTheory h2").first().textContent();
  await page.getByRole("button", { name: "Прервать, продолжу позже" }).click();
  await page.getByRole("link", { name: "Продолжить урок" }).click();
  await expect(page.locator(".lessonTheory h2").first()).toHaveText(heading!, { timeout: 30_000 });
  await page.unroute("**/topic-lessons/*/position");

  await page.getByRole("button", { name: "Выбрать другой урок" }).click();
  await expect(page.getByRole("heading", { name: "Следующий урок" })).toBeVisible();
  await page.getByRole("button", { name: "Все уроки" }).click();
  await page.getByRole("button", { name: "№9", exact: true }).click();
  await page.getByRole("button", { name: /^Открыть урок:/ }).first().click();
  await expect(page.getByText(/^№9 · урок/)).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Выбрать другой урок" }).click();
});

test("практика: №8, ветка, ошибка с подсказкой, задание сохраняется, старая «Тренировка» ведёт сюда", async ({ session: page }) => {
  await page.goto("/training");
  await expect(page).toHaveURL(/\/practice$/);
  await page.getByRole("button", { name: "Номер 8", exact: true }).click();
  await page.getByRole("group", { name: "Тема подготовки №8" }).getByRole("button", { name: "Корни" }).click();
  await expect(page.getByRole("region", { name: /^Твой путь/ }).getByText("Ты здесь")).toBeVisible({ timeout: 30_000 });

  const task = page.getByRole("article", { name: "Задание" });
  await expect(task.getByRole("textbox", { name: "Ответ" })).toBeVisible({ timeout: 30_000 });
  const statement = await task.locator(".condition").textContent();
  await task.getByRole("textbox", { name: "Ответ" }).fill("123456789");
  await task.getByRole("button", { name: "Проверить" }).click();
  await expect(task.getByRole("status")).toBeVisible({ timeout: 30_000 });
  await expect(task.getByRole("note", { name: "Подсказка" })).toBeVisible();

  await page.reload();          // номер, ветка и нерешённое задание на месте
  await expect(page.getByRole("button", { name: "Номер 8", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("article", { name: "Задание" }).locator(".condition")).toHaveText(statement!, { timeout: 30_000 });
});

test("быстрая проверка №6: 5 заданий, итог по темам, «Тренировать» открывает слабую тему", async ({ session: page }) => {
  await page.goto("/practice?number=6");
  await page.getByRole("button", { name: /С чего начать/ }).click();
  const task = page.getByRole("article", { name: "Задание" });
  const answer = task.getByRole("textbox", { name: "Ответ" });
  // её банк: три задания на обыкновенные дроби, два на десятичные; в десятичных одна ошибка и один пропуск
  for (const [i, value] of ["3,91", "0,32", "1,8", "1"].entries()) {
    await expect(page.getByText(`${i + 1} из 5. Ответы покажем в конце.`)).toBeVisible({ timeout: 30_000 });
    await answer.fill(value);
    await task.getByRole("button", { name: "Дальше" }).click();
  }
  await task.getByRole("button", { name: "Не знаю, пропустить" }).click();

  await expect(page.getByText("3 из 5", { exact: true })).toBeVisible({ timeout: 30_000 });
  const groups = page.getByRole("list", { name: "По темам" });
  await expect(groups.getByRole("listitem").filter({ hasText: "Обыкновенные дроби" })).toContainText("3 из 3");
  await expect(groups.getByRole("listitem").filter({ hasText: "Десятичные дроби" })).toContainText("0 из 2");
  await page.getByText("Посмотреть ответы").click();
  await expect(page.getByText("Пропущено")).toBeVisible();
  await page.getByRole("button", { name: "Тренировать" }).click();
  await expect(page.getByRole("button", { name: "Десятичные дроби", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("article", { name: "Задание" })).toBeVisible({ timeout: 30_000 });
});

test("моя страница: ник виден на обложке, закрытое оформление можно примерить, но не надеть", async ({ session: page }) => {
  await page.goto("/me?tab=look");
  await page.getByLabel("Ник", { exact: true }).fill("Кот Шрёдингера");
  await page.getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Кот Шрёдингера" })).toBeVisible();
  await page.getByRole("button", { name: /Золото/ }).first().click();
  await expect(page.getByText(/^Примерка:/)).toBeVisible();
  await page.getByRole("button", { name: "Отмена" }).click();
  await page.goto("/me?tab=gifts");
  await page.getByLabel("Код подарка").fill("AAAA-AAAA");
  await page.getByRole("button", { name: "Открыть", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: /код/i })).toBeVisible();
});

test("позови друга: своя ссылка в профиле, счётчики, ссылка /r/… ведёт вошедшего на главную", async ({ session: page }) => {
  await page.goto("/account");
  const card = page.getByRole("region", { name: "Позови друга" });
  const link = (await card.getByText(/\/r\/[A-Z0-9]{8}$/).textContent())!.trim();
  await expect(card.getByText(/Пришло друзей: 0/)).toBeVisible();
  await expect(card.getByRole("link", { name: "Поделиться ВКонтакте" })).toHaveAttribute("href", /vk\.com\/share\.php/);
  await page.goto(new URL(link).pathname);
  await expect(page).toHaveURL(/\/path$/);
});

test("отчёт родителю: почта отправлена на подтверждение, без подтверждения — ждём", async ({ session: page }) => {
  await page.goto("/account");
  const card = page.getByRole("region", { name: "Отчёт родителю" });
  await card.getByLabel("Почта родителя").fill(`parent_${stamp}@example.com`);
  await card.getByRole("button", { name: "Отправить приглашение" }).click();
  await expect(card.getByText("Ждём, когда родитель подтвердит почту")).toBeVisible();
  await card.getByRole("button", { name: "Убрать" }).click();
  await expect(card.getByLabel("Почта родителя")).toBeVisible();

  await page.goto("/parent/confirm?token=" + "x".repeat(40));   // страница открыта без входа; неверный код — отказ
  await page.getByRole("button", { name: "Подтвердить и получать отчёты" }).click();
  await expect(page.getByText("Ссылка недействительна или устарела")).toBeVisible();
});

test("админка закрыта для ученика: нет ссылки, разделы отвечают «не найдена»", async ({ session: page }) => {
  await page.goto("/path");
  await expect(page.getByRole("navigation", { name: "Основная" }).getByRole("link", { name: "Главная" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Админка" })).toHaveCount(0);
  for (const path of ["/admin", "/admin/metrics", "/admin/feedback", "/admin/content", "/admin/users", "/admin/staff", "/admin/audit"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: "Страница не найдена" })).toBeVisible();
  }
});

test("админка владельца: найти задание, исправить ответ, откатить, снять с выдачи — всё в журнале", async ({ browser }) => {
  // Владелец — ADMIN_EMAILS стенда (CI и локальный .env): e2e_owner@example.com. На свежей базе — регистрация.
  const page = await (await browser.newContext()).newPage();
  const OWNER = "e2e_owner@example.com";
  await page.goto("/login");
  await page.getByLabel("Email").fill(OWNER);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  if (!(await page.waitForURL(/\/(path|goal)$/, { timeout: 5_000 }).then(() => true, () => false))) {
    await page.goto("/register");
    await page.getByLabel("Email").fill(OWNER);
    await page.getByLabel("Пароль").fill(PASSWORD);
    await page.getByRole("checkbox", { name: /согласие на обработку/ }).check();
    await page.getByRole("button", { name: "Создать аккаунт" }).click();
    await expect(page).toHaveURL(/\/goal$/);
  }

  await page.goto("/admin");
  await expect(page.getByText("Админка · Владелец")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Новые сообщения" })).toBeVisible();   // обзор
  await expect(page.getByRole("heading", { name: "Система" })).toBeVisible();
  await page.getByRole("navigation", { name: "Разделы админки" }).getByRole("link", { name: "Контент" }).click();
  await page.getByRole("tab", { name: "Все" }).click();
  await page.getByLabel("Номер ОГЭ").selectOption("9");
  await page.locator('a[href^="/admin/content/"]:not([href$="/new"])').first().click();
  await expect(page.getByRole("heading", { name: "Правильный ответ" })).toBeVisible();

  const answer = page.locator("section", { has: page.getByRole("heading", { name: "Правильный ответ" }) });
  await answer.getByRole("button", { name: "Исправить" }).click();
  await answer.getByLabel("Правильный ответ").fill("12345");
  await answer.getByLabel("Причина правки").fill("e2e: проверка правки");
  await answer.getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByText("Правильный ответ: исправлено.")).toBeVisible();
  await expect(answer.getByText("12345")).toBeVisible();
  await page.getByRole("button", { name: "Откатить" }).click();
  await expect(page.getByText("Правка откачена: снова как в банке.")).toBeVisible();
  await expect(answer.getByText("12345")).toHaveCount(0);

  await page.getByLabel("Причина снятия").fill("e2e: проверка снятия");
  await page.getByRole("button", { name: "Снять с выдачи" }).click();
  await expect(page.getByText("Снято с выдачи: e2e: проверка снятия")).toBeVisible();
  await page.getByRole("button", { name: "Вернуть в выдачу" }).click();
  await expect(page.getByText("Задание снова выдаётся.")).toBeVisible();

  // новое задание — черновиком; «Засчитается?» показывает, примет ли автопроверка запись ученика
  await page.goto("/admin/content/new");
  await page.getByLabel("Тема (как в банке, например «Уравнения»)").fill("Уравнения");
  await page.getByLabel("Условие").fill("e2e: решите уравнение $4x=1$.");
  await page.getByLabel("Правильный ответ").fill("0,25");
  await page.getByLabel("Проверить: так напишет ученик").fill("1/4");
  await page.getByRole("button", { name: "Засчитается?" }).click();
  await expect(page.getByText(/✓ Засчитается/)).toBeVisible();
  await page.getByLabel("Разбор (виден ученику после ответа)").fill("Разделим обе части на 4.");
  await page.getByRole("button", { name: "Создать черновик" }).click();
  await expect(page).toHaveURL(/\/admin\/content\/[0-9a-f-]{36}$/);
  await expect(page.getByText(/Снято с выдачи: черновик/)).toBeVisible();

  // ИИ: лимит меняется кнопкой и возвращается «по умолчанию» (значение из .env)
  await page.goto("/admin/ai");
  const chatLimit = page.getByLabel("Сообщений ассистенту на ученика в день");
  const before = Number(await chatLimit.inputValue());
  await chatLimit.fill(String(before + 1));
  await chatLimit.locator("xpath=..").getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByText(`Сообщений ассистенту на ученика в день: ${before + 1}.`)).toBeVisible();
  await page.getByRole("button", { name: "по умолчанию" }).click();
  await expect(page.getByText("Сообщений ассистенту на ученика в день: как в .env.")).toBeVisible();
  await expect(chatLimit).toHaveValue(String(before));

  await page.goto("/admin/audit");
  const log = page.getByRole("table");
  for (const action of ["Настройка ИИ", "Создано задание (черновик)", "Правка задания", "Откат правки", "Задание снято с выдачи", "Задание возвращено в выдачу"]) {
    await expect(log.getByText(action).first()).toBeVisible();
  }
});

test("удаление аккаунта: защитное слово и пароль, после — данных и входа нет", async ({ session: page }) => {
  await page.goto("/path");
  await page.getByRole("link", { name: "Профиль" }).click();
  await page.getByRole("link", { name: "Настройки" }).click(); // внизу — аккаунт и удаление
  await expect(page).toHaveURL(/\/account$/);

  const submit = page.getByRole("button", { name: "Удалить аккаунт навсегда" });
  await expect(submit).toBeDisabled(); // без слова и пароля кнопка не нажимается
  await page.getByLabel(/напиши УДАЛИТЬ/).fill("удалить");
  await page.getByLabel("Пароль").fill("wrong-password-1");
  await submit.click();
  await expect(page.getByRole("alert").filter({ hasText: "Неверный пароль" })).toBeVisible(); // у Next есть свой скрытый alert
  await expect(page).toHaveURL(/\/account$/); // аккаунт на месте

  await page.getByLabel("Пароль").fill(PASSWORD);
  await submit.click();
  await expect(page).toHaveURL(/\/\?deleted=1$/);
  await expect(page.getByRole("status")).toContainText("Аккаунт и все данные удалены");
  expect((await page.context().cookies()).filter((c) => SESSION_COOKIES.includes(c.name))).toEqual([]);

  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page.locator("p.text-brick")).toBeVisible(); // войти больше нельзя
  await expect(page).toHaveURL(/\/login$/);
});
