import { beforeEach, describe, expect, it, vi } from "vitest";

const apiFetch = vi.fn();
vi.mock("@/lib/api", () => ({ apiFetch: (...a: unknown[]) => apiFetch(...a) }));

async function load() {
  vi.resetModules();
  return import("./part2Preload");
}

beforeEach(() => {
  apiFetch.mockReset();
  apiFetch.mockImplementation((path: string) => Promise.resolve({ path }));
  vi.stubGlobal("window", { requestIdleCallback: (cb: () => void) => cb() });
});

describe("предзагрузка редактора части 2 (E2)", () => {
  it("после первого ответа, в простое, один раз на вариант: модуль и сохранённые решения", async () => {
    const m = await load();
    const show = vi.fn();
    m.onAnswerShown(["t20", "t21"], show);
    m.onAnswerShown(["t20", "t21"], show);
    expect(show).toHaveBeenCalledTimes(1);
    expect(apiFetch.mock.calls.map((c) => c[0])).toEqual(["/api/v1/oge/tasks/t20/submission", "/api/v1/oge/tasks/t21/submission"]);
    m.onAnswerShown(["n20"], show);                           // новый вариант — свои задания
    expect(show).toHaveBeenCalledTimes(2);
  });

  it("без requestIdleCallback (Safari) — через секунду", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("window", {});
    const m = await load();
    const show = vi.fn();
    m.onAnswerShown(["t20"], show);
    expect(show).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1000);
    expect(show).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it("заранее запрошенное решение карточка забирает один раз, дальше запрашивает сама", async () => {
    const m = await load();
    m.onAnswerShown(["t20"], () => {});
    await expect(m.takeSubmission("t20")).resolves.toEqual({ path: "/api/v1/oge/tasks/t20/submission" });
    expect(m.takeSubmission("t20")).toBeUndefined();
    expect(m.takeSubmission("t99")).toBeUndefined();
  });

  it("неудачный запрос решения не остаётся в запасе", async () => {
    apiFetch.mockImplementation(() => Promise.reject(new Error("offline")));
    const m = await load();
    m.onAnswerShown(["t20"], () => {});
    await new Promise((r) => setTimeout(r, 0));
    expect(m.takeSubmission("t20")).toBeUndefined();
  });
});
