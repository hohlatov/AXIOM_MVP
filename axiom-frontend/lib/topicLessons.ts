/** Раздел «Уроки»: уроки Валентины по темам номеров 6–25 через наш сервер (/api/v1/topic-lessons). */
import { apiFetch } from "./api";
import type { PracticeLesson, PracticeTask } from "./practice";

export type LessonState = "new" | "done" | "review" | "mastered";
export type LessonSummary = {
  id: string; number: number; title: string; goal: string; minutes: number; stages: { skill_id: string; title: string }[];
};
export type LessonPick = LessonSummary & { why: string[]; state: LessonState };
export type CurrentBrief = { id: string; lesson_id: string; number: number; title: string; goal: string; minutes: number; step: number };
export type Recommendation = {
  recommended: LessonPick; alternatives: LessonPick[]; states: Record<string, LessonState>; current: CurrentBrief | null;
};
export type LessonCatalogue = { numbers: { number: number; lessons: LessonSummary[] }[] };

export type Worked = {
  statement: string; options: string[]; graph_spec: Record<string, any> | null; diagram: Record<string, any> | null;
  steps: string[]; answer: string;
};
export type LessonBlock = { level: string; title: string; advance_after: number; tasks: PracticeTask[] };
export type LessonStage = {
  skill_id: string; title: string; rule: PracticeLesson | null; rule_task: Worked | null; worked: Worked | null; blocks: LessonBlock[];
};
export type Position = { step: number; index: number; results: boolean[] };
export type TopicLesson = {
  id: string; lesson_id: string; number: number; title: string; goal: string; minutes: number; part2: boolean;
  opening: { situation: string; question: string; answer: string; bridge: string };
  intro: { title: string; text: string }[];
  sample: { statement: string; solution: string[]; answer: string } | null;
  warmup: PracticeTask[]; stages: LessonStage[]; final: PracticeTask[]; summary: string[]; mistake: string;
  position: Position;
};

export const STATE_LABELS: Record<LessonState, string> = {
  new: "Новый", done: "Пройден", review: "Пора повторить", mastered: "Освоен",
};

export type LessonStep =
  | { type: "opening" | "intro" | "sample" | "summary" }
  | { type: "rule" | "worked"; stage: number }
  | { type: "tasks"; kind: "warmup" | "basic" | "harder" | "final"; title: string; tasks: PracticeTask[]; stage?: number;
      /** столько верных подряд с первой попытки заканчивают блок раньше; null — решаем все задания */
      advance: number | null };

/** Ход урока (её lessonSteps): зачем это нужно → план → образец (часть 2) → разминка → по темам: правило, тренировка,
 * разбор посложнее, задачи посложнее → итоговая проверка → итог. */
export function lessonSteps(lesson: TopicLesson): LessonStep[] {
  const steps: LessonStep[] = [{ type: "opening" }, { type: "intro" }];
  if (lesson.sample) steps.push({ type: "sample" });
  if (lesson.warmup.length) steps.push({ type: "tasks", kind: "warmup", title: "Разминка: вспомним прошлую тему", tasks: lesson.warmup, advance: null });
  lesson.stages.forEach((s, stage) => {
    if (s.rule) steps.push({ type: "rule", stage });
    const [basic, harder] = s.blocks;
    if (basic?.tasks.length) {
      steps.push({ type: "tasks", kind: "basic", stage, title: `${s.title}: тренировка`, tasks: basic.tasks, advance: basic.advance_after });
    }
    if (s.worked) steps.push({ type: "worked", stage });
    if (harder?.tasks.length) {
      steps.push({ type: "tasks", kind: "harder", stage, title: `${s.title}: ${harder.title.toLowerCase()}`, tasks: harder.tasks, advance: harder.advance_after });
    }
  });
  if (lesson.final.length) steps.push({ type: "tasks", kind: "final", title: "Итоговая проверка", tasks: lesson.final, advance: null });
  steps.push({ type: "summary" });
  return steps;
}

/** Блок закончен: задания кончились или набралось нужное число верных подряд с первой попытки. */
export function blockDone(step: { tasks: unknown[]; advance: number | null }, results: boolean[]): boolean {
  if (results.length >= step.tasks.length) return true;
  const n = step.advance;
  return n !== null && results.length >= n && results.slice(-n).every(Boolean);
}

/** Место после ответа на задание: следующее задание блока или следующий шаг. */
export function afterTask(step: { tasks: unknown[]; advance: number | null }, at: Position, firstTry: boolean): Position {
  const results = [...at.results, firstTry];
  return blockDone(step, results) ? { step: at.step + 1, index: 0, results: [] } : { step: at.step, index: at.index + 1, results };
}

const saving = new Set<Promise<void>>();

/** Место в уроке уходит на сервер в фоне: ученик не ждёт. keepalive — запрос дойдёт, даже если вкладку закрыли.
 * Не сохранилось (обрыв) — не страшно: урок продолжится на шаг раньше. */
export function savePosition(lessonId: string, at: Position): void {
  const request = apiFetch<void>(`/api/v1/topic-lessons/${lessonId}/position`, { method: "PUT", body: JSON.stringify(at), keepalive: true })
    .catch(() => {})
    .finally(() => { saving.delete(request); });
  saving.add(request);
}

/** Дождаться незаконченных сохранений перед загрузкой урока, иначе сервер отдаст прошлый шаг. Не дольше limit мс. */
export async function positionSaved(limit = 3000): Promise<void> {
  if (!saving.size) return;
  let timer: ReturnType<typeof setTimeout> | undefined;
  await Promise.race([Promise.all(saving), new Promise((done) => { timer = setTimeout(done, limit); })]);
  clearTimeout(timer);
}

export const capital = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
