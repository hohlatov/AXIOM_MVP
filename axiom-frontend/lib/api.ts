const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  /** Машинный код ошибки, если сервер его прислал ({"detail": {"code", "message"}}). */
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Код ответа сервера «запись ответа неоднозначна» (axiom-backend/app/core/answer_notation.py, гипотеза E1). */
export const AMBIGUOUS_ANSWER = "answer_ambiguous";

/** Сервер не стал оценивать ответ: запись можно прочитать по-разному («-6 0»). В message — как её можно понять и
 * как записать; ответ не засчитан и не записан, ученик исправляет запись и отправляет снова. */
export function isAmbiguousAnswer(e: unknown): e is ApiError {
  return e instanceof ApiError && e.code === AMBIGUOUS_ANSWER;
}

/**
 * Сессия живёт в httpOnly-cookie, которые backend ставит при входе (docs/security/session-cookies.md): скрипт страницы
 * токен не видит и сохранить его не может. Поэтому здесь нет ни localStorage, ни заголовка Authorization.
 *
 * Каждый запрос идёт с `credentials: "include"` (браузер сам прикладывает cookie, в том числе на другой порт или
 * поддомен) и с заголовком X-Requested-With: axiom — без него backend не принимает изменяющие запросы с cookie (защита от CSRF).
 */
const CSRF_HEADERS = { "X-Requested-With": "axiom" } as const;

/** Ширина окна для журнала действий (backend, app/core/device.py): по ней видно, на каком экране случилась ошибка. */
function viewportHeader(method = "GET"): Record<string, string> {
  if (typeof window === "undefined" || method.toUpperCase() === "GET") return {};
  return window.innerWidth > 0 ? { "X-Viewport-Width": String(Math.round(window.innerWidth)) } : {};
}

/**
 * Есть ли у браузера сессия. Backend рядом с httpOnly-cookie ставит читаемый маркер axiom_session=1 (это не секрет).
 * По нему решаем, стоит ли пробовать /auth/refresh: иначе каждый анонимный посетитель дёргал бы его и съедал лимит
 * по IP (в школе за одним NAT он общий).
 */
export function hasSession(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie.split(/;\s*/).includes("axiom_session=1");
}

// Несколько запросов могут получить 401 почти одновременно (например, экран открывает пару запросов сразу) —
// попытки обновить сессию сводим в один запрос.
let refreshInFlight: Promise<boolean> | null = null;

async function tryRefreshSession(): Promise<boolean> {
  if (!hasSession()) return false;

  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers: { ...CSRF_HEADERS },
        });
        return res.ok;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

const SESSION_CHECK_PATH = "/api/v1/auth/me";

/**
 * 401 на auth-эндпоинтах (вход с неверным паролем, выход, сам refresh) — не «истёкшая сессия»: обновлять нечего.
 * Исключение — /auth/me: это проверка сессии при каждой загрузке страницы, и именно ей обновление нужно в первую очередь.
 */
function canRefreshAfter401(path: string): boolean {
  return !path.startsWith("/api/v1/auth/") || path === SESSION_CHECK_PATH;
}

function extractErrorDetail(body: unknown): string | null {
  // FastAPI отдаёт detail то строкой (бизнес-ошибки), то массивом объектов
  // Pydantic-валидации ({"loc", "msg", "type"}) — без этой развилки 422 на
  // форме регистрации показывал бы "[object Object]" вместо текста ошибки.
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((e) => (e && typeof e === "object" && "msg" in e ? String((e as { msg: unknown }).msg) : null))
      .filter((m): m is string => !!m);
    if (messages.length) return messages.join(", ");
  }
  return null;
}

function extractErrorCode(body: unknown): string | undefined {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "code" in detail) {
    return String((detail as { code: unknown }).code);
  }
  return undefined;
}

/** Ученик что-то решил: страница «Моя страница» забирает награды (components/game/GameLayer.tsx). */
export const ANSWER_EVENT = "axiom-answer";
const ANSWER_PATH = /^\/api\/v1\/(oge|practice|lessons|daily|mistakes|placement|trainer)\//;

function announceAnswer(path: string, method = "GET"): void {
  if (method !== "GET" && typeof window !== "undefined" && ANSWER_PATH.test(path)) window.dispatchEvent(new Event(ANSWER_EVENT));
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  _retriedAfterRefresh = false
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...CSRF_HEADERS,
    ...viewportHeader(options.method),
    ...(options.headers as Record<string, string> | undefined),
  };

  const res = await fetch(`${API_URL}${path}`, { ...options, headers, credentials: "include" });

  if (res.status === 401 && !_retriedAfterRefresh && canRefreshAfter401(path)) {
    if (await tryRefreshSession()) return apiFetch<T>(path, options, true);
  }

  if (!res.ok) {
    let detail = "Что-то пошло не так. Попробуйте ещё раз.";
    let code: string | undefined;
    try {
      const body = await res.json();
      detail = extractErrorDetail(body) ?? detail;
      code = extractErrorCode(body);
    } catch {
      // тело не JSON — оставляем сообщение по умолчанию
    }
    throw new ApiError(res.status, detail, code);
  }

  announceAnswer(path, options.method);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Скачать файл с сервера (выгрузки админки) с той же сессией: cookie + защитный заголовок, обновление по 401. */
export async function apiDownload(path: string, filename: string): Promise<void> {
  const get = () => fetch(`${API_URL}${path}`, { credentials: "include", headers: { ...CSRF_HEADERS } });
  let res = await get();
  if (res.status === 401 && (await tryRefreshSession())) res = await get();
  if (!res.ok) throw new ApiError(res.status, "Не удалось скачать файл");
  const url = URL.createObjectURL(await res.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  link.click();
  URL.revokeObjectURL(url);
}

export { API_URL, CSRF_HEADERS };
