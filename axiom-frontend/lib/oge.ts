/** Контракт API «Варианты ОГЭ» (axiom-backend/app/api/v1/oge.py). */

export type OgeTask = {
  id: string;
  number: number;
  topic: string;
  subtopic: string | null;
  difficulty: number;
  question: string;
  options: string[] | null;
  visual: Record<string, unknown> | null;
  answer_format: string | null;
  context_key: string | null;
  criteria: OgeCriteria | null;   // часть 2: критерии на 0/1/2 балла (на ОГЭ открыты)
};

export type OgeCriteria = { max_score?: number; score_2?: string; score_1?: string; score_0?: string };

export type OgeTable = { headers: string[]; rows: (string | number)[][]; caption?: string };

export type OgeContext = {
  key: string;
  topic: string | null;
  subtopic: string | null;
  text: string;
  images: { id?: string; url: string; caption?: string }[] | null;
  table: OgeTable | null;
};

export type OgeCatalog = { numbers: { number: number; title: string; count: number }[]; part2_available: boolean };

export type OgeVariant = {
  id: string;
  context: OgeContext;
  tasks: OgeTask[];
  solved: number[];
  answered: number[];
  total: number;
  points: number;                         // часть 1 — по 1 баллу, часть 2 — лучшая оценка
  max_points: number;                     // 31, как на ОГЭ (у вариантов до 10.10 — 19)
  part2: Record<string, number | null>;   // номер 20–25 → лучший балл (null — решение без оценки)
  no_point: Record<string, NoPoint>;      // номер → почему новый ответ балла уже не даст
  finished: boolean;
};

/** Почему балл в варианте уже не получить: решение открыто или первый выбор неверен (backend: app/core/oge_variant.py). */
export type NoPoint = "solution" | "choice";

/** Решение задания идущего варианта (POST /oge/variants/{id}/solution). В части 2 explanation — образец. */
export type OgeSolution = { correct_answer: string; explanation: string; no_point: NoPoint | null };

export type OgeBlock = { context: OgeContext; tasks: OgeTask[] };

export type OgeAnswer = {
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  xp_awarded: number;
  level: number;
  level_up: boolean;
  mistake_id: string | null;
  mistakes_fixed: number;
  error_title?: string | null;
  error_hint?: string | null;
  variant_solved: number | null;
  counted?: boolean | null;               // балл за номер варианта засчитан
  no_point?: NoPoint | null;
  solution_hidden?: boolean;              // решение придёт отдельным запросом: после него балл не засчитывается
};

/** Ответ на задание части 1 в счёте варианта: балл — только если сервер его засчитал. */
export function applyAnswer(v: OgeVariant, n: number, r: Pick<OgeAnswer, "counted" | "no_point">): OgeVariant {
  if (r.counted) return v.solved.includes(n) ? v : { ...v, solved: [...v.solved, n].sort((a, b) => a - b), points: v.points + 1 };
  return r.no_point ? closePoint(v, n, r.no_point) : v;
}

/** Номер, балл за который уже не получить. Полученный балл не отнимается; просмотр решения важнее неверного первого выбора, как на сервере. */
export function closePoint(v: OgeVariant, n: number, why: NoPoint): OgeVariant {
  if (v.solved.includes(n) || v.no_point[String(n)] === why) return v;
  return { ...v, no_point: { ...v.no_point, [String(n)]: why } };
}

export const SOLUTION_WARNING = "После просмотра балл за это задание в варианте не засчитается.";
export const FIRST_CHOICE = "В варианте засчитывается первый выбор.";

/** Подпись к результату, когда балла за номер уже нет. */
export function noPointNote(why: NoPoint | null | undefined, correct: boolean): string | null {
  if (!why) return null;
  return `${correct ? "Верно, но без балла" : "Без балла"}: ${why === "solution" ? "решение уже открыто" : "засчитывается первый выбор"}.`;
}

/** Разбор завершённого варианта (GET /oge/variants/{id}/review). */
export type OgeReviewStatus = "correct" | "wrong" | "skipped" | "partial" | "ungraded";

