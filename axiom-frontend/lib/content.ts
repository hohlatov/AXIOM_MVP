/** Контракт раздела «Контент» админки (axiom-backend/app/api/v1/content.py). */

export type TaskRow = {
  id: string;
  source: string;
  oge_number: number | null;
  topic: string;
  question: string;
  correct_answer: string;
  disabled: boolean;
  edited: boolean;
  conflict: boolean;
  attempts: number;
  accuracy: number | null;
  reports_new: number;
};

export type TaskEdit = {
  id: string;
  field: EditableField;
  bank_value: string | string[] | null;
  new_value: string | string[] | null;
  reason: string | null;
  status: "active" | "superseded" | "reverted" | "conflict";
  author_email: string | null;
  created_at: string;
};

export type TaskDetail = TaskRow & {
  external_id: string | null;
  subtopic_title: string | null;
  options: string[] | null;
  explanation: string;
  answer_type: string | null;
  has_visual: boolean;
  context_text: string | null;
  disabled_reason: string | null;
  edits: TaskEdit[];
  reports: { id: string; created_at: string; category: string | null; message: string; context: Record<string, string> | null; status: string }[];
};

export type EditableField = "question" | "options" | "correct_answer" | "explanation";

export const FIELD_LABEL: Record<EditableField, string> = {
  question: "Условие",
  options: "Варианты ответа",
  correct_answer: "Правильный ответ",
  explanation: "Разбор",
};

export const SOURCE_LABEL: Record<string, string> = {
  oge: "Варианты ОГЭ",
  skills: "Навыки",
  kb: "База знаний",
  bank: "Стартовый банк",
  generated: "Генератор",
};

export const EDIT_STATUS: Record<TaskEdit["status"], string> = {
  active: "действует",
  superseded: "заменена следующей",
  reverted: "откачена",
  conflict: "банк обновился — проверить",
};

export const showValue = (v: string | string[] | null) => (v === null ? "—" : Array.isArray(v) ? v.join(" · ") : v);
