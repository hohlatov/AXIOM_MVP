import { describe, expect, it, vi } from "vitest";

// Метки каналов привлечения (utm) — основа отчёта «какой канал приводит учеников». Ломается тихо, поэтому проверяем:
// метки берутся из адреса, запоминаются только при первом визите, уходят в landing_viewed и в регистрацию.

type Sent = { event_name: string; properties: Record<string, unknown> };

function installBrowser(search: string, referrer = "") {
  const store = new Map<string, string>();
  vi.stubGlobal("window", { location: { search, pathname: "/" } });
  vi.stubGlobal("document", { referrer, cookie: "" });
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
  });
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
    sent.push(JSON.parse(String(init.body)));
    return new Response(null, { status: 202 });
  }));
  return { sent, store };
}

async function load() {
  vi.resetModules();
  return import("./analytics");
}

describe("utm-метки и landing_viewed", () => {
  it("берёт метки из адреса и отправляет их в landing_viewed вместе с доменом referrer", async () => {
    const { sent } = installBrowser("?utm_source=tg&utm_medium=post&utm_campaign=oge&x=1", "https://t.me/danirmath");
    const { trackLanding } = await load();
    trackLanding();
    expect(sent).toHaveLength(1);
    expect(sent[0].event_name).toBe("landing_viewed");
    expect(sent[0].properties).toEqual({ utm_source: "tg", utm_medium: "post", utm_campaign: "oge", referrer: "t.me" });
  });

  it("помнит только первый визит: второй переход с другими метками их не перезаписывает", async () => {
    const { store } = installBrowser("?utm_source=tg");
    const a = await load();
    a.trackLanding();
    vi.stubGlobal("window", { location: { search: "?utm_source=vk", pathname: "/" } });
    a.trackLanding();
    expect(JSON.parse(store.get("axiom_utm")!)).toEqual({ utm_source: "tg" });
    expect(a.getUtm()).toEqual({ utm_source: "tg" });
  });

  it("без меток и с битым referrer событие всё равно уходит", async () => {
    const { sent } = installBrowser("", "not a url");
    const { trackLanding } = await load();
    trackLanding();
    expect(sent[0].properties).toEqual({ referrer: null });
  });

  it("обрезает слишком длинные значения меток", async () => {
    installBrowser(`?utm_source=${"a".repeat(200)}`);
    const { trackLanding, getUtm } = await load();
    trackLanding();
    expect(getUtm().utm_source).toHaveLength(64);
  });

  it("если localStorage недоступен, getUtm возвращает пустой объект", async () => {
    installBrowser("");
    vi.stubGlobal("localStorage", { getItem: () => { throw new Error("приватный режим"); } });
    const { getUtm } = await load();
    expect(getUtm()).toEqual({});
  });
});
