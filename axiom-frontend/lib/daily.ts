/** Контракт «Пятиминутки» (axiom-backend/app/api/v1/daily.py). */

import type { PracticeLesson, PracticeTask } from "./practice";

export type DailyReason = "mistake" | "review" | "weak";

export type DailyTask = {
  id: string;
  source: string;                     // oge — рисунок рисует TaskVisual, card — карточка занятия, остальные — VisualSpec
  reason: DailyReason;
  topic: string;
  question: string;
  options: string[] | null;
  oge_number: number | null;
  visual: Record<string, unknown> | null;
  card?: PracticeTask | null;
  answered: boolean | null;
};

export type Daily = { date: string; tasks: DailyTask[]; done: number; completed: boolean; streak: number };

export type DailyAnswer = {
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  /** Карточка: что не так и разбор по шагам. */
  verdict?: string | null;
  hint?: string | null;
  lesson?: PracticeLesson | null;
  xp_awarded: number;
  mistakes_fixed: number;
  done: number;
  completed: boolean;
  streak: number;
};

export const REASON_LABEL: Record<DailyReason, string> = {
  mistake: "Похожее на ошибку",
  review: "Повторение",
  weak: "Слабое место",
};
