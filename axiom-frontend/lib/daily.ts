/** Контракт «Пятиминутки» (axiom-backend/app/api/v1/daily.py). */

export type DailyReason = "mistake" | "review" | "weak";

export type DailyTask = {
  id: string;
  source: string;                     // oge — рисунок рисует TaskVisual, остальные — VisualSpec
  reason: DailyReason;
  topic: string;
  question: string;
  options: string[] | null;
  oge_number: number | null;
  visual: Record<string, unknown> | null;
  answered: boolean | null;
};

export type Daily = { date: string; tasks: DailyTask[]; done: number; completed: boolean; streak: number };

export type DailyAnswer = {
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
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
