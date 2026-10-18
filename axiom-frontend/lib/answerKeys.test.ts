import { describe, expect, it } from "vitest";
import { needsIntervalKeys } from "./answerKeys";

describe("needsIntervalKeys — кнопки ∞ и ∪ там, где ответ записывается промежутком", () => {
  it("неравенства и №13", () => {
    expect(needsIntervalKeys("Решите неравенство $x^2-4x-32>0$.")).toBe(true);
    expect(needsIntervalKeys("Решите систему неравенств")).toBe(true);
    expect(needsIntervalKeys("Укажите промежуток, которому принадлежит число")).toBe(true);
    expect(needsIntervalKeys("Какое из чисел?", 13)).toBe(true);
  });
  it("обычные задания — без лишних кнопок", () => {
    expect(needsIntervalKeys("Решите уравнение $3x^2-10x+3=0$.")).toBe(false);
    expect(needsIntervalKeys("Найдите значение выражения", 6)).toBe(false);
  });
});
