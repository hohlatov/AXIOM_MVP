import { describe, expect, it } from "vitest";
import { compileExpr } from "./safeExpr";

// Выражения графиков приходят от модели через внешний сервис — недоверенный ввод (components/VisualSpec.tsx).
// Главное свойство: ничего, кроме арифметики по фиксированной грамматике, не исполняется.

const at = (expr: string, x: number) => compileExpr(expr)?.(x) ?? null;

describe("compileExpr: арифметика", () => {
  it.each([
    ["x**2-4", 3, 5],
    ["2+3*x", 2, 8],
    ["2**3**2", 0, 512], // степень правоассоциативна
    ["-x**2", 3, -9], // унарный минус слабее степени
    ["x^2", 4, 16],
    ["abs(x)+sqrt(16)", -3, 7],
    ["(x+1)/(x-1)", 3, 2],
    ["  x * 2  ", 5, 10],
    ["2*pi", 0, 2 * Math.PI],
  ])("%s при x=%d даёт %d", (expr, x, expected) => {
    expect(at(expr, x)).toBeCloseTo(expected as number);
  });

  it("деление на ноль даёт Infinity/NaN, а не исключение: рисовальщик пропустит такую точку", () => {
    expect(at("1/x", 0)).toBe(Infinity);
  });
});

describe("compileExpr: всё лишнее отвергается", () => {
  it.each([
    "constructor", "process.exit()", "x;alert(1)", "__proto__", "this", "globalThis", "alert(1)",
    "x.constructor", "x['a']", "`x`", "x=1", "sin x", "2x", "", "(", ")", "x**", "1+", "eval('1')",
    "Math.PI", "x,y", "x ? 1 : 2", "function(){}", "()=>1", "import('x')", "x\nx",
  ])("%j → null", (evil) => {
    expect(compileExpr(evil)).toBeNull();
  });

  it("слишком длинное выражение и слишком глубокая вложенность", () => {
    expect(compileExpr("1+".repeat(150) + "1")).toBeNull();
    expect(compileExpr("(".repeat(60) + "x" + ")".repeat(60))).toBeNull();
  });

  it("не строка — null, а не падение", () => {
    expect(compileExpr(null)).toBeNull();
    expect(compileExpr(5)).toBeNull();
    expect(compileExpr({ toString: () => "x" })).toBeNull();
    expect(compileExpr(undefined)).toBeNull();
  });
});
