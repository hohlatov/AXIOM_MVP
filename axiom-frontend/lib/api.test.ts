import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";

// apiFetch — единственная дверь фронтенда в backend. Сессия живёт в httpOnly-cookie (docs/security/session-cookies.md),
// поэтому здесь проверяется то, что ломает вход: запросы идут с cookie и защитным заголовком, токены нигде не хранятся,
// при 401 сессия обновляется ровно один раз и без бесконечных повторов, ошибки читаемы.

const API = "http://localhost:8000";

type ApiModule = typeof import("./api");

/** Браузерное окружение: читаемый маркер сессии в document.cookie; доступ к localStorage — ошибка теста. */
function installBrowser(cookie = "axiom_session=1") {
  vi.stubGlobal("document", { cookie });
  vi.stubGlobal("window", {});
  vi.stubGlobal(
    "localStorage",
    new Proxy({}, {
      get() {
        throw new Error("токены не должны попадать в localStorage");
      },
    })
  );
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

async function load(): Promise<ApiModule> {
  vi.resetModules(); // у модуля есть состояние (refreshInFlight) — каждому тесту чистое
  return import("./api");
}

type Failure = Error & { status: number };

/** Ждёт отказа запроса и отдаёт ошибку; если запрос неожиданно выполнился — тест падает. */
async function failure(p: Promise<unknown>): Promise<Failure> {
  try {
    await p;
  } catch (e) {
    return e as Failure;
  }
  throw new Error("ожидали ошибку, а запрос выполнился");
}

function headersOf(init: RequestInit | undefined): Record<string, string> {
  return (init?.headers as Record<string, string> | undefined) ?? {};
}

describe("apiFetch: cookie-сессия", () => {
  it("шлёт cookie (credentials: include) и защитный заголовок, но не Authorization", async () => {
    installBrowser();
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    await apiFetch("/api/v1/path");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${API}/api/v1/path`);
    expect(init.credentials).toBe("include");
    expect(headersOf(init)["X-Requested-With"]).toBe("axiom");
    expect(headersOf(init).Authorization).toBeUndefined();
  });

  it("токены не хранятся в localStorage (любое обращение к нему в этом тесте — ошибка)", async () => {
    installBrowser();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ ok: true })));
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).resolves.toEqual({ ok: true });
  });

  it("ширина окна уходит только в изменяющих запросах", async () => {
    installBrowser();
    vi.stubGlobal("window", { innerWidth: 375.4 });
    const fetchMock = vi.fn().mockImplementation(async () => json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    await apiFetch("/api/v1/path");
    await apiFetch("/api/v1/placement", { method: "POST" });
    const sent = fetchMock.mock.calls.map(([, init]) => headersOf(init)["X-Viewport-Width"]);
    expect(sent).toEqual([undefined, "375"]);
  });

  it("версия согласия на сайте и на сервере одна", async () => {
    const { CONSENT_VERSION } = await import("./legal");
    expect(readFileSync("../axiom-backend/app/core/legal.py", "utf8")).toContain(`\nCONSENT_VERSION = "${CONSENT_VERSION}"`);
  });

  it("204 возвращает undefined, а не пытается разбирать тело", async () => {
    installBrowser();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/x", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("свои заголовки вызывающего добавляются, а защитный остаётся", async () => {
    installBrowser();
    const fetchMock = vi.fn().mockResolvedValue(json({}));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    await apiFetch("/api/v1/x", { headers: { "X-Custom": "1" } });
    expect(headersOf(fetchMock.mock.calls[0][1])).toMatchObject({ "X-Custom": "1", "X-Requested-With": "axiom" });
  });
});

describe("hasSession: маркер сессии", () => {
  it.each([
    ["axiom_session=1", true],
    ["a=1; axiom_session=1; b=2", true],
    ["a=1;axiom_session=1", true],
    ["axiom_session=0", false],
    ["xaxiom_session=1", false],
    ["axiom_access=secret", false], // httpOnly-cookie скрипту не видна; даже если бы была — маркером она не считается
    ["", false],
  ])("%j → %s", async (cookie, expected) => {
    installBrowser(cookie);
    const { hasSession } = await load();
    expect(hasSession()).toBe(expected);
  });

  it("вне браузера (нет document) сессии нет", async () => {
    vi.stubGlobal("document", undefined);
    const { hasSession } = await load();
    expect(hasSession()).toBe(false);
  });
});

describe("apiFetch: обновление сессии при 401", () => {
  /** Backend-заглушка: защищённый адрес отвечает 401, пока не было успешного refresh; /auth/refresh отвечает как задано. */
  function backend(opts: { refreshOk?: boolean; protectedAlways401?: boolean } = {}) {
    const calls = { refresh: 0, protected: 0 };
    let refreshed = false;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      // Предохранитель: сломанный код мог бы повторять запросы бесконечно и ронять весь прогон тестов, а так тест просто краснеет
      if (calls.refresh + calls.protected > 20) throw new Error("runaway retry loop");
      if (url.endsWith("/api/v1/auth/refresh")) {
        calls.refresh++;
        expect(init?.method).toBe("POST");
        expect(init?.credentials).toBe("include");
        expect(headersOf(init)["X-Requested-With"]).toBe("axiom");
        if (opts.refreshOk === false) return json({ detail: "expired" }, 401);
        refreshed = true;
        return json({ access_token: "new" });
      }
      calls.protected++;
      if (opts.protectedAlways401 || !refreshed) return json({ detail: "Невалидный токен" }, 401);
      return json({ data: 42 });
    });
    vi.stubGlobal("fetch", fetchMock);
    return calls;
  }

  it("обновляет сессию и повторяет запрос", async () => {
    installBrowser();
    const calls = backend();
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).resolves.toEqual({ data: 42 });
    expect(calls).toEqual({ refresh: 1, protected: 2 });
  });

  it("параллельные 401 вызывают /auth/refresh один раз, а не по разу на запрос", async () => {
    installBrowser();
    const calls = backend();
    const { apiFetch } = await load();
    const results = await Promise.all([apiFetch("/api/v1/a"), apiFetch("/api/v1/b"), apiFetch("/api/v1/c")]);
    expect(results).toEqual([{ data: 42 }, { data: 42 }, { data: 42 }]);
    expect(calls.refresh).toBe(1);
  });

  it("если обновление не помогло, ошибка 401 доходит до вызывающего", async () => {
    installBrowser();
    const calls = backend({ refreshOk: false });
    const { apiFetch, ApiError } = await load();
    const err = await failure(apiFetch("/api/v1/path"));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(401);
    expect(calls).toEqual({ refresh: 1, protected: 1 });
  });

  it("не зацикливается: после успешного обновления повтор снова 401 — это ошибка, а не новый круг", async () => {
    installBrowser();
    const calls = backend({ protectedAlways401: true });
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).rejects.toMatchObject({ status: 401 });
    expect(calls).toEqual({ refresh: 1, protected: 2 });
  });

  it("проверка сессии при загрузке (/auth/me) тоже восстанавливается через refresh: иначе после часа вкладка выкидывала бы на вход", async () => {
    installBrowser();
    const calls = backend();
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/auth/me")).resolves.toEqual({ data: 42 });
    expect(calls.refresh).toBe(1);
  });

  it("анонимный посетитель (маркера сессии нет): обновление не пробуется и лимит refresh не тратится", async () => {
    installBrowser("");
    const calls = backend();
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/auth/me")).rejects.toMatchObject({ status: 401 });
    await expect(apiFetch("/api/v1/path")).rejects.toMatchObject({ status: 401 });
    expect(calls.refresh).toBe(0);
  });

  it("401 на самих auth-эндпоинтах (неверный пароль) обновлением не лечится", async () => {
    installBrowser(); // маркер есть, но это не истёкшая сессия, а неверный пароль
    const fetchMock = vi.fn().mockResolvedValue(json({ detail: "Неверный email или пароль" }, 401));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    const err = await failure(apiFetch("/api/v1/auth/login", { method: "POST", body: "{}" }));
    expect(err).toMatchObject({ status: 401, message: "Неверный email или пароль" });
    expect(fetchMock).toHaveBeenCalledTimes(1); // ни refresh, ни повтора
  });
});

describe("apiFetch: текст ошибок для ученика", () => {
  async function errorFor(res: Response) {
    installBrowser();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(res));
    const { apiFetch } = await load();
    return failure(apiFetch("/api/v1/x"));
  }

  it("бизнес-ошибка backend (detail-строка) показывается как есть", async () => {
    const err = await errorFor(json({ detail: "Email уже зарегистрирован" }, 409));
    expect(err).toMatchObject({ status: 409, message: "Email уже зарегистрирован" });
  });

  it("422 с массивом ошибок валидации склеивается в текст, а не в «[object Object]»", async () => {
    const err = await errorFor(json({ detail: [{ loc: ["body", "email"], msg: "value is not a valid email address", type: "x" }, { msg: "field required" }] }, 422));
    expect(err.message).toBe("value is not a valid email address, field required");
    expect(err.message).not.toContain("[object Object]");
  });

  it("403 от защиты CSRF читается как обычная ошибка", async () => {
    const err = await errorFor(json({ detail: "Запрос отклонён: нет заголовка защиты от CSRF" }, 403));
    expect(err).toMatchObject({ status: 403 });
  });

  it("тело не JSON (например, страница прокси) — сообщение по умолчанию", async () => {
    const err = await errorFor(new Response("<html>Bad gateway</html>", { status: 502 }));
    expect(err).toMatchObject({ status: 502, message: "Что-то пошло не так. Попробуйте ещё раз." });
  });

  it("JSON неожиданной формы — тоже сообщение по умолчанию", async () => {
    const err = await errorFor(json({ error: "x" }, 500));
    expect(err.message).toBe("Что-то пошло не так. Попробуйте ещё раз.");
  });
});

describe("apiFetch: неоднозначная запись ответа (гипотеза E1)", () => {
  it("detail-объект с кодом: текст в message, код в code, isAmbiguousAnswer его узнаёт", async () => {
    installBrowser();
    const message = "Запись «-6 0» можно понять по-разному: «-6; 0» или «-60».";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: { code: "answer_ambiguous", message } }, 422)));
    const { apiFetch, isAmbiguousAnswer } = await load();
    const err = await failure(apiFetch("/api/v1/practice/9/check", { method: "POST" }));
    expect(err.message).toBe(message);
    expect(err.status).toBe(422);
    expect(isAmbiguousAnswer(err)).toBe(true);
  });

  it("обычная 422 (строка или ошибки валидации) — не «уточни запись»", async () => {
    installBrowser();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Запиши ответ." }, 422)));
    const { apiFetch, isAmbiguousAnswer } = await load();
    const err = await failure(apiFetch("/api/v1/practice/9/check", { method: "POST" }));
    expect(err.message).toBe("Запиши ответ.");
    expect(isAmbiguousAnswer(err)).toBe(false);
  });
});

afterEach(() => vi.unstubAllGlobals());