export type OgeReviewItem = {
  task: OgeTask;
  status: OgeReviewStatus;                // partial и ungraded — только часть 2
  your_answer: string | null;             // часть 1
  correct_answer: string;
  explanation: string;                    // часть 2: образец решения
  error_title: string | null;
  error_hint: string | null;
  no_point: NoPoint | null;
  score: number | null;
  max_score: number;
  retryable: boolean;                     // false — задание сняли с выдачи после варианта
};

export type OgeReview = { id: string; context: OgeContext; items: OgeReviewItem[] };

/** Что предлагаем перерешать: несданные задания с кратким ответом. Часть 2 перерешивается в тренировке по номерам. */
export function retryItems(items: OgeReviewItem[]): OgeReviewItem[] {
  return items.filter((i) => i.retryable && !isPart2(i.task.number) && i.status !== "correct");
}

/** Есть ли у задания похожие: у 1–5 общее условие блока, часть 2 проверяется развёрнутым решением. */
export function hasSimilar(task: Pick<OgeTask, "number" | "context_key">): boolean {
  return task.number > 5 && !task.context_key && !isPart2(task.number);
}

/**
 * Что предложить после неверного ответа: похожее задание и (или) повтор того же — same это подпись кнопки повтора.
 * Когда похожее есть, то же задание даём только исправить описку: после показанного решения верный ответ — это память,
 * а в заданиях с выбором — перебор. failed — похожее не загрузилось: можно попробовать снова или решить то же.
 */
export function retryActions({ similar, failed = false, choice, solutionShown }:
  { similar: boolean; failed?: boolean; choice: boolean; solutionShown: boolean }): { similar: boolean; same: string | null } {
  if (!similar || failed) return { similar, same: "Ещё раз" };
  return { similar, same: choice || solutionShown ? null : FIX_ANSWER };
}

/** Повтор того же задания, чтобы поправить описку: введённый ответ остаётся в поле. */
export const FIX_ANSWER = "Исправить ответ";

/** Развёрнутое решение — в формате редакторов Валентины (components/oge/editors). */
export type OgeWork = {
  steps: { id: string; latex: string }[];
  graph: Record<string, unknown> | null;
  geometry: Record<string, unknown> | null;
};

export type OgeGrade = {
  score: number | null;                   // null — без оценки модели: самопроверка по образцу и критериям
  max_score: number;
  ai_used: boolean;
  verdict: string;
  strengths: string[];
  issues: string[];
  next_step: string;
  structural: { status: string; findings: string[] };
  reference_solution: string | null;
  xp_awarded: number;
  variant_points: number | null;
  variant_score?: number | null;          // засчитано за номер в варианте; null — решение без оценки
  no_point?: NoPoint | null;
  solution_hidden?: boolean;              // образец задания идущего варианта придёт отдельным запросом
  ai_checks_left?: number | null;         // сколько автопроверок моделью осталось сегодня
};

export type OgeSubmission = { work: OgeWork; result: OgeGrade };

export const EMPTY_WORK: OgeWork = { steps: [{ id: "step_1", latex: "" }], graph: null, geometry: null };

/** Есть ли что отправлять на проверку — сервис отвечает 422 на пустое решение. */
export function workIsEmpty(w: OgeWork): boolean {
  return !w.steps.some((s) => s.latex.trim()) && !w.graph && !w.geometry;
}

/** Таблица задания 1–5 лежит в visual.table, у блока — в context.table. */
export function taskTable(task: OgeTask): OgeTable | null {
  const t = (task.visual as { table?: OgeTable } | null)?.table;
  return t && Array.isArray(t.headers) ? t : null;
}

/** Номера, для которых есть тренировка отдельными заданиями (1–5 решаются блоком). */
export const STANDALONE_NUMBERS = Array.from({ length: 20 }, (_, i) => i + 6);
export const VARIANT_NUMBERS = Array.from({ length: 25 }, (_, i) => i + 1);
export const isPart2 = (n: number) => n >= 20;

/** «Было → стало» по пробникам (axiom-backend/app/api/v1/oge.py, variant_history; growth-features R2). */
export type VariantHistory = {
  variants: { id: string; finished_at: string | null; points: number; solved: number[] }[];
  delta: number | null;
  gained: number[];
  lost: number[];
  mock_due: boolean;
};
