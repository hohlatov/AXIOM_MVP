"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Onboarding } from "@/components/Onboarding";
import { Button } from "@/components/ui";
import { MasteryBar, ReviewDot, StateBadge, WeekDots, XpBar } from "@/components/progress";
import {
  browserTimezone,
  pluralSessions,
  pluralWeeks,
  Progress,
  Rhythm,
  Session,
  SkillMapTopic,
  SUBJECT_LABELS,
} from "@/lib/progress";

/**
 * «Сегодня» — главный экран ученика (S03, docs/product/user-scenarios/02-scenarios-core.md).
 * Раньше прогресс здесь брался из диагностики-заглушки (всегда одинаковый) —
 * теперь всё строится на реальных данных: ритм недели, уровень, карта навыков.
 */
export default function DashboardPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const [progress, setProgress] = useState<Progress | null>(null);
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const [activeSession, setActiveSession] = useState<Session | null>(null);
  const [skillMap, setSkillMap] = useState<Record<string, SkillMapTopic[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [p, r, s, ...maps] = await Promise.all([
        apiFetch<Progress>("/api/v1/progress/me"),
        apiFetch<Rhythm>("/api/v1/progress/rhythm"),
        apiFetch<Session | null>("/api/v1/sessions/current"),
        ...Object.keys(SUBJECT_LABELS).map((subject) =>
          apiFetch<SkillMapTopic[]>(`/api/v1/trainer/skill-map?subject=${subject}`)
        ),
      ]);
      setProgress(p);
      setRhythm(r);
      setActiveSession(s);
      setSkillMap(Object.fromEntries(Object.keys(SUBJECT_LABELS).map((subject, i) => [subject, maps[i]])));
      setError(null);

      // Граница дня и недели — по поясу ученика. Синхронизируем молча, если браузер знает пояс точнее.
      const tz = browserTimezone();
      if (tz && tz !== p.timezone) {
        apiFetch<Progress>("/api/v1/progress/settings", { method: "PATCH", body: JSON.stringify({ timezone: tz }) })
          .then(() => apiFetch<Rhythm>("/api/v1/progress/rhythm"))
          .then(setRhythm)
          .catch(() => {});
      }
    } catch {
      setError("Не получилось загрузить данные. Обнови страницу через минуту.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    track("dashboard_viewed");
    load();
  }, [user, load]);

  if (authLoading || !user) return null;

  return (
    <Shell>
      <Onboarding userId={user.id} />
      <h1 className="font-display font-extrabold text-2xl text-ink">Сегодня</h1>
      <p className="mt-1 text-sm text-muted">
        {user.grade ? `${user.grade} класс · ` : ""}подготовка к ОГЭ
      </p>

      {loading ? (
        <p className="mt-8 text-sm text-muted">Загрузка…</p>
      ) : error ? (
        <p className="mt-8 text-sm text-brick">{error}</p>
      ) : (
        <>
          <section className="mt-6 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <SessionCard active={activeSession} rhythm={rhythm} />
            {progress && <LevelCard progress={progress} />}
          </section>

          {rhythm && (
            <section className="mt-4">
              <RhythmCard rhythm={rhythm} onChanged={load} />
            </section>
          )}

          <section className="mt-8">
            <h2 className="font-display font-bold text-lg text-ink">Карта навыков</h2>
            <p className="mt-1 text-sm text-muted">
              Меняется после каждого ответа. «Освоено» — когда тема держится и через неделю.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {Object.entries(SUBJECT_LABELS).map(([subject, label]) => {
                const topics = skillMap[subject] ?? [];
                if (!topics.length) return null;
                return (
                  <div key={subject} className="rounded-card border border-hairline bg-card p-5">
                    <p className="text-sm font-medium text-ink">{label}</p>
                    <ul className="mt-3 space-y-3">
                      {topics.map((t) => (
                        <li key={t.topic}>
                          <div className="flex items-center justify-between gap-2 text-xs">
                            <span className="text-ink">{t.topic}</span>
                            <span className="flex items-center gap-2">
                              {t.review_due && <ReviewDot />}
                              <StateBadge state={t.state} />
                            </span>
                          </div>
                          <div className="mt-1.5">
                            <MasteryBar ability={t.ability_score} />
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="mt-8 grid gap-3 sm:grid-cols-3">
            <Link
              href="/mistakes"
              className="focus-ring rounded-card border border-hairline bg-card p-4 hover:bg-paper"
            >
              <p className="text-sm font-semibold text-ink">Журнал ошибок</p>
              <p className="mt-1 text-sm text-muted">
                {progress?.open_mistakes ? `В работе: ${progress.open_mistakes}` : "Сейчас ничего не ждёт разбора"}
              </p>
            </Link>
            <Link href="/trainer" className="focus-ring rounded-card border border-hairline bg-card p-4 hover:bg-paper">
              <p className="text-sm font-semibold text-ink">Свободная практика</p>
              <p className="mt-1 text-sm text-muted">Любой предмет, без плана. XP идёт, в ритм не засчитывается</p>
            </Link>
            <Link href="/diagnostics" className="focus-ring rounded-card border border-hairline bg-card p-4 hover:bg-paper">
              <p className="text-sm font-semibold text-ink">Диагностика</p>
              <p className="mt-1 text-sm text-muted">Пока в упрощённой версии</p>
            </Link>
          </section>
        </>
      )}
    </Shell>
  );
}

function SessionCard({ active, rhythm }: { active: Session | null; rhythm: Rhythm | null }) {
  const left = rhythm ? Math.max(0, rhythm.goal - rhythm.done_this_week) : 0;
  return (
    <div className="relative overflow-hidden rounded-card border border-hairline bg-card p-6">
      <div className="absolute inset-0 bg-dot-grid opacity-40 pointer-events-none" />
      <div className="relative">
        <p className="text-xs font-medium uppercase tracking-wide text-indigo">План AXIOM · математика</p>
        <p className="mt-2 font-display font-bold text-xl text-ink">
          {active ? "Сессия ждёт тебя" : "Сессия на 30–40 минут"}
        </p>
        <p className="mt-1 text-sm text-muted">
          {active
            ? `Сделано заданий: ${active.progress.warmup.done + active.progress.focus.done + active.progress.fix.done}. Можно продолжить с того же места.`
            : "Разминка на повторение, фокус на одной теме, работа над ошибками и итог: что выросло."}
        </p>
        {rhythm && !active && (
          <p className="mt-3 text-sm text-ink">
            {left > 0
              ? `Ещё ${pluralSessions(left)} — и неделя в ритме.`
              : "Неделя уже в ритме. Ещё одна сессия — просто плюс к навыкам."}
          </p>
        )}
        <Link
          href="/session"
          className="focus-ring mt-4 inline-flex rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-hover"
        >
          {active ? "Продолжить сессию" : "Начать сессию"}
        </Link>
        <p className="mt-3 text-xs text-muted">
          По русскому языку сессии появятся, когда в банке станет больше заданий. Пока — в свободной практике.
        </p>
      </div>
    </div>
  );
}

function LevelCard({ progress }: { progress: Progress }) {
  return (
    <div className="rounded-card border border-hairline bg-card p-6">
      <p className="text-sm font-medium text-muted">Уровень</p>
      <p className="mt-1 font-mono text-4xl font-semibold text-ink">{progress.level}</p>
      <div className="mt-4">
        <XpBar into={progress.xp_into_level} next={progress.xp_for_next_level} />
      </div>
      <p className="mt-2 font-mono text-xs text-muted">
        {progress.xp_into_level} / {progress.xp_for_next_level} XP до уровня {progress.level + 1}
      </p>
      <p className="mt-3 text-xs text-muted leading-relaxed">
        Уровень показывает, сколько ты вложил. Больше всего XP дают исправленные ошибки.
      </p>
    </div>
  );
}

function RhythmCard({ rhythm, onChanged }: { rhythm: Rhythm; onChanged: () => void }) {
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
      track("rhythm_goal_changed", { from: rhythm.next_week_goal, to: goal });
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

  const note = rhythm.shield_used_last_week
    ? "Прошлая неделя была неполной — щит сохранил серию."
    : rhythm.streak_ended_last_week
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
          <div>
            <dt className="text-muted" title="Щит автоматически сохраняет серию, если неделя вышла неполной. Даётся за каждые 4 недели в ритме">
              Щиты
            </dt>
            <dd className="font-mono font-semibold text-ink">{rhythm.shields}</dd>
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
              aria-pressed={rhythm.next_week_goal === g}
              className={`focus-ring h-8 w-8 rounded-md font-mono text-sm ${
                rhythm.next_week_goal === g ? "bg-indigo text-white" : "border border-hairline text-ink hover:bg-paper"
              }`}
            >
              {g}
            </button>
          ))}
          {rhythm.next_week_goal !== rhythm.goal && (
            <span className="text-xs text-muted">со следующей недели</span>
          )}
        </div>
        <button onClick={() => setPauseOpen((o) => !o)} className="focus-ring font-medium text-indigo hover:underline">
          {pauseOpen ? "Скрыть" : "Поставить паузу"}
        </button>
        <span className="text-xs text-muted">Осталось дней паузы в четверти: {rhythm.pause_days_left_this_quarter}</span>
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
              className="focus-ring rounded-lg border border-hairline bg-white px-3 py-2 text-sm"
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
              className="focus-ring rounded-lg border border-hairline bg-white px-3 py-2 text-sm"
            />
          </label>
          <Button onClick={createPause} disabled={!start || saving}>
            Поставить паузу
          </Button>
          <p className="basis-full text-xs text-muted">
            Каникулы, болезнь, соревнования — причину объяснять не нужно. До 14 дней за четверть.
          </p>
        </div>
      )}

      {rhythm.pauses.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {rhythm.pauses.map((p) => (
            <li key={p.id} className="flex items-center gap-3 text-muted">
              Пауза {p.start_date} — {p.end_date}
              {new Date(p.start_date) > new Date() && (
                <button onClick={() => removePause(p.id)} className="focus-ring text-indigo hover:underline">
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
