import { describe, expect, it } from "vitest";
import { blitzSummary, hintSteps } from "./practice";

describe("hintSteps", () => {
  it("берёт шаги из урока и склеивает действие с пояснением", () => {
    const lesson = { title: "", rule: "", example: [], example_label: "",
      steps: [{ action: "Сложи числители.", detail: "Знаменатель оставь." }, { action: "Сократи.", detail: "" }] };
    expect(hintSteps("не важно", lesson)).toEqual(["Сложи числители. Знаменатель оставь.", "Сократи."]);
  });

  it("без урока делит текст «1. … 2. …» на шаги без номеров", () => {
    expect(hintSteps("1. Найди числа.\n\n2. Посчитай деления.\n\n", null)).toEqual(["Найди числа.", "Посчитай деления."]);
  });

  it("пустая подсказка — нет шагов", () => {
    expect(hintSteps("", null)).toEqual([]);
  });
});

describe("blitzSummary", () => {
  it("хвалит за всё верно и мягко говорит про ошибки", () => {
    expect(blitzSummary(5, 5)).toMatch(/^Всё верно/);
    expect(blitzSummary(3, 5)).toMatch(/^Хорошее начало/);
    expect(blitzSummary(1, 5)).toMatch(/^Начнём с основ/);
  });
});
