/** Практика по шагам: движок Валентины через наш сервер (/api/v1/practice). */

export type PracticeBranch = { id: string; title: string; stages: number | null };
export type PracticeNumber = { number: number; levels: number[]; branches: PracticeBranch[] };
export type PracticeCatalogue = { numbers: PracticeNumber[] };

export type PracticeTask = {
  id: string; statement: string; skill: string; topic: string; difficulty: number; answer_type: string;
  workspace_type: string; requires_solution: boolean; graph_spec: Record<string, any> | null;
  diagram: Record<string, any> | null; reason: string; options?: string[]; unit_help?: string;
};

export type PracticeStage = { id: string; title: string; fraction: number; completed: boolean; current: boolean };

export type PracticeProgress = {
  number: number; branch: string; title: string; stages: PracticeStage[]; percent: number;
  completed_stages: number; current_stage: number; remedial: boolean; task: PracticeTask | null;
};

export type PracticeLesson = {
  title: string; steps: { action: string; detail: string }[]; rule: string; example: string[]; example_label: string;
};

export type PracticeCheck = {
  correct: boolean; assessment: "correct" | "partial" | "incorrect"; verdict: string; hint: string;
  lesson: PracticeLesson | null; progress: PracticeProgress;
};

export type PracticeHint = { hint: string; lesson: PracticeLesson | null };

/** Название номера на экране выбора: у её движка оно есть только у веток. */
export const NUMBER_TITLE: Record<number, string> = {
  6: "Дроби", 7: "Координатная прямая", 8: "Степени и корни", 9: "Уравнения", 10: "Вероятность",
  11: "Функции и графики", 12: "Расчёты по формулам", 13: "Неравенства", 14: "Прогрессии", 15: "Треугольники",
};

export const LEVELS = [[1, "Лёгкая"], [2, "Средняя"], [3, "Как на ОГЭ"]] as const;

/** Шаги подсказки: из урока, а если урока нет — из текста «1. … 2. …». */
export function hintSteps(hint: string, lesson: PracticeLesson | null): string[] {
  if (lesson?.steps.length) return lesson.steps.map((s) => (s.detail ? `${s.action} ${s.detail}` : s.action).trim());
  return hint.split(/\n\s*\n/).map((s) => s.replace(/^\s*\d+\.\s*/, "").trim()).filter(Boolean);
}

/** Быстрая проверка №6: 5 заданий как на ОГЭ, итог по группам и ветка, с которой начать. */
export type BlitzTask = { id: string; statement: string };
export type BlitzResult = {
  correct: number; total: number; recommended: string;
  results: { task_id: string; statement: string; answer: string; correct: boolean; skipped: boolean }[];
  groups: { branch: string; title: string; correct: number; total: number }[];
};

/** Одна строка под счётом. */
export function blitzSummary(correct: number, total: number): string {
  if (total > 0 && correct === total) return "Всё верно. Дальше задания вместе, как на ОГЭ.";
  if (correct * 2 >= total) return "Хорошее начало. Вот что тренировать.";
  return "Начнём с основ. Вот что тренировать.";
}
