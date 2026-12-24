import { describe, expect, it } from "vitest";
import { retryItems, type OgeReviewItem, type OgeReviewStatus } from "./oge";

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
