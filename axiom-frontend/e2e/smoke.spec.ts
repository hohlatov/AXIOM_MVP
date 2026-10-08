import { expect, test, type Page } from "@playwright/test";

/**
 * Ключевой путь ученика в настоящем браузере против настоящего backend:
 * регистрация → цель → путь → вход/выход → занятие → ошибка → журнал ошибок → свободная практика.
 *
 * Один ученик на весь файл (регистрация ограничена 5/час с одного IP): сначала создаётся через интерфейс,
 * дальше в него входят. Префикс e2e_ в адресе отличает тестовых учеников от настоящих (чистка — docs/qa/e2e.md);
 * зона .test для адреса не годится: backend отклоняет служебные домены.
 */
const stamp = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
const EMAIL = `e2e_smoke_${stamp}@example.com`;
const PASSWORD = "e2e-password-123";

test.describe.configure({ mode: "serial" });

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page).toHaveURL(/\/path$/);
}

test("без входа защищённая страница ведёт на /login", async ({ page }) => {
  await page.goto("/path");
  await expect(page).toHaveURL(/\/login$/);
});

test("неверный пароль: ошибка на форме, ученик остаётся на /login", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`e2e_nobody_${stamp}@example.com`);
  await page.getByLabel("Пароль").fill("wrong-password-1");
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page.locator("p.text-brick")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
});

test("регистрация требует согласия родителя", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Email").fill(`e2e_nocheck_${stamp}@example.com`);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Создать аккаунт" }).click();
  await expect(page).toHaveURL(/\/register$/); // без галочки дальше не пускает
  await expect(page.locator("p.text-brick")).toBeVisible();
});

test("регистрация → цель → путь математики", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Создать аккаунт" }).click();

  await expect(page).toHaveURL(/\/goal$/);
  await page.getByRole("button", { name: "Пропустить" }).click();

  await expect(page).toHaveURL(/\/path$/);
  await expect(page.getByRole("heading", { name: "Путь · математика" })).toBeVisible();
  await expect(page.getByText("Начать здесь")).toBeVisible();
  for (const topic of ["Проценты", "Уравнения", "Прогрессии", "Вероятность"]) {
    await expect(page.getByText(topic).first()).toBeVisible();
  }
});

test("выход и повторный вход возвращают на путь", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Выйти" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/path");
  await expect(page).toHaveURL(/\/login$/); // после выхода токена нет
  await signIn(page);
  await expect(page.getByRole("heading", { name: "Путь · математика" })).toBeVisible();
});

test("занятие: неверный ответ в тренировке попадает в журнал ошибок", async ({ page }) => {
  await signIn(page);
  const topic = (await page.locator("section", { hasText: "Начать здесь" }).locator("p.font-display").innerText()).trim();

  await page.getByRole("link", { name: "Открыть занятие" }).click();
  await expect(page).toHaveURL(/\/lesson\?/);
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

  await answer.fill("-99999");
  await page.getByRole("button", { name: "Ответить" }).click();
  await expect(page.getByText(/Не сошлось/)).toBeVisible();
  await page.getByRole("button", { name: "Разобрать" }).click();
  await expect(page.getByText(/^Ответ:/).first()).toBeVisible();

  await page.getByRole("navigation").getByRole("link", { name: "Ошибки" }).click();
  await expect(page).toHaveURL(/\/mistakes$/);
  await expect(page.getByRole("heading", { name: "Журнал ошибок" })).toBeVisible();
  await expect(page.getByText(new RegExp(`Математика · ${topic}`)).first()).toBeVisible();
});

test("свободная практика: ответ проверяется", async ({ page }) => {
  await signIn(page);
  await page.getByRole("navigation").getByRole("link", { name: "Практика" }).click(); // в меню; на экране пути есть ещё карточка-ссылка
  await expect(page.getByRole("heading", { name: "Свободная практика" })).toBeVisible();
  await page.getByPlaceholder("Твой ответ").fill("-99999");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.getByText(/Не сошлось/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Следующее задание" })).toBeVisible();
});
