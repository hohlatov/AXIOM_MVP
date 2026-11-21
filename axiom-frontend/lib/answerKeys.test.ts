import { describe, expect, it } from "vitest";
import { insertAtCursor, needsIntervalKeys, SYMBOLS } from "./answerKeys";

describe("needsIntervalKeys — кнопки ∞ и ∪ там, где ответ записывается промежутком", () => {
  it("неравенства и №13", () => {
    expect(needsIntervalKeys("Решите неравенство $x^2-4x-32>0$.")).toBe(true);
    expect(needsIntervalKeys("Решите систему неравенств")).toBe(true);
    expect(needsIntervalKeys("Укажите промежуток, которому принадлежит число")).toBe(true);
    expect(needsIntervalKeys("Какое из чисел?", 13)).toBe(true);
  });
  it("карточка с ответом-промежутком или набором чисел — даже без слова «неравенство» в условии", () => {
    expect(needsIntervalKeys("Обе части умножили на $(-1)$. Запиши решение.", null, "interval")).toBe(true);
    expect(needsIntervalKeys("Найди корни.", null, "number_set")).toBe(true);
    expect(needsIntervalKeys("Найди значение.", null, "number")).toBe(false);
  });
  it("обычные задания — без лишних кнопок", () => {
    expect(needsIntervalKeys("Решите уравнение $3x^2-10x+3=0$.")).toBe(false);
    expect(needsIntervalKeys("Найдите значение выражения", 6)).toBe(false);
  });
});

describe("кнопка «Знаки» у поля ответа", () => {
  it("знак встаёт туда, где курсор, и заменяет выделение", () => {
    expect(insertAtCursor("(; 3)", 1, 1, "-∞")).toEqual({ value: "(-∞; 3)", caret: 3 });
    expect(insertAtCursor("x 5", 2, 2, "≥")).toEqual({ value: "x ≥5", caret: 3 });
    expect(insertAtCursor("abc", 0, 3, "+∞")).toEqual({ value: "+∞", caret: 2 });
  });
  it("только знаки, которые понимает проверка ответа", () => {
    const shown = SYMBOLS.map((s) => s.show);
    expect(shown).toEqual(expect.arrayContaining(["−∞", "+∞", "∪", ";", "(", ")", "[", "]", "≤", "≥"]));
    expect(shown).not.toContain("√");
    expect(SYMBOLS.find((s) => s.show === "−∞")?.insert).toBe("-∞");    // обычный минус: его ждёт проверка
  });
});
