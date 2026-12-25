import { describe, expect, it } from "vitest";
import { applyAnswer, closePoint, hasSimilar, noPointNote, retryActions, retryItems, type OgeReviewItem, type OgeReviewStatus, type OgeVariant } from "./oge";

const item = (number: number, status: OgeReviewStatus) => ({ status, task: { number }, retryable: true }) as OgeReviewItem;

describe("retryItems: что предлагаем перерешать после варианта", () => {
  it("берёт неверные и пропущенные задания 1–19, верные не берёт", () => {
    const todo = retryItems([item(1, "correct"), item(2, "wrong"), item(19, "skipped")]);
    expect(todo.map((i) => i.task.number)).toEqual([2, 19]);
  });

  it("снятое с выдачи задание не предлагает", () => {
    expect(retryItems([{ ...item(9, "wrong"), retryable: false }])).toEqual([]);
  });

  it("часть 2 не берёт: развёрнутое решение перерешивается в тренировке по номерам", () => {
    expect(retryItems([item(20, "wrong"), item(23, "partial"), item(25, "ungraded")])).toEqual([]);
  });
});

describe("балл в варианте — только за самостоятельный ответ", () => {
  const variant = { solved: [12], points: 1, no_point: {} } as unknown as OgeVariant;

  it("прибавляет балл один раз и только по решению сервера", () => {
    const once = applyAnswer(variant, 9, { counted: true, no_point: null });
    expect([once.solved, once.points]).toEqual([[9, 12], 2]);
    expect(applyAnswer(once, 9, { counted: true, no_point: null })).toBe(once);
    const late = applyAnswer(variant, 9, { counted: false, no_point: "solution" });   // верный, но после просмотра
    expect([late.points, late.no_point]).toEqual([1, { "9": "solution" }]);
  });

  it("просмотр решения не отнимает полученный балл", () => {
    expect(closePoint(variant, 12, "solution")).toBe(variant);
    expect(closePoint(variant, 7, "choice").no_point).toEqual({ "7": "choice" });
  });

  it("ошибка, после которой балл ещё можно получить, счёт и пометки не меняет", () => {
    expect(applyAnswer(variant, 9, { counted: false, no_point: null })).toBe(variant);
  });

  it("неверный первый выбор, а потом просмотр: причина та же, что у сервера", () => {
    const chosen = closePoint(variant, 7, "choice");
    expect(closePoint(chosen, 7, "solution").no_point).toEqual({ "7": "solution" });
    expect(closePoint(chosen, 7, "choice")).toBe(chosen);
  });

  it("подпись называет причину", () => {
    expect(noPointNote("solution", true)).toBe("Верно, но без балла: решение уже открыто.");
    expect(noPointNote("choice", false)).toBe("Без балла: засчитывается первый выбор.");
    expect(noPointNote(null, true)).toBeNull();
  });
});

describe("повтор после ошибки: похожее задание вместо того же", () => {
  it("похожие есть у 6–19, у блока 1–5 и части 2 их нет", () => {
    const similar = (number: number, context_key: string | null = null) => hasSimilar({ number, context_key });
    expect([similar(6), similar(19)]).toEqual([true, true]);
    expect([similar(5, "печи"), similar(5), similar(20)]).toEqual([false, false, false]);
  });

  it("до решения можно исправить ответ, после — только похожее", () => {
    expect(retryActions({ similar: true, choice: false, solutionShown: false })).toEqual({ similar: true, same: "Исправить ответ" });
    expect(retryActions({ similar: true, choice: false, solutionShown: true })).toEqual({ similar: true, same: null });
  });

  it("в заданиях с выбором то же задание не даём: это перебор", () => {
    expect(retryActions({ similar: true, choice: true, solutionShown: false }).same).toBeNull();
  });

  it("похожее не загрузилось: можно повторить попытку или решить то же", () => {
    expect(retryActions({ similar: true, failed: true, choice: true, solutionShown: true })).toEqual({ similar: true, same: "Ещё раз" });
  });

  it("без похожих (идущий вариант, 1–5) всё как раньше", () => {
    for (const solutionShown of [false, true]) {
      expect(retryActions({ similar: false, choice: true, solutionShown })).toEqual({ similar: false, same: "Ещё раз" });
    }
  });
});
