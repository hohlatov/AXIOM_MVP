/** Контракт метрик пилота (axiom-backend/app/api/v1/metrics.py, docs/product/pilot-metrics.md). */

export type Rate = { eligible: number; returned: number; rate: number | null };

export type PilotMetrics = {
  generated_at: string;
  since: string | null;
  students: number;
  excluded_accounts: number;
  funnel: { step: string; count: number }[];
  retention: { day_1: Rate; week_2: Rate };
  activity: {
    active_7d: number;
    attempts_7d: number;
    attempts_per_active_7d: number | null;
    accuracy_7d: number | null;
    by_block: Record<string, number>;
  };
  learning_curve: { attempt_from: number; attempt_to: number | null; attempts: number; accuracy: number | null }[];
  mistakes: { created: number; fixed: number; fixed_rate: number | null; median_days_to_fix: number | null };
  mastery: { topics_by_state: Record<string, number>; students_with_confident_topic: number };
  weekly: { week_start: string; new_students: number; active_students: number; attempts: number; accuracy: number | null }[];
};

export const FUNNEL_LABEL: Record<string, string> = {
  registered: "Зарегистрировались",
  goal_set: "Задали цель",
  first_attempt: "Решили первое задание",
  attempts_10: "Решили 10+ заданий",
  active_7d: "Занимались за 7 дней",
};

export const BLOCK_LABEL: Record<string, string> = {
  lesson: "Занятия на пути",
  topic: "Уроки",
  trainer: "Тренажёр",
  oge: "Варианты ОГЭ",
  skills: "Навыки",
  daily: "Пятиминутка",
  placement: "Входной тест",
  retry: "Повтор ошибок",
};

export const STATE_LABEL: Record<string, string> = {
  intro: "Знакомство",
  practice: "Практика",
  confident: "Уверенно",
  mastered: "Освоено",
};

export const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)} %`);
