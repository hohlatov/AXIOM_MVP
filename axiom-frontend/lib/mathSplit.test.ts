import { describe, expect, it } from "vitest";
import { splitMath } from "./mathSplit";

// Разбор текста на обычные куски и формулы $...$ / $$...$$ (components/MathText.tsx). Обычный текст React экранирует
// сам, а в KaTeX уходят только куски формул — поэтому граница между ними должна быть точной.

describe("splitMath", () => {
  it("текст без формул — один обычный кусок", () => {
    expect(splitMath("Просто текст")).toEqual([{ math: false, display: false, text: "Просто текст" }]);
  });

  it("строчные и блочные формулы отделяются от текста", () => {
    const parts = splitMath("Решим $x+2=5$ и $$x^2$$ готово");
    expect(parts.map((p) => [p.math, p.display, p.text])).toEqual([
      [false, false, "Решим "],
      [true, false, "x+2=5"],
      [false, false, " и "],
      [true, true, "x^2"],
      [false, false, " готово"],
    ]);
  });

  it("одиночный «$» (цена) остаётся текстом, а не открывает формулу", () => {
    const parts = splitMath("цена $5 рублей");
    expect(parts).toEqual([{ math: false, display: false, text: "цена $5 рублей" }]);
  });

  it("строчная формула не переходит через перенос строки", () => {
    expect(splitMath("$a\nb$").some((p) => p.math)).toBe(false);
  });

  it("пустой ввод — пустой результат", () => {
    expect(splitMath("")).toEqual([]);
  });

  it("HTML в обычном тексте не трогается: его экранирует React, а не этот разбор", () => {
    const parts = splitMath("<script>alert(1)</script> $x$");
    expect(parts[0]).toEqual({ math: false, display: false, text: "<script>alert(1)</script> " });
    expect(parts[1]).toMatchObject({ math: true, text: "x" });
  });

  it("пробелы вокруг содержимого формулы обрезаются", () => {
    expect(splitMath("$ x + 1 $")[0]).toMatchObject({ math: true, text: "x + 1" });
  });
});
