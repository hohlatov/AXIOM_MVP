"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { RhythmCard } from "@/components/RhythmCard";
import { Skeleton } from "@/components/Skeleton";
import { OgeForecastCard } from "@/components/OgeForecastCard";
import { DailyCard } from "@/components/DailyCard";
import { PlanCard } from "@/components/PlanCard";
import { MockCard } from "@/components/MockCard";
import { AchievementsCard } from "@/components/AchievementsCard";
import { RecapCard } from "@/components/RecapCard";
import { RemindersCard } from "@/components/RemindersCard";
import { ParentCard } from "@/components/ParentCard";
import { InviteCard } from "@/components/InviteCard";
import { ClassCard } from "@/components/ClassCard";
import { RailCard, WithRail } from "@/components/WithRail";
import { XpBar } from "@/components/progress";
import { browserTimezone, Progress, Rhythm } from "@/lib/progress";
import {
  Goal, lessonHref, PathData, PathStep, PLACEMENT_LABELS, STEP_STATUS_LABELS, StepStatus,
} from "@/lib/learning";

/**
 * «Путь» — главный экран (шаг 03): ступени-темы сверху вниз, у каждой статус и
 * причина. Подсвечена одна — «начать здесь»; открыть можно любую, даже закрытую.
 */
export default function PathPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const router = useRouter();
  const [path, setPath] = useState<PathData | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showRhythm, setShowRhythm] = useState(false);

  const load = useCallback(async () => {
    try {
      const goal = await apiFetch<Goal>("/api/v1/progress/goal");
      if (!goal.goal_set) {
        router.replace("/goal");
        return;
      }
      const [p, pr, r] = await Promise.all([
        apiFetch<PathData>("/api/v1/path"),
        apiFetch<Progress>("/api/v1/progress/me"),
        apiFetch<Rhythm>("/api/v1/progress/rhythm"),
      ]);
      setPath(p);
      setProgress(pr);
      setRhythm(r);
      setError(null);
      const tz = browserTimezone();
      if (tz && tz !== pr.timezone) {
        apiFetch("/api/v1/progress/settings", { method: "PATCH", body: JSON.stringify({ timezone: tz }) }).catch(() => {});
      }
    } catch {
      setError("Не получилось загрузить путь. Обнови страницу через минуту.");
    }
  }, [router]);

  useEffect(() => {
    if (!user) return;
    track("path_viewed");
    load();
  }, [user, load]);

  if (authLoading || !user) return null;

  const recommended = path?.steps.find((s) => s.topic === path.recommended_topic) ?? null;
  const mastered = path?.steps.filter((s) => s.status === "mastered").length ?? 0;
  const reviewDue = path?.steps.filter((s) => s.status === "review_due") ?? [];

  // Правая панель (на узких экранах — под путём): прогноз ОГЭ, ритм недели, быстрые переходы.
  const rail = path && (
    <>
      <OgeForecastCard compact />
      {rhythm && (
        <div className="hidden xl:block">
          <RhythmCard rhythm={rhythm} onChanged={load} />
        </div>
      )}
      <ClassCard />
      <RemindersCard />
      <ParentCard />
      <InviteCard />
      <RailCard title="Быстро">
        <ul className="space-y-1 text-sm">
          <li>
            <Link href="/mistakes" className="focus-ring flex items-center justify-between rounded-lg px-2 py-2 hover:bg-paper">
              <span className="text-ink">Журнал ошибок</span>
              <span className="font-mono text-xs text-muted">{progress?.open_mistakes ? `в работе: ${progress.open_mistakes}` : "пусто"}</span>
            </Link>
          </li>
          <li>
            <Link href="/skills" className="focus-ring flex items-center justify-between rounded-lg px-2 py-2 hover:bg-paper">
              <span className="text-ink">Навыки</span>
              <span className="text-xs text-muted">любой номер ОГЭ</span>
            </Link>
          </li>
          <li>
            <Link href="/oge" className="focus-ring flex items-center justify-between rounded-lg px-2 py-2 hover:bg-paper">
              <span className="text-ink">Вариант ОГЭ</span>
              <span className="text-xs text-muted">25 заданий</span>
            </Link>
          </li>
        </ul>
      </RailCard>
    </>
  );

  return (
    <Shell>
      <WithRail rail={rail} label="Панель пути" mainClassName="max-w-3xl xl:max-w-none">
        {progress && rhythm && (
          <section className="flex flex-wrap items-center gap-x-8 gap-y-3 rounded-card border border-hairline bg-card px-5 py-4">
            <div className="min-w-[180px] flex-1">
              <p className="text-xs text-muted">
                Уровень <span className="font-mono font-semibold text-ink">{progress.level}</span>
              </p>
              <div className="mt-1.5">
                <XpBar into={progress.xp_into_level} next={progress.xp_for_next_level} />
              </div>
            </div>
            <button onClick={() => setShowRhythm((v) => !v)} className="focus-ring text-left" aria-expanded={showRhythm}>
              <p className="text-xs text-muted">Неделя</p>
              <p className="font-mono text-ink">
                <span className="font-semibold">{rhythm.done_this_week}</span> из {rhythm.goal}
              </p>
            </button>
            <Link href="/mistakes" className="focus-ring">
              <p className="text-xs text-muted">Ошибки</p>
              <p className="font-mono text-ink">{progress.open_mistakes}</p>
            </Link>
          </section>
        )}
        <DailyCard />
        <PlanCard />
        <RecapCard />
        <AchievementsCard />
        <MockCard />
        {showRhythm && rhythm && (
          <div className="mt-3 xl:hidden">
            <RhythmCard rhythm={rhythm} onChanged={load} />
          </div>
        )}

        {error && <p className="mt-8 text-sm text-brick">{error}</p>}
        {!path && !error && <div className="mt-5 space-y-3"><Skeleton lines={3} /><Skeleton lines={5} /></div>}

        {path && (
          <>
            {recommended ? (
              <section className="relative mt-5 overflow-hidden rounded-card border border-indigo/40 bg-card p-6">
                <div className="absolute inset-0 bg-dot-grid opacity-40 pointer-events-none" />
                <div className="relative">
                  <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Начать здесь</p>
                  <p className="mt-2 font-display font-bold text-xl text-ink">{recommended.topic}</p>
                  <p className="mt-1 text-sm text-muted">
                    {recommended.reason} · ~{recommended.minutes} минут
                  </p>
                  <Link
                    href={lessonHref(recommended.topic, recommended.status === "review_due" ? "review" : "lesson")}
                    className="focus-ring mt-4 inline-flex rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover"
                  >
                    {recommended.status === "in_progress"
                      ? "Продолжить"
                      : recommended.status === "review_due"
                      ? "Повторить за 5 минут"
                      : "Открыть занятие"}
                  </Link>
                </div>
              </section>
            ) : (
              <section className="mt-5 rounded-card border border-hairline bg-card p-6">
                <p className="font-display font-bold text-lg text-ink">Все ступени освоены</p>
                <p className="mt-1 text-sm text-muted">Можно перепройти любую тему или потренироваться в свободной практике.</p>
              </section>
            )}

            {path.placement.state !== "done" && (
              <Link
                href="/placement"
                className="focus-ring mt-3 flex items-center justify-between gap-4 rounded-card border border-hairline bg-card px-5 py-4 hover:bg-paper"
              >
                <span>
                  <span className="block text-sm font-semibold text-ink">
                    {path.placement.state === "in_progress" ? "Продолжить диагностику" : "Разметить весь путь за 10 минут"}
                  </span>
                  <span className="block text-sm text-muted">
                    {path.placement.state === "in_progress"
                      ? `Осталось заданий: ${path.placement.total - path.placement.answered}`
                      : "Короткая диагностика покажет, что уже получается и где быстрее всего появятся баллы"}
                  </span>
                </span>
                <span aria-hidden="true" className="text-sigtext">→</span>
              </Link>
            )}

            {reviewDue.length > 0 && (
              <section className="mt-3 rounded-card border border-amber/40 bg-amber-soft px-5 py-4" aria-label="Что повторить">
                <p className="text-sm font-semibold text-ink">Пора повторить: {reviewDue.length}</p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {reviewDue.map((s) => (
                    <li key={s.topic}>
                      <Link
                        href={lessonHref(s.topic, "review")}
                        className="focus-ring inline-flex min-h-11 items-center gap-2 rounded-lg border border-hairline bg-card px-3 text-sm text-ink hover:bg-paper"
                      >
                        {s.topic} <span className="font-mono text-xs text-muted">5 мин</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <section className="mt-8">
              <div className="flex items-baseline justify-between gap-2">
                <h1 className="font-display font-bold text-lg text-ink">Путь · математика</h1>
                <span className="text-xs text-muted">{path.exam_hint}</span>
              </div>
              <div className="mt-3 flex items-center gap-3" role="img" aria-label={`Освоено тем: ${mastered} из ${path.steps.length}`}>
                <div className="flex flex-1 gap-1" aria-hidden="true">
                  {path.steps.map((s) => (
                    <span
                      key={s.topic}
                      className={`h-1.5 flex-1 rounded-full ${
                        s.status === "mastered" ? "bg-sigtext" : s.status === "in_progress" ? "bg-sigtext/40" : "bg-hairline"
                      }`}
                    />
                  ))}
                </div>
                <span className="font-mono text-xs text-muted">{mastered} из {path.steps.length}</span>
              </div>
              <ol className="mt-4 space-y-2">
                {path.steps.map((s) => (
                  <StepRow key={s.topic} step={s} highlighted={s.topic === path.recommended_topic} />
                ))}
              </ol>
            </section>

          </>
        )}
      </WithRail>
    </Shell>
  );
}

const STATUS_STYLES: Record<StepStatus, string> = {
  locked: "border-dashed border-hairline text-muted",
  available: "border-hairline text-ink",
  in_progress: "border-indigo text-sigtext",
  mastered: "border-indigo bg-indigo text-onprimary",
  review_due: "border-amber text-amber",
};

function StepRow({ step, highlighted }: { step: PathStep; highlighted: boolean }) {
  const mode = step.status === "review_due" ? "review" : "lesson";
  return (
    <li>
      <Link
        href={lessonHref(step.topic, mode)}
        className={`focus-ring flex items-center gap-4 rounded-card border bg-card px-4 py-3 hover:bg-paper ${
          highlighted ? "border-indigo/50" : "border-hairline"
        }`}
      >
        <span
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 font-mono text-sm ${STATUS_STYLES[step.status]}`}
          aria-hidden="true"
        >
          {step.status === "mastered" ? "✓" : step.order}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-baseline gap-x-2">
            <span className={`font-medium ${step.status === "locked" ? "text-muted" : "text-ink"}`}>{step.topic}</span>
            <span className="text-xs text-muted">{STEP_STATUS_LABELS[step.status]}</span>
            {step.placement && step.status === "available" && (
              <span className="text-xs text-muted">· по диагностике: {PLACEMENT_LABELS[step.placement]}</span>
            )}
          </span>
          <span className="block truncate text-sm text-muted">{step.reason}</span>
        </span>
        <span className="text-xs text-muted">~{step.minutes} мин</span>
      </Link>
    </li>
  );
}
