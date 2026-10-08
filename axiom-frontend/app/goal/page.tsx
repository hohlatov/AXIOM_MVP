"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { Goal, WEEKDAYS_FULL } from "@/lib/learning";

/**
 * Шаг 02 пути: три вопроса на одном экране сразу после регистрации.
 * Всё можно пропустить — тогда подставятся значения по умолчанию.
 */
export default function GoalPage() {
  const { user, loading } = useRequireAuth();
  const router = useRouter();
  const [goal, setGoal] = useState<Goal | null>(null);
  const [grade, setGrade] = useState<number | null>(null);
  const [rhythm, setRhythm] = useState(3);
  const [days, setDays] = useState<number[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch<Goal>("/api/v1/progress/goal")
      .then((g) => {
        setGoal(g);
        setGrade(g.target_grade);
        setRhythm(g.rhythm_goal);
        setDays(g.study_days);
      })
      .catch(() => setError("Не получилось загрузить настройки — можно просто пропустить этот шаг"));
  }, [user]);

  async function save(skipped: boolean) {
    setSaving(true);
    setError(null);
    try {
      await apiFetch<Goal>("/api/v1/progress/goal", {
        method: "PUT",
        body: JSON.stringify({ target_grade: grade, rhythm_goal: rhythm, study_days: days, skipped }),
      });
      track("goal_set", { skipped, target_grade: skipped ? null : grade, rhythm_goal: skipped ? null : rhythm });
      router.replace("/path");
    } catch {
      setError("Не получилось сохранить. Попробуй ещё раз");
      setSaving(false);
    }
  }

  function toggleDay(d: number) {
    setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d].sort()));
  }

  if (loading || !user) return null;

  return (
    <main className="min-h-screen px-4 py-10">
      <div className="mx-auto max-w-xl">
        <div className="flex items-center justify-between">
          <span className="font-display font-semibold tracking-tight text-lg tracking-tight text-sigtext">AXIOM</span>
          <button
            onClick={() => save(true)}
            disabled={saving}
            className="focus-ring text-sm font-medium text-muted hover:text-ink"
          >
            Пропустить
          </button>
        </div>

        <h1 className="mt-8 font-display font-semibold tracking-tight text-2xl text-ink">Пара вопросов — и начнём</h1>
        <p className="mt-1 text-sm text-muted">Меняется в любой момент. Если не знаешь — пропускай.</p>

        <section className="mt-8 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Экзамен</p>
          <p className="mt-1 text-sm text-muted">ОГЭ по математике · {goal?.exam_hint ?? "май–июнь"}</p>
        </section>

        <section className="mt-4 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Что для тебя победа?</p>
          <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label="Целевая оценка">
            {[3, 4, 5].map((g) => (
              <button
                key={g}
                role="radio"
                aria-checked={grade === g}
                onClick={() => setGrade(g)}
                className={`focus-ring h-11 w-14 rounded-lg font-mono text-lg ${
                  grade === g ? "bg-indigo text-onprimary" : "border border-hairline text-ink hover:bg-paper"
                }`}
              >
                {g}
              </button>
            ))}
            <button
              role="radio"
              aria-checked={grade === null}
              onClick={() => setGrade(null)}
              className={`focus-ring h-11 rounded-lg px-4 text-sm ${
                grade === null ? "bg-indigo text-onprimary" : "border border-hairline text-ink hover:bg-paper"
              }`}
            >
              пока не знаю
            </button>
          </div>
        </section>

        <section className="mt-4 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Сколько раз в неделю заниматься?</p>
          <p className="mt-1 text-xs text-muted">Одно занятие — 20–30 минут. Лучше 2 стабильно, чем 4 на бумаге.</p>
          <div className="mt-3 flex gap-2" role="radiogroup" aria-label="Занятий в неделю">
            {[2, 3, 4].map((r) => (
              <button
                key={r}
                role="radio"
                aria-checked={rhythm === r}
                onClick={() => setRhythm(r)}
                className={`focus-ring h-11 w-14 rounded-lg font-mono text-lg ${
                  rhythm === r ? "bg-indigo text-onprimary" : "border border-hairline text-ink hover:bg-paper"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
          <p className="mt-4 text-sm text-ink">В какие дни удобно?</p>
          <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Дни занятий">
            {WEEKDAYS_FULL.map((label, d) => (
              <button
                key={d}
                aria-pressed={days.includes(d)}
                onClick={() => toggleDay(d)}
                className={`focus-ring h-9 w-11 rounded-md text-sm ${
                  days.includes(d) ? "bg-indigo text-onprimary" : "border border-hairline text-ink hover:bg-paper"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted">Напоминания появятся позже — дни сохраним заранее.</p>
        </section>

        {error && <p className="mt-4 text-sm text-brick">{error}</p>}
        <Button onClick={() => save(false)} disabled={saving} className="mt-6 w-full">
          {saving ? "Сохраняем…" : "Дальше"}
        </Button>
      </div>
    </main>
  );
}
