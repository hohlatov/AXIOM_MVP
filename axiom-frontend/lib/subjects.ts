/**
 * Предметы, открытые ученикам. MVP — только математика (docs/architecture/ai-integration.md,
 * решение 4). Настоящая защита — на сервере (ENABLED_SUBJECTS в backend): эта константа только
 * решает, что рисовать. Включить русский язык = добавить "russian" здесь и в backend.
 */
export const ENABLED_SUBJECTS = ["math"] as const;
export type Subject = "math" | "russian";

/** Переключатель предмета нужен только когда есть из чего выбирать. */
export const HAS_SUBJECT_CHOICE: boolean = ENABLED_SUBJECTS.length > 1;
