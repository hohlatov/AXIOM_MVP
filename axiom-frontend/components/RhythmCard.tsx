"use client";

import { useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { WeekDots } from "@/components/progress";
import { pluralWeeks, Rhythm } from "@/lib/progress";

/** Ритм недели: дни, серия, цель 2/3/4 и пауза на каникулы. Общий для «Пути» и итогов. */
export function RhythmCard({ rhythm, onChanged }: { rhythm: Rhythm; onChanged: () => void }) {
  const [pauseOpen, setPauseOpen] = useState(false);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function setGoal(goal: number) {
    setSaving(true);
    setMessage(null);
    try {
      await apiFetch("/api/v1/progress/settings", { method: "PATCH", body: JSON.stringify({ rhythm_goal: goal }) });
      track("rhythm_goal_changed", { from: rhythm.goal, to: goal });
      onChanged();
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : "Не получилось сохранить цель");
    } finally {
      setSaving(false);
    }
  }

  async function createPause() {
    setSaving(true);
    setMessage(null);
    try {
      await apiFetch("/api/v1/progress/rhythm/pauses", {
        method: "POST",
        body: JSON.stringify({ start_date: start, end_date: end || start }),
      });
      track("rhythm_pause_set", { start_date: start, end_date: end || start });
      setPauseOpen(false);
      setStart("");
      setEnd("");
      onChanged();
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : "Не получилось поставить паузу");
    } finally {
      setSaving(false);
    }
  }

  async function removePause(id: string) {
    try {
      await apiFetch(`/api/v1/progress/rhythm/pauses/${id}`, { method: "DELETE" });
      onChanged();
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : "Не получилось отменить паузу");
    }
  }

  const note = rhythm.streak_ended_last_week
    ? `Серия завершилась. Лучший результат — ${pluralWeeks(rhythm.best_streak)} — сохранён.`
    : rhythm.paused_now
    ? "Сейчас пауза — серия в безопасности."
    : null;

  return (
    <div className="rounded-card border border-hairline bg-card p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted">Ритм недели</p>
          <p className="mt-1 text-ink">
            <span className="font-mono text-2xl font-semibold">{rhythm.done_this_week}</span>
            <span className="font-mono text-muted"> / {rhythm.goal}</span>
            <span className="ml-2 text-sm text-muted">сессий</span>
          </p>
        </div>
        <dl className="flex gap-6 text-sm">
          <div>
            <dt className="text-muted">Серия</dt>
            <dd className="font-mono font-semibold text-ink">{pluralWeeks(rhythm.current_streak)}</dd>
          </div>
          <div>
            <dt className="text-muted">Лучшая</dt>
            <dd className="font-mono font-semibold text-ink">{pluralWeeks(rhythm.best_streak)}</dd>
          </div>
        </dl>
      </div>

      <div className="mt-5 max-w-sm">
        <WeekDots rhythm={rhythm} />
      </div>
      {note && <p className="mt-4 text-sm text-ink">{note}</p>}

      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-hairline pt-4 text-sm">
        <div className="flex items-center gap-2">
          <span className="text-muted">Цель в неделю:</span>
          {[2, 3, 4].map((g) => (
            <button
              key={g}
              disabled={saving}
              onClick={() => setGoal(g)}
              aria-pressed={rhythm.goal === g}
              className={`focus-ring h-8 w-8 rounded-md font-mono text-sm ${
                rhythm.goal === g ? "bg-indigo text-onprimary" : "border border-hairline text-ink hover:bg-paper"
              }`}
            >
              {g}
            </button>
          ))}
        </div>
        <button onClick={() => setPauseOpen((o) => !o)} className="focus-ring font-medium text-sigtext hover:underline">
          {pauseOpen ? "Скрыть" : "Поставить паузу"}
        </button>
      </div>

      {pauseOpen && (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="block text-muted mb-1">С</span>
            <input
              id="pause-start"
              type="date"
              min={rhythm.earliest_pause_start}
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className="focus-ring rounded-lg border border-hairline bg-card px-3 py-2 text-sm"
            />
          </label>
          <label className="text-sm">
            <span className="block text-muted mb-1">По</span>
            <input
              id="pause-end"
              type="date"
              min={start || rhythm.earliest_pause_start}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              className="focus-ring rounded-lg border border-hairline bg-card px-3 py-2 text-sm"
            />
          </label>
          <Button onClick={createPause} disabled={!start || saving}>
            Поставить паузу
          </Button>
          <p className="basis-full text-xs text-muted">
            Каникулы, болезнь, соревнования — причину объяснять не нужно. До 14 дней.
          </p>
        </div>
      )}

      {rhythm.pauses.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {rhythm.pauses.map((p) => (
            <li key={p.id} className="flex items-center gap-3 text-muted">
              Пауза {p.start_date} — {p.end_date}
              {new Date(p.start_date) > new Date() && (
                <button onClick={() => removePause(p.id)} className="focus-ring text-sigtext hover:underline">
                  отменить
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {message && <p className="mt-3 text-sm text-brick">{message}</p>}
    </div>
  );
}
