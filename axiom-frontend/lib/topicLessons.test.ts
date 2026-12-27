import { afterEach, describe, expect, it, vi } from "vitest";
import type { PracticeTask } from "./practice";
import { afterTask, blockDone, lessonSteps, positionSaved, savePosition, type TopicLesson } from "./topicLessons";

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

describe("сохранение места в уроке", () => {
  const at = { step: 2, index: 0, results: [] };
  const settled = async (p: Promise<void>) => {
    let done = false;
    void p.then(() => { done = true; });
    await vi.advanceTimersByTimeAsync(0);
    return () => done;
  };
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  it("загрузка урока ждёт все незаконченные сохранения", async () => {
    vi.useFakeTimers();
    const answers: (() => void)[] = [];
    const fetchMock = vi.fn((_url: string, _options: RequestInit) => new Promise<Response>((r) => { answers.push(() => r(new Response(null, { status: 204 }))); }));
    vi.stubGlobal("fetch", fetchMock);
    savePosition("7", at);
    savePosition("7", { ...at, step: 3 });
    expect(fetchMock.mock.calls[0][0]).toContain("/api/v1/topic-lessons/7/position");
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: "PUT", keepalive: true, body: JSON.stringify(at) });
    const done = await settled(positionSaved());
    answers[1]();
    await vi.advanceTimersByTimeAsync(0);
    expect(done()).toBe(false);
    answers[0]();
    await vi.advanceTimersByTimeAsync(0);
    expect(done()).toBe(true);
    expect((await settled(positionSaved()))()).toBe(true);      // ждать больше нечего
  });

  it("обрыв связи не мешает открыть урок", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    savePosition("7", at);
    expect((await settled(positionSaved()))()).toBe(true);
  });

  it("не ждёт дольше трёх секунд", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    savePosition("7", at);
    const done = await settled(positionSaved());
    await vi.advanceTimersByTimeAsync(2900);
    expect(done()).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    expect(done()).toBe(true);
  });
});
