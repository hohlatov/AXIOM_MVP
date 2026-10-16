/** Контракт «Кабинета учителя» (axiom-backend/app/api/v1/classes.py). */

export type ClassBrief = { id: string; name: string; code: string | null; members: number };

export type Assignment = { id: string; title: string; due_date: string | null; created_at: string };

export type StudentAssignment = Assignment & { class_name: string; points: number | null; max_points: number | null };

/** Классный челлендж (R7): общий счёт верных ответов за срок; mine — вклад самого ученика (только ему). */
export type Challenge = { id: string; goal: number; done: number; starts_at: string; ends_at: string; active: boolean; mine?: number | null };

export type StudentChallenge = Challenge & { class_name: string };

export type MyClasses = { owned: ClassBrief[]; joined: ClassBrief[]; assignments: StudentAssignment[]; challenges: StudentChallenge[] };

export type StudentRow = {
  user_id: string;
  name: string;
  numbers: Record<string, number | null>;
  forecast: number | null;
  readiness: number;
  last_active: string | null;
  streak: number;
  assignments: Record<string, number | null>;
};

export type ClassDetail = {
  id: string;
  name: string;
  code: string;
  students: StudentRow[];
  average: Record<string, number | null>;
  assignments: Assignment[];
  challenge: Challenge | null;
};

export const NUMBERS = Array.from({ length: 25 }, (_, i) => String(i + 1));

/** Цвет клетки тепловой карты по доле верных: нет данных — пусто, дальше от красного к сигнальному. */
export function heat(v: number | null | undefined): string {
  if (v === null || v === undefined) return "bg-paper text-muted";
  if (v >= 0.8) return "bg-indigo text-onprimary";
  if (v >= 0.5) return "bg-indigo-soft text-sigtext";
  return "bg-brick-soft text-brick";
}
