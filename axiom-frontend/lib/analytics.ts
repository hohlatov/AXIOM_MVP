import { API_URL, CSRF_HEADERS } from "./api";

/**
 * Минимальная событийная аналитика — P0, см. docs/product/analytics-spec.md.
 * Одна функция track(), никакого стороннего SDK: события пишутся в нашу же
 * таблицу Postgres через POST /api/v1/events. Аналитика не должна ронять
 * продукт — все ошибки (сеть, localStorage) молча проглатываются.
 */

const ANONYMOUS_ID_KEY = "axiom_anonymous_id";

function getAnonymousId(): string {
  if (typeof window === "undefined") return "server";
  try {
    let id = localStorage.getItem(ANONYMOUS_ID_KEY);
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem(ANONYMOUS_ID_KEY, id);
    }
    return id;
  } catch {
    return "unknown";
  }
}

export function track(eventName: string, properties: Record<string, unknown> = {}): void {
  if (typeof window === "undefined") return;

  try {
    // Сессия (если есть) уходит в cookie; без неё событие останется анонимным
    const headers: Record<string, string> = { "Content-Type": "application/json", ...CSRF_HEADERS };

    const body = JSON.stringify({
      event_name: eventName,
      anonymous_id: getAnonymousId(),
      properties,
      page: window.location.pathname,
      occurred_at: new Date().toISOString(),
    });

    // keepalive — событие успевает уйти, даже если пользователь тут же
    // переходит на другую страницу (важно для diagnostic_abandoned/logout).
    fetch(`${API_URL}/api/v1/events`, { method: "POST", headers, body, keepalive: true, credentials: "include" }).catch(() => {
      // сеть недоступна/сервер не ответил — аналитика не должна ронять продукт
    });
  } catch {
    // например, localStorage недоступен (приватный режим и т.п.)
  }
}
