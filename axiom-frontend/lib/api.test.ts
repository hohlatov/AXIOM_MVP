import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// apiFetch — единственная дверь фронтенда в backend. Здесь проверяется то, что ломает вход и сессию:
// подстановка токена, обновление при 401 (ровно один раз и без бесконечных повторов) и текст ошибок.

type ApiModule = typeof import("./api");

const API = "http://localhost:8000";

function installBrowser(initial: Record<string, string> = {}) {
  const store = new Map(Object.entries(initial));
  vi.stubGlobal("window", {});
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, String(v)),
    removeItem: (k: string) => void store.delete(k),
  });
  return store;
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

function authHeader(init: RequestInit | undefined): string | undefined {
  return (init?.headers as Record<string, string> | undefined)?.Authorization;
}

describe("apiFetch: токен", () => {
  beforeEach(() => void installBrowser());

  it("без токена не шлёт заголовок Authorization", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    await apiFetch("/api/v1/path");
    expect(fetchMock).toHaveBeenCalledWith(`${API}/api/v1/path`, expect.anything());
    expect(authHeader(fetchMock.mock.calls[0][1])).toBeUndefined();
  });

  it("с токеном шлёт Bearer", async () => {
    installBrowser({ axiom_access_token: "abc" });
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    const { apiFetch } = await load();
    await apiFetch("/api/v1/path");
    expect(authHeader(fetchMock.mock.calls[0][1])).toBe("Bearer abc");
  });

  it("204 возвращает undefined, а не пытается разбирать тело", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/x", { method: "DELETE" })).resolves.toBeUndefined();
  });
});

describe("apiFetch: обновление токена при 401", () => {
  /** Backend-заглушка: защищённый адрес пускает только токен «new», /auth/refresh выдаёт новую пару. */
  function backend(opts: { refreshOk?: boolean; protectedAlways401?: boolean } = {}) {
    const calls = { refresh: 0, protected: 0 };
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      // Предохранитель: сломанный код мог бы повторять запросы бесконечно и ронять весь прогон тестов, а так тест просто краснеет
      if (calls.refresh + calls.protected > 20) throw new Error("runaway retry loop");
      if (url.endsWith("/api/v1/auth/refresh")) {
        calls.refresh++;
        return opts.refreshOk === false ? json({ detail: "expired" }, 401) : json({ access_token: "new", refresh_token: "r2" });
      }
      calls.protected++;
      if (opts.protectedAlways401 || authHeader(init) !== "Bearer new") return json({ detail: "Невалидный токен" }, 401);
      return json({ data: 42 });
    });
    vi.stubGlobal("fetch", fetchMock);
    return calls;
  }

  it("обновляет токен, повторяет запрос и сохраняет новую пару", async () => {
    const store = installBrowser({ axiom_access_token: "old", axiom_refresh_token: "r1" });
    const calls = backend();
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).resolves.toEqual({ data: 42 });
    expect(calls).toEqual({ refresh: 1, protected: 2 });
    expect(store.get("axiom_access_token")).toBe("new");
    expect(store.get("axiom_refresh_token")).toBe("r2");
  });

  it("параллельные 401 вызывают /auth/refresh один раз, а не по разу на запрос", async () => {
    installBrowser({ axiom_access_token: "old", axiom_refresh_token: "r1" });
    const calls = backend();
    const { apiFetch } = await load();
    const results = await Promise.all([apiFetch("/api/v1/a"), apiFetch("/api/v1/b"), apiFetch("/api/v1/c")]);
    expect(results).toEqual([{ data: 42 }, { data: 42 }, { data: 42 }]);
    expect(calls.refresh).toBe(1);
  });

  it("если refresh не помог: токены стираются, ошибка 401 доходит до вызывающего", async () => {
    const store = installBrowser({ axiom_access_token: "old", axiom_refresh_token: "r1" });
    backend({ refreshOk: false });
    const { apiFetch, ApiError } = await load();
    const err = await failure(apiFetch("/api/v1/path"));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(401);
    expect(store.has("axiom_access_token")).toBe(false);
    expect(store.has("axiom_refresh_token")).toBe(false);
  });

  it("не зацикливается: после успешного refresh повтор снова 401 — это ошибка, а не новый круг", async () => {
    installBrowser({ axiom_access_token: "old", axiom_refresh_token: "r1" });
    const calls = backend({ protectedAlways401: true });
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).rejects.toMatchObject({ status: 401 });
    expect(calls).toEqual({ refresh: 1, protected: 2 });
  });

  it("без refresh-токена на 401 сразу ошибка, /auth/refresh не вызывается", async () => {
    installBrowser({ axiom_access_token: "old" });
    const calls = backend();
    const { apiFetch } = await load();
    await expect(apiFetch("/api/v1/path")).rejects.toMatchObject({ status: 401 });
    expect(calls.refresh).toBe(0);
  });
});

describe("apiFetch: текст ошибок для ученика", () => {
  beforeEach(() => void installBrowser());

  async function errorFor(res: Response) {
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

  it("тело не JSON (например, страница прокси) — сообщение по умолчанию", async () => {
    const err = await errorFor(new Response("<html>Bad gateway</html>", { status: 502 }));
    expect(err).toMatchObject({ status: 502, message: "Что-то пошло не так. Попробуйте ещё раз." });
  });

  it("JSON неожиданной формы — тоже сообщение по умолчанию", async () => {
    const err = await errorFor(json({ error: "x" }, 500));
    expect(err.message).toBe("Что-то пошло не так. Попробуйте ещё раз.");
  });
});

afterEach(() => vi.unstubAllGlobals());
