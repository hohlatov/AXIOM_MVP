"use client";

import { Rhythm, SkillState, STATE_LABELS, WEEKDAYS } from "@/lib/progress";

/** Шкала владения — от контура к заливке одного цвета. Красного нет намеренно:
 * низкий уровень — это точка старта, а не провал
 * (docs/product/user-scenarios/05-gamification-system.md §6.1). */
const STATE_STYLES: Record<SkillState, string> = {
  not_started: "border border-dashed border-hairline text-muted bg-transparent",
  intro: "bg-indigo/10 text-sigtext",
  practice: "bg-indigo/25 text-sigtext",
  confident: "bg-indigo text-onprimary",
  mastered: "bg-indigo text-onprimary ring-2 ring-offset-1 ring-indigo/40",
};

export function StateBadge({ state }: { state: SkillState }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${STATE_STYLES[state]}`}>
      {state === "mastered" && <span aria-hidden="true">✓</span>}
      {STATE_LABELS[state]}
    </span>
  );
}

export function ReviewDot() {
  return (
    <span className="inline-flex items-center gap-1 text-xs text-amber" title="Давно не повторял — разминка займёт пару минут">
      <span className="h-1.5 w-1.5 rounded-full bg-amber motion-safe:animate-pulse" aria-hidden="true" />
      повторить
    </span>
  );
}

export function MasteryBar({ ability }: { ability: number | null }) {
  const percent = ability === null ? 0 : Math.round(ability * 100);
  return (
    <div
      className="h-1.5 w-full rounded-full bg-hairline overflow-hidden"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
    >
      <div className="h-full rounded-full bg-sigtext" style={{ width: `${percent}%`, opacity: 0.35 + percent / 160 }} />
    </div>
  );
}

export function XpBar({ into, next }: { into: number; next: number }) {
  const percent = next ? Math.min(100, Math.round((into / next) * 100)) : 0;
  return (
    <div className="h-2 w-full rounded-full bg-hairline overflow-hidden">
      <div className="h-full rounded-full bg-sigtext transition-[width] duration-300" style={{ width: `${percent}%` }} />
    </div>
  );
}

export function WeekDots({ rhythm }: { rhythm: Rhythm }) {
  return (
    <ol className="grid grid-cols-7 gap-1.5" aria-label="Дни недели">
      {rhythm.days.map((day, i) => {
        const label = `${WEEKDAYS[i]}: ${day.counted ? "сессия засчитана" : day.paused ? "пауза" : "нет сессии"}`;
        return (
          <li key={day.date} className="flex flex-col items-center gap-1" aria-label={label}>
            <span
              className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-mono ${
                day.counted
                  ? "bg-indigo text-onprimary"
                  : day.paused
                  ? "border border-dashed border-muted text-muted"
                  : "border border-hairline text-muted"
              } ${day.is_today ? "ring-2 ring-offset-2 ring-indigo/50" : ""}`}
            >
              {day.counted ? "✓" : day.paused ? "–" : ""}
            </span>
            <span className={`text-xs ${day.is_today ? "text-ink font-medium" : "text-muted"}`}>{WEEKDAYS[i]}</span>
          </li>
        );
      })}
    </ol>
  );
}
