import katex from "katex";
import { describe, expect, it } from "vitest";
import { normalizeTex, splitMath } from "./mathSplit";

// Разбор текста на обычные куски и формулы $...$ / $$...$$ (components/MathText.tsx). Обычный текст React экранирует
// сам, а в KaTeX уходят только куски формул — поэтому граница между ними должна быть точной.

describe("splitMath", () => {
  it("текст без формул — один обычный кусок", () => {
    expect(splitMath("Просто текст")).toEqual([{ math: false, display: false, text: "Просто текст" }]);
  });

  it("формулы внутри фразы остаются в строке, какими бы знаками они ни были записаны", () => {
    const parts = splitMath("Решим $x+2=5$ и $$x^2$$ готово");
    expect(parts.map((p) => [p.math, p.display, p.text])).toEqual([
      [false, false, "Решим "],
      [true, false, "x+2=5"],
      [false, false, " и "],
      [true, false, "\\displaystyle x^2"],
      [false, false, " готово"],
    ]);
  });

  it("знак сразу после $$…$$ внутри фразы держится формулы", () => {
    expect(splitMath("Вычислите: $$\\frac{9}{10}-\\frac{1}{5}$$.")).toEqual([
      { math: false, display: false, text: "Вычислите: " },
      { math: true, display: false, text: "\\displaystyle \\frac{9}{10}-\\frac{1}{5}\\text{.}" },
    ]);
    expect(splitMath("(число $$a$$), $$b$$ : 2").map((p) => p.text)).toEqual(
      ["(число ", "\\displaystyle a\\text{),}", " ", "\\displaystyle b", " : 2"]);
  });

  it("$$…$$ одна в своей строке — отдельная формула, соседние строки ей не мешают", () => {
    expect(splitMath("Дано:\n $$d=2r$$ \nНайди r")).toEqual([
      { math: false, display: false, text: "Дано:\n " },
      { math: true, display: true, text: "d=2r" },
      { math: false, display: false, text: " \nНайди r" },
    ]);
    expect(splitMath("$$d=2r.$$")).toEqual([{ math: true, display: true, text: "d=2r." }]);
  });

  it("знак препинания после отдельной формулы входит в неё", () => {
    expect(splitMath("$$x=1$$,\n\\[y=2\\] .")).toEqual([
      { math: true, display: true, text: "x=1\\text{,}" },
      { math: false, display: false, text: "\n" },
      { math: true, display: true, text: "y=2\\text{.}" },
    ]);
  });

  it("после законченной фразы $$…$$ — отдельный шаг, как в примерах уроков; номер шага фразой не считается", () => {
    const lesson = splitMath("Сложим два угла. $$ 40+50=90. $$ Остаток приходится на третий.");
    expect(lesson[1]).toEqual({ math: true, display: true, text: "40+50=90." });
    expect(splitMath("Радиус вдвое меньше. $$r=7$$")[1].display).toBe(true);
    expect(splitMath("2. $$a=b$$.")[1].display).toBe(false);
    expect(splitMath("Округлим. $$R$$ — радиус")[1].display).toBe(false);
  });

  it("запись, которую KaTeX рисует только отдельной строкой, остаётся отдельной и внутри фразы", () => {
    for (const tex of ["\\begin{align}a&=1\\\\b&=2\\end{align}", "\\begin{gather*}a\\end{gather*}", "a=1 \\tag{1}"]) {
      const formula = splitMath("Итак $$" + tex + "$$ верно")[1];
      expect(formula).toEqual({ math: true, display: true, text: tex });
      expect(() => katex.renderToString(formula.text, { displayMode: formula.display })).not.toThrow();
    }
  });

  it("знак не приклеивается, если в формуле он потерялся бы", () => {
    expect(splitMath("Это $$20%$$.").map((p) => p.text)).toEqual(["Это ", "\\displaystyle 20%", "."]);
    expect(splitMath("Это $$a_$$.").map((p) => p.text)).toEqual(["Это ", "\\displaystyle a_", "."]);
    expect(splitMath("Это $$20\\%$$.").map((p) => p.text)).toEqual(["Это ", "\\displaystyle 20\\%\\text{.}"]);
  });

  it("две формулы в одной строке — фраза, а не две отдельные", () => {
    expect(splitMath("$$a$$, $$b$$").map((p) => p.display)).toEqual([false, false, false]);
  });

  it("одиночный «$» (цена) остаётся текстом, а не открывает формулу", () => {
    const parts = splitMath("цена $5 рублей");
    expect(parts).toEqual([{ math: false, display: false, text: "цена $5 рублей" }]);
  });

  it("строчная формула не переходит через перенос строки", () => {
    expect(splitMath("$a\nb$").some((p) => p.math)).toBe(false);
  });

  it("LaTeX-разделители банка ОГЭ: \\(...\\) — строчная, \\[...\\] — по тому же правилу, что $$...$$", () => {
    const parts = splitMath("Решите \\(4x + 7 = 0\\). Ответ:\n\\[x = -\\frac{7}{4}\\]");
    expect(parts.map((p) => [p.math, p.display, p.text])).toEqual([
      [false, false, "Решите "],
      [true, false, "4x + 7 = 0"],
      [false, false, ". Ответ:\n"],
      [true, true, "x = -\\frac{7}{4}"],
    ]);
  });

  it("смешанные разделители в одном тексте и многострочная формула в \\[...\\]", () => {
    const parts = splitMath("$$a$$ и \\(b\\) и $c$ и \\[d\ne\\]");
    expect(parts.filter((p) => p.math).map((p) => p.text)).toEqual(["\\displaystyle a", "b", "c", "\\displaystyle d\ne"]);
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
