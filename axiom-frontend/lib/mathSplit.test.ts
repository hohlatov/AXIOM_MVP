import { describe, expect, it } from "vitest";
import { normalizeTex, splitMath } from "./mathSplit";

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

  it("LaTeX-разделители банка ОГЭ: \\(...\\) — строчная, \\[...\\] — блочная", () => {
    const parts = splitMath("Решите \\(4x + 7 = 0\\). Ответ: \\[x = -\\frac{7}{4}\\]");
    expect(parts.map((p) => [p.math, p.display, p.text])).toEqual([
      [false, false, "Решите "],
      [true, false, "4x + 7 = 0"],
      [false, false, ". Ответ: "],
      [true, true, "x = -\\frac{7}{4}"],
    ]);
  });

  it("смешанные разделители в одном тексте и многострочная формула в \\[...\\]", () => {
    const parts = splitMath("$$a$$ и \\(b\\) и $c$ и \\[d\ne\\]");
    expect(parts.filter((p) => p.math).map((p) => p.text)).toEqual(["a", "b", "c", "d\ne"]);
  });

  it("незакрытый \\( остаётся текстом", () => {
    expect(splitMath("скобка \\(x + 1 без конца").some((p) => p.math)).toBe(false);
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

describe("normalizeTex — двойная косая из ответа модели", () => {
  it("пример из ассистента: \\\\frac рисовался как «frac23» с переносами строк", () => {
    expect(normalizeTex("\\\\frac{2}{3}\\cdot\\\\frac{4}{5}=\\\\frac{8}{15}")).toBe("\\frac{2}{3}\\cdot\\frac{4}{5}=\\frac{8}{15}");
  });

  it("splitMath нормализует только формулы, текст вокруг не меняется", () => {
    const parts = splitMath("Умножим: $\\\\dfrac{2}{3}\\\\cdot 3$, путь C:\\\\frac");
    expect(parts[1]).toMatchObject({ math: true, text: "\\dfrac{2}{3}\\cdot 3" });
    expect(parts[2]).toMatchObject({ math: false, text: ", путь C:\\\\frac" });
  });

  it("правильная запись не меняется", () => {
    const tex = "\\frac{7}{4}+\\sqrt{2}\\le\\left(x\\right)";
    expect(normalizeTex(tex)).toBe(tex);
  });

  it("настоящий перенос строки \\\\ и неизвестные команды не трогаем", () => {
    expect(normalizeTex("x=1 \\\\ y=2")).toBe("x=1 \\\\ y=2");
    expect(normalizeTex("a\\\\b")).toBe("a\\\\b");
    expect(normalizeTex("\\\\lefty")).toBe("\\\\lefty");   // не команда left: дальше буква
  });
});
