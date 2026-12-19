import { describe, expect, it } from "vitest";
import type { PracticeTask } from "./practice";
import { afterTask, blockDone, lessonSteps, type TopicLesson } from "./topicLessons";

const t = (id: string) => ({ id }) as PracticeTask;
const lesson: TopicLesson = {
  id: "1", lesson_id: "6-1", number: 6, title: "", goal: "", minutes: 22, part2: false,
  opening: { situation: "", question: "", answer: "", bridge: "" }, intro: [], sample: null, warmup: [t("w")],
  stages: [{
    skill_id: "s", title: "Сложение", rule: { title: "", steps: [], rule: "", example: [], example_label: "" }, rule_task: null,
    worked: { statement: "", options: [], graph_spec: null, diagram: null, steps: [], answer: "" },
    blocks: [{ level: "basic", title: "Тренировка", advance_after: 2, tasks: [t("a"), t("b"), t("c")] },
      { level: "harder", title: "Задачи посложнее", advance_after: 2, tasks: [t("d")] }],
  }],
  final: [t("f")], summary: [], mistake: "", position: { step: 0, index: 0, results: [] },
};

describe("ход урока", () => {
  it("идёт от вступления к итогу", () => {
    expect(lessonSteps(lesson).map((s) => (s.type === "tasks" ? s.kind : s.type)))
      .toEqual(["opening", "intro", "warmup", "rule", "basic", "worked", "harder", "final", "summary"]);
  });

  it("пропускает пустые части и показывает образец во второй части", () => {
    const part2 = {
      ...lesson, warmup: [], final: [], sample: { statement: "", solution: [], answer: "" },
      stages: [{ ...lesson.stages[0], rule: null, worked: null, blocks: [{ ...lesson.stages[0].blocks[0], tasks: [] }, lesson.stages[0].blocks[1]] }],
    };
    expect(lessonSteps(part2).map((s) => (s.type === "tasks" ? s.kind : s.type))).toEqual(["opening", "intro", "sample", "harder", "summary"]);
  });
});

describe("тренировочный блок", () => {
  const block = { tasks: [1, 2, 3], advance: 2 };

  it("заканчивается после двух верных подряд", () => {
    expect(blockDone(block, [true])).toBe(false);
    expect(blockDone(block, [true, true])).toBe(true);
    expect(blockDone(block, [true, false])).toBe(false);
  });

  it("или когда задания кончились; разминка и итог — только так", () => {
    expect(blockDone(block, [false, false, false])).toBe(true);
    expect(blockDone({ ...block, advance: null }, [true, true])).toBe(false);
  });

  it("ведёт к следующему заданию, потом к следующему шагу", () => {
    const next = afterTask(block, { step: 4, index: 0, results: [] }, true);
    expect(next).toEqual({ step: 4, index: 1, results: [true] });
    expect(afterTask(block, next, true)).toEqual({ step: 5, index: 0, results: [] });
  });
});
