/**
 * Типы и подписи прогресса ученика — W0 геймификации
 * (docs/product/user-scenarios/05-gamification-system.md). Правила считаются
 * на сервере (axiom-backend/app/core/progress.py, rhythm.py) — здесь только
 * контракт API и тексты для интерфейса.
 */
import type { PracticeLesson, PracticeTask } from "./practice";

export type SkillState = "not_started" | "intro" | "practice" | "confident" | "mastered";

export type Task = {
  id: string;
  subject: string;
  topic: string;
  difficulty: number;
  question: string;
  options: string[] | null;
};

export type SubmitResult = {
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  xp_awarded: number;
  xp_total: number;
  level: number;
  level_up: boolean;
  mistake_id: string | null;
  mistakes_fixed: number;
  error_code?: string | null;
  error_title?: string | null;
  error_hint?: string | null;
};

export type SkillMapTopic = {
  topic: string;
  ability_score: number | null;
  attempts_count: number;
  state: SkillState;
  review_due: boolean;
};

export type Progress = {
  level: number;
  xp_total: number;
  xp_into_level: number;
  xp_for_next_level: number;
  open_mistakes: number;
  timezone: string;
  has_answers: boolean;          // решал хоть что-то — экран новичка на главной больше не нужен
};

export type RhythmDay = { date: string; counted: boolean; paused: boolean; is_today: boolean };
export type Pause = { id: string; start_date: string; end_date: string };

export type Rhythm = {
  goal: number;
  week_start: string;
  done_this_week: number;
  days: RhythmDay[];
  current_streak: number;
  best_streak: number;
  last_week_met: boolean | null;
  streak_ended_last_week: boolean;
  paused_now: boolean;
  pauses: Pause[];
  earliest_pause_start: string;
};

export type Block = "warmup" | "focus" | "fix" | "done";

export type BlockProgress = { done: number; target: number };
export type SessionProgress = {
  warmup: BlockProgress;
  focus: BlockProgress;
  fix: BlockProgress;
  active_seconds: number;
};

export type FocusOption = { topic: string; state: SkillState; ability_score: number | null; reason: string };

export type Session = {
  id: string;
  subject: string;
  status: "active" | "completed" | "abandoned";
  resumed: boolean;
  focus_topic: string | null;
  focus_options: FocusOption[];
  warmup_topics: string[];
  progress: SessionProgress;
};

export type NextTask = {
  block: Block;
  task: Task | null;
  switched_focus_from: string | null;
  progress: SessionProgress;
};

export type TopicChange = {
  topic: string;
  state_before: SkillState;
  state_after: SkillState;
  ability_before: number | null;
  ability_after: number | null;
};

export type SessionSummary = {
  session_id: string;
  active_minutes: number;
  tasks_answered: number;
  correct_answers: number;
  xp_earned: number;
  counted: boolean;
  not_counted_reason: "too_short" | "already_counted_today" | "empty" | null;
  topics: TopicChange[];
  mistakes_opened: number;
  mistakes_fixed: number;
  level: number;
  level_up: boolean;
  rhythm: Rhythm;
};

export type Mistake = {
  id: string;
  /** null — ошибка по карточке занятия «Пути», сама карточка в card. */
  task_id: string | null;
  subject: string;
  topic: string;
  status: "open" | "reviewed" | "fixed";
  question: string;
  submitted_answer: string;
  created_at: string;
  reviewed_at: string | null;
  fixed_at: string | null;
  error_code?: string | null;
  error_title?: string | null;
  error_hint?: string | null;
  /** Задания ОГЭ: номер и подтема, точнее чем topic. */
  oge_number?: number | null;
  subtopic?: string | null;
  card?: PracticeTask | null;
};

/** Название ошибки в журнале: «№6 · Действия с десятичными дробями», вне ОГЭ — тема. */
export function mistakeLabel(m: Pick<Mistake, "topic" | "oge_number" | "subtopic">): string {
  return m.oge_number && m.subtopic ? `№${m.oge_number} · ${m.subtopic}` : m.topic;
}

export type MistakeReview = {
  mistake: Mistake;
  correct_answer: string;
  explanation: string;
  analog_task: Task | null;
  /** Ошибка по карточке: правило и пример вместо ответа, похожая карточка вместо analog_task. */
  theory?: PracticeLesson | null;
  example?: { question: string; answer: string; explanation: string } | null;
  analog_card?: PracticeTask | null;
  unavailable?: boolean;
};

/** Ответ на похожую карточку (POST /mistakes/{id}/answer). */
export type CardAnswerResult = {
  is_correct: boolean; xp_awarded: number; xp_total: number; level: number; level_up: boolean; mistakes_fixed: number;
  verdict: string; hint: string; lesson: PracticeLesson | null;
};

export const STATE_LABELS: Record<SkillState, string> = {
  not_started: "Не начато",
  intro: "Знакомство",
  practice: "Практика",
  confident: "Уверенно",
  mastered: "Освоено",
};

export const BLOCK_LABELS: Record<Exclude<Block, "done">, string> = {
  warmup: "Разминка",
  focus: "Фокус",
  fix: "Работа над ошибками",
};

export const SUBJECT_LABELS: Record<string, string> = { math: "Математика", russian: "Русский язык" };

export const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

/** «3 недели», «1 неделя», «5 недель» */
export function pluralWeeks(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} неделя`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} недели`;
  return `${n} недель`;
}

export function pluralSessions(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} сессия`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} сессии`;
  return `${n} сессий`;
}

export function browserTimezone(): string | null {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
  } catch {
    return null;
  }
}
