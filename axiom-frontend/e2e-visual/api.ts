import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import type { Page } from "@playwright/test";

/** Записанные ответы сервера: один файл на экран. Одинаковые данные при каждом прогоне и в каждой концепции. */
type Reply = { status: number; type: string; body: string };
type Tape = { now: string; replies: Record<string, Reply[]> };

const API = /\/api\/v1\//;
const file = (screen: string) => join(__dirname, "data", `${screen}.json`);
const keyOf = (method: string, url: string) => {
  const u = new URL(url);
  return `${method} ${u.pathname}${u.search}`;
};
const isEvent = (url: string) => new URL(url).pathname === "/api/v1/events"; // аналитика на вид страницы не влияет

/** Запись: страница работает с настоящим сервером, ответы складываются в файл. Возвращает функцию сохранения. */
export function record(page: Page, screen: string, signedIn: boolean): () => Promise<void> {
  const replies: Tape["replies"] = {};
  const pending: Promise<void>[] = [];
  page.on("response", (res) => {
    const method = res.request().method();
    if (!API.test(res.url()) || method === "OPTIONS" || isEvent(res.url())) return;
    const reply: Reply = { status: res.status(), type: res.headers()["content-type"] ?? "", body: "" };
    (replies[keyOf(method, res.url())] ??= []).push(reply);
    if (res.status() !== 204) pending.push(res.text().then((text) => { reply.body = text; }));
  });
  return async () => {
    await Promise.all(pending);
    // Страница прячет блок, если его запрос упал: такой неполный экран не должен стать эталоном. Без входа 401 – норма
    const failed = Object.entries(replies).flatMap(([key, list]) =>
      list.filter((r) => r.status >= 400 && (signedIn || r.status !== 401)).map((r) => `${r.status} ${key}`));
    if (failed.length) throw new Error(`Экран «${screen}» не записан, ошибки сервера: ${failed.join(", ")}`);
    // Полдень по Москве: приветствие на главной зависит от часа
    const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Moscow" }); // ГГГГ-ММ-ДД
    const now = `${today}T12:00:00+03:00`;
    writeFileSync(file(screen), `${JSON.stringify({ now, replies } satisfies Tape, null, 1)}\n`);
  };
}

/** Оформление ученика в ответах сервера. В записи – значения по умолчанию нынешнего вида, у концепции они свои (FLOW_LOOK в lib/look.ts). */
export type TapeLook = { accent: string; page_wallpaper: string; [slot: string]: string };
const conceptLook: TapeLook | undefined = process.env.VISUAL_CONCEPT ? { accent: "accent.flow", page_wallpaper: "wall.none" } : undefined;
const wear = (body: string, look: TapeLook | undefined) => (look ? body.replace(/"look":(\{[^}]*\})/g, (_, old: string) => `"look":${JSON.stringify({ ...JSON.parse(old), ...look })}`) : body);

/** Воспроизведение: сервер не нужен. Возвращает список запросов, которых нет в записи: он должен остаться пустым. */
export async function replay(page: Page, screen: string, look = conceptLook): Promise<string[]> {
  if (!existsSync(file(screen))) throw new Error(`Нет записи экрана «${screen}»: см. e2e-visual/README.md`);
  const tape = JSON.parse(readFileSync(file(screen), "utf8")) as Tape;
  const used: Record<string, number> = {};
  const unknown: string[] = [];
  await page.clock.setFixedTime(new Date(tape.now));
  await page.route(API, async (route) => {
    const req = route.request();
    const headers = {
      "access-control-allow-origin": (await req.headerValue("origin")) ?? "*",
      "access-control-allow-credentials": "true",
      "access-control-allow-headers": "content-type,x-requested-with,idempotency-key",
      "access-control-allow-methods": "GET,POST,PUT,PATCH,DELETE",
    };
    if (req.method() === "OPTIONS" || isEvent(req.url())) return route.fulfill({ status: 204, headers });
    const key = keyOf(req.method(), req.url());
    const list = tape.replies[key];
    if (!list) {
      unknown.push(key);
      return route.fulfill({ status: 500, headers, body: "{}" });
    }
    const n = used[key] ?? 0;
    used[key] = n + 1;
    const reply = list[Math.min(n, list.length - 1)]; // повторный запрос сверх записи получает последний ответ
    return route.fulfill({ status: reply.status, headers: { ...headers, "content-type": reply.type }, body: wear(reply.body, look) });
  });
  return unknown;
}
