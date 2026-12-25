import { afterEach, describe, expect, it, vi } from "vitest";
import { browserTimezone, mistakeLabel, pluralSessions, pluralWeeks } from "./progress";

describe("русские числительные", () => {
  it.each([
    [0, "0 недель"], [1, "1 неделя"], [2, "2 недели"], [3, "3 недели"], [4, "4 недели"], [5, "5 недель"],
    [10, "10 недель"], [11, "11 недель"], [12, "12 недель"], [13, "13 недель"], [14, "14 недель"],
    [15, "15 недель"], [20, "20 недель"], [21, "21 неделя"], [22, "22 недели"], [25, "25 недель"],
    [101, "101 неделя"], [111, "111 недель"], [112, "112 недель"], [121, "121 неделя"],
  ])("pluralWeeks(%i) = %s", (n, expected) => {
    expect(pluralWeeks(n)).toBe(expected);
  });

  it.each([
    [1, "1 сессия"], [2, "2 сессии"], [4, "4 сессии"], [5, "5 сессий"], [11, "11 сессий"],
    [12, "12 сессий"], [21, "21 сессия"], [22, "22 сессии"], [100, "100 сессий"], [111, "111 сессий"],
  ])("pluralSessions(%i) = %s", (n, expected) => {
    expect(pluralSessions(n)).toBe(expected);
  });
});

describe("browserTimezone", () => {
  afterEach(() => vi.restoreAllMocks());

  it("возвращает пояс браузера", () => {
    expect(browserTimezone()).toEqual(expect.stringMatching(/\S/));
  });

  it("если Intl недоступен или пояс пустой — null, а не падение", () => {
    vi.spyOn(Intl, "DateTimeFormat").mockImplementation(() => {
      throw new Error("no Intl");
    });
    expect(browserTimezone()).toBeNull();
  });
});

describe("mistakeLabel: название ошибки в журнале", () => {
  it("у заданий ОГЭ – номер и подтема", () => {
    expect(mistakeLabel({ topic: "Алгебраические выражения", oge_number: 6, subtopic: "Действия с десятичными дробями" }))
      .toBe("№6 · Действия с десятичными дробями");
  });

  it("у остальных – тема, как раньше", () => {
    expect(mistakeLabel({ topic: "Уравнения", oge_number: null, subtopic: null })).toBe("Уравнения");
    expect(mistakeLabel({ topic: "Уравнения" })).toBe("Уравнения");
  });
});
