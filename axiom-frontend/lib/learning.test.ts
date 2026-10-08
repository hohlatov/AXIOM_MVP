import { describe, expect, it } from "vitest";
import { lessonHref } from "./learning";

describe("lessonHref", () => {
  it("ссылка на занятие кодирует тему и по умолчанию не добавляет режим", () => {
    expect(lessonHref("Проценты")).toBe("/lesson?topic=%D0%9F%D1%80%D0%BE%D1%86%D0%B5%D0%BD%D1%82%D1%8B");
  });

  it("режим повторения добавляется параметром", () => {
    expect(lessonHref("Уравнения", "review")).toContain("mode=review");
    expect(lessonHref("Уравнения", "lesson")).not.toContain("mode=");
  });

  it("тема со служебными символами не может подмешать чужие параметры в адрес", () => {
    const url = new URL(lessonHref("a&mode=review#x"), "http://localhost");
    expect(url.searchParams.get("topic")).toBe("a&mode=review#x");
    expect(url.searchParams.get("mode")).toBeNull();
  });
});
