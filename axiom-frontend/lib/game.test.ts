import { afterEach, describe, expect, it, vi } from "vitest";
import { calendarCells, lastDays, plural, refreshGame, resetGame, onNotices, type Game } from "./game";

const base = { today: "2026-12-17", days: { "2026-12-17": 200, "2026-12-16": 70, "2026-12-15": 5 }, active_days: ["2026-12-17", "2026-12-16", "2026-12-15"], frozen_days: ["2026-12-14"] };

afterEach(() => { vi.unstubAllGlobals(); resetGame(); });

describe("календарь", () => {
  it("12 недель с понедельника, будущее отдельно", () => {
    const cells = calendarCells(base);
    expect(cells).toHaveLength(84);
    expect(new Date(cells[0].day).getUTCDay()).toBe(1);
    const at = (d: string) => cells.find((c) => c.day === d)?.kind;
    expect(["2026-12-17", "2026-12-16", "2026-12-15", "2026-12-14", "2026-12-13", "2026-12-18"].map(at)).toEqual(["l3", "l2", "l1", "frozen", "empty", "future"]);
  });
  it("воскресенье — последний день столбца", () => {
    const cells = calendarCells({ ...base, today: "2026-12-20" });
    expect(cells[83].day).toBe("2026-12-20");
  });
  it("последние дни заканчиваются сегодня", () => expect(lastDays(base, 3).map((d) => d.coins)).toEqual([5, 70, 200]));
});

it("склонение", () => expect([1, 2, 5, 11, 21, 112].map((n) => plural(n, "коин", "коина", "коинов"))).toEqual(["коин", "коина", "коинов", "коинов", "коин", "коинов"]));

it("одновременные обновления сливаются в один повторный запрос, уведомления доходят", async () => {
  let release: (() => void)[] = [];
  const fetchMock = vi.fn(() => new Promise((resolve) => release.push(() => resolve({ ok: true, status: 200, json: async () => ({ notices: [{ type: "coins", coins: 8, label: "x" }] } as unknown as Game) }))));
  vi.stubGlobal("fetch", fetchMock);
  const got: number[] = [];
  const off = onNotices((n) => got.push(n[0].coins));
  const first = refreshGame();
  void refreshGame(); void refreshGame();
  expect(fetchMock).toHaveBeenCalledTimes(1);
  release.forEach((r) => r()); release = [];
  await first;
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  release.forEach((r) => r());
  await vi.waitFor(() => expect(got).toEqual([8, 8]));
  off();
});
