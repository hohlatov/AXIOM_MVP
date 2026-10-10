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
};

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
  finished: boolean;
};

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
};

/** Таблица задания 1–5 лежит в visual.table, у блока — в context.table. */
export function taskTable(task: OgeTask): OgeTable | null {
  const t = (task.visual as { table?: OgeTable } | null)?.table;
  return t && Array.isArray(t.headers) ? t : null;
}

/** Номера, для которых есть тренировка отдельными заданиями (1–5 решаются блоком). */
export const STANDALONE_NUMBERS = Array.from({ length: 14 }, (_, i) => i + 6);
export const PART1_NUMBERS = Array.from({ length: 19 }, (_, i) => i + 1);
