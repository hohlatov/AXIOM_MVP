/** Контракт API «Навыки» (axiom-backend/app/api/v1/skills.py, docs/architecture/valentina-ui-migration.md, фаза 3). */

export type SkillRef = { skill_id: string; title: string };

export type Subtopic = {
  id: string;
  title: string;
  oge_number: number | null;   // null — «Мост к ЕГЭ»
  skills: SkillRef[];
  task_count: number;
  difficulty_levels: Record<string, string>;
};

export type Topic = { id: string; title: string; subtopics: Subtopic[] };
export type Section = { id: string; title: string; topics: Topic[] };
export type Catalogue = { sections: Section[] };

export type Workspace = "short" | "solution" | "graph" | "geometry";

export type SkillTask = {
  id: string;
  question: string;
  topic: string;
  subtopic_id: string;
  subtopic: string;
  skill_id: string;
  skill: string;
  difficulty: number;
  oge_number: number | null;
  answer_type: string;
  requires_solution: boolean;
  workspace_type: Workspace;
  graph_spec: Record<string, unknown> | null;
  checked_by: "auto" | "model";
};

export type NextTask = { task: SkillTask | null; level: number };

export type SkillAnswer = {
  assessment: "correct" | "partial" | "incorrect" | null;   // null — самопроверка (модель недоступна)
  verdict: string;
  errors: string[];
  explanation: string;
  next_step: string;
  correct_answer: string;
  solution: string;
  solution_visual: Record<string, unknown> | null;   // рисунок-ответ (координатная прямая) — только после попытки
  ai_used: boolean;
  ai_checks_left: number | null;
  xp_awarded: number;
  mistake_id: string | null;
  error_title: string | null;
  error_hint: string | null;
};

export type Theory = {
  skill_id: string;
  title: string;
  meaning: string;
  definitions: string[];
  rules: string[];
  algorithm: string[];
  common_mistakes: string[];
  example: { problem: string; steps: string[]; answer: string };
};

/** Объём тренировки: вся тема или одна подтема. */
export type Scope = { kind: "topic"; topic: Topic } | { kind: "subtopic"; topic: Topic; subtopic: Subtopic };

export const BRIDGE = 0;   // «Мост к ЕГЭ» в сетке номеров — подтемы без номера ОГЭ

/** Темы, у которых есть подтемы выбранного номера ОГЭ (или «Мост к ЕГЭ»), — только эти подтемы. */
export function topicsForNumber(catalogue: Catalogue, number: number): { section: Section; topic: Topic }[] {
  const out: { section: Section; topic: Topic }[] = [];
  for (const section of catalogue.sections) {
    for (const topic of section.topics) {
      const subs = topic.subtopics.filter((s) => (number === BRIDGE ? s.oge_number === null : s.oge_number === number));
      if (subs.length) out.push({ section, topic: { ...topic, subtopics: subs } });
    }
  }
  return out;
}

export function availableNumbers(catalogue: Catalogue): Set<number> {
  const set = new Set<number>();
  for (const s of catalogue.sections) for (const t of s.topics) for (const sub of t.subtopics) set.add(sub.oge_number ?? BRIDGE);
  return set;
}

export function scopeQuery(scope: Scope): string {
  return scope.kind === "topic" ? `topic_id=${encodeURIComponent(scope.topic.id)}` : `subtopic_id=${encodeURIComponent(scope.subtopic.id)}`;
}
