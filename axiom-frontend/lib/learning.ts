/**
 * Контракт API «Пути ученика»: цель, ступени, входная диагностика, занятие.
 * Правила — на сервере (axiom-backend/app/core/path.py, lesson.py).
 */
import type { OgeTask } from "./oge";
import type { PracticeLesson, PracticeTask } from "./practice";
import { Rhythm, Task } from "./progress";

export type StepStatus = "locked" | "available" | "in_progress" | "mastered" | "review_due";
export type PlacementLabel = "strong" | "medium" | "weak" | null;

export type Goal = {
  goal_set: boolean;
  target_grade: number | null;
  rhythm_goal: number;
  study_days: number[];
  exam_hint: string;
};

export type PathStep = {
  topic: string;
  order: number;
  minutes: number;
  blurb: string;
  status: StepStatus;
  reason: string;
  missing_prereqs: string[];
  placement: PlacementLabel;
  active_lesson_id: string | null;
};

export type PathData = {
  subject: string;
  steps: PathStep[];
  recommended_topic: string | null;
  placement: { state: "none" | "in_progress" | "done"; answered: number; total: number };
  exam_hint: string;
};

/** Вопрос диагностики по номерам ОГЭ (движок Валентины): задание ОГЭ из нашего банка или лёгкая карточка-проба. */
export type PlacementQuestion = {
  id: string;
  kind: "oge" | "probe";
  number: number;
  number_title: string;
  reason: string;
  oge: OgeTask | null;
  card: PracticeTask | null;
  number_index: number;
  numbers_total: number;
};

export type PlacementStep = {
  id: string;
  /** Прежняя диагностика (по темам пути) — задание нашего банка. */
  task: Task | null;
  answered: number;
  total: number;
  remaining_minutes: number;
  comment: string | null;
  done: boolean;
  question?: PlacementQuestion | null;
};

export type PlacementNumberStatus = "strong" | "basic" | "partial" | "gap" | "not_checked";

export type PlacementNumber = {
  number: number;
  title: string;
  status: PlacementNumberStatus;
  status_title: string;
  note: string;
  /** Тема «Пути» этого номера — занятие по ней. */
  topic: string | null;
  /** Номер открыт в «Отработке навыков». */
  practice: boolean;
};

export type PlacementResult = {
  id: string;
  scores: Record<string, number>;
  strong: string[];
  growth: string[];
  comment: string;
  xp_awarded: number;
  oge?: {
    level: string;
    expected_points: number;
    max_points: number;
    checked_numbers: number;
    geometry_risk: boolean;
    summary: string;
    route: PlacementNumber[];
    numbers: PlacementNumber[];
  } | null;
};

export type Phase = "check" | "branch" | "training" | "block_break" | "stuck" | "control" | "review" | "done";

export type WorkedExample = { question: string; answer: string; explanation: string };

/**
 * Урок каталога Валентины, в который входит навык цели занятия по карточкам: вступление «зачем это нужно», вводная
 * теория, типичная ошибка, итог. Готовые проверенные тексты. Контрольной группе эксперимента приходит null.
 */
export type TopicLesson = {
  id: string;
  title: string;
  goal: string;
  opening: { situation: string; question: string; answer: string; bridge: string } | null;
  intro: { title: string; text: string }[];
  mistake: string | null;
  summary: string[];
  stages: { skill_id: string; title: string }[];
};

export type LessonStep = {
  id: string;
  topic: string;
  mode: "lesson" | "review";
  phase: Phase;
  task: Task | null;
  /** Занятие на карточках движка Валентины (темы из CARD_TOPICS на сервере): задание её банка вместо task. */
  card?: PracticeTask | null;
  /** Навык — цель урока по карточкам. */
  skill?: string | null;
  progress: {
    check: { done: number; target: number };
    training: { done: number; target: number };
    block: number;
    blocks: number;
    control: { done: number; target: number };
    review: { done: number; target: number };
    active_seconds: number;
  };
  branch: {
    kind: "zero" | "gap" | "strong";
    score: number;
    total: number;
    comment: string;
    example: WorkedExample | null;
    actions: string[];
    theory?: PracticeLesson | null;
  } | null;
  block_break: { block: number; correct: number; total: number; blocks_left: number; suggest_finish: boolean } | null;
  stuck: {
    can_explain_again: boolean; example: WorkedExample | null; prereq: string | null; theory?: PracticeLesson | null;
  } | null;
  outcome: string | null;
  topic_lesson?: TopicLesson | null;
};

export type LessonAnswer = {
  is_correct: boolean | null;
  correct_answer: string | null;
  explanation: string | null;
  xp_awarded: number;
  xp_total: number;
  level: number;
  level_up: boolean;
  mistake_id: string | null;
  mistakes_fixed: number;
  error_code?: string | null;
  error_title?: string | null;
  error_hint?: string | null;
  /** Занятие по карточкам: что не так и разбор по шагам. */
  verdict?: string | null;
  hint?: string | null;
  lesson?: PracticeLesson | null;
};

export type LessonSummary = {
  id: string;
  topic: string;
  mode: "lesson" | "review";
  outcome: "passed" | "control_failed" | "partial" | "stuck" | "abandoned" | "review_ok" | "review_weak";
  status_before: StepStatus;
  status_after: StepStatus;
  tasks_answered: number;
  correct_answers: number;
  xp_earned: number;
  active_minutes: number;
  counted: boolean;
  not_counted_reason: string | null;
  mistakes_opened: number;
  mistakes_fixed: number;
  level: number;
  level_up: boolean;
  postpone_to: string | null;
  next_topic: string | null;
  rhythm: Rhythm;
  topic_lesson?: TopicLesson | null;
};

export const STEP_STATUS_LABELS: Record<StepStatus, string> = {
  locked: "Нужна опора",
  available: "Доступна",
  in_progress: "В работе",
  mastered: "Освоена",
  review_due: "Пора повторить",
};

export const PLACEMENT_LABELS: Record<Exclude<PlacementLabel, null>, string> = {
  strong: "сильная сторона",
  medium: "есть пробел",
  weak: "начать с основ",
};

export const WEEKDAYS_FULL = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export function lessonHref(topic: string, mode: "lesson" | "review" = "lesson"): string {
  const q = new URLSearchParams({ topic });
  if (mode === "review") q.set("mode", "review");
  return `/lesson?${q.toString()}`;
}
