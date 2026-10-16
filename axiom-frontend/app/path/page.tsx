"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { claimPending } from "@/lib/claims";
import { Skeleton } from "@/components/Skeleton";
import { PlanCard, type Plan } from "@/components/PlanCard";
import { MockCard } from "@/components/MockCard";
import { AchievementsCard } from "@/components/AchievementsCard";
import { RecapCard } from "@/components/RecapCard";
import { PENDING_JOIN_KEY } from "@/components/ClassCard";
import { browserTimezone, Progress, Rhythm } from "@/lib/progress";
import type { Daily } from "@/lib/daily";
import {
  Goal, lessonHref, PathData, PathStep, PLACEMENT_LABELS, STEP_STATUS_LABELS, StepStatus,
} from "@/lib/learning";

type Forecast = { forecast: number | null; max_points: number; sample: number; min_sample: number };

/**
 * Главная (макет «новая главная», одобрен 16.10.2026): один экран — одна главная кнопка.
 *
 * - Новичок (ещё ничего не решал и не начинал проверку уровня): приветствие, «Узнать свой уровень», три строки
 *   «как это работает». Остальное появится, когда будет что показать.
 * - Обычный день: «На сегодня» — одно действие, которое выбираем сами (проверка уровня → пятиминутка → повторение →
 *   следующая тема), три числа и свёрнутые строки: план недели, темы по порядку, ошибки, пробник.
 * Класс, родители, напоминания, друзья, уровень — в «Профиле» (/account).
 */
export default function HomePage() {
  const { user, loading: authLoading } = useRequireAuth();
  const router = useRouter();
  const [path, setPath] = useState<PathData | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const [daily, setDaily] = useState<Daily | null>(null);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [classInvite, setClassInvite] = useState(false);   // пришёл по ссылке учителя — вступление в профиле
  useEffect(() => {
    try { setClassInvite(Boolean(localStorage.getItem(PENDING_JOIN_KEY))); } catch { /* — */ }
  }, []);

  const load = useCallback(async () => {
    try {
      const goal = await apiFetch<Goal>("/api/v1/progress/goal");
      if (!goal.goal_set) {
        router.replace("/goal");
        return;
      }
      await claimPending();     // ответы теста и код друга — до плана и прогноза, чтобы они уже их учли
      const [p, pr, r] = await Promise.all([
        apiFetch<PathData>("/api/v1/path"),
        apiFetch<Progress>("/api/v1/progress/me"),
        apiFetch<Rhythm>("/api/v1/progress/rhythm"),
      ]);
      setPath(p);
      setProgress(pr);
      setRhythm(r);
      setError(null);
      apiFetch<Daily>("/api/v1/daily").then(setDaily).catch(() => setDaily(null));
      apiFetch<Forecast>("/api/v1/progress/oge-forecast").then(setForecast).catch(() => setForecast(null));
      apiFetch<Plan>("/api/v1/progress/plan").then(setPlan).catch(() => setPlan(null));
      const tz = browserTimezone();
      if (tz && tz !== pr.timezone) {
        apiFetch("/api/v1/progress/settings", { method: "PATCH", body: JSON.stringify({ timezone: tz }) }).catch(() => {});
      }
    } catch {
      setError("Не получилось загрузить. Обнови страницу через минуту.");
    }
  }, [router]);

  useEffect(() => {
    if (!user) return;
    track("path_viewed");
    load();
  }, [user, load]);

  if (authLoading || !user) return null;

  const loading = !path || !progress;
  const newcomer = !loading && path.placement.state === "none" && !progress.has_answers;
  const recommended = path?.steps.find((s) => s.topic === path.recommended_topic) ?? null;

  return (
    <Shell>
      <div className="mx-auto max-w-2xl">
        <p className="text-sm text-muted first-letter:uppercase">
          {new Date().toLocaleDateString("ru-RU", { weekday: "long", day: "numeric", month: "long" })}
        </p>
        <h1 className="mt-1 font-display text-[28px] font-bold leading-tight text-ink sm:text-3xl">
          {loading ? "Привет!" : newcomer ? "Привет! Давай знакомиться" : "Привет! Продолжаем"}
        </h1>

        {classInvite && (
          <Link href="/account#class" className="focus-ring mt-4 flex min-h-14 items-center justify-between gap-3 rounded-card border border-indigo/40 bg-indigo-soft px-4 py-3 text-base text-sigtext">
            <span>Тебя пригласили в класс — нажми, чтобы вступить</span>
            <span aria-hidden="true">→</span>
          </Link>
        )}
        {error && <p className="mt-6 text-base text-brick">{error}</p>}
        {loading && !error && <div className="mt-6 space-y-3"><Skeleton lines={3} /><Skeleton lines={4} /></div>}

        {!loading && newcomer && <Newcomer skipHref={recommended ? lessonHref(recommended.topic, "lesson") : "/daily"} />}

        {!loading && !newcomer && (
          <>
            <TodayCard path={path} daily={daily} recommended={recommended} />
            <section aria-label="Мой прогресс" className="mt-4 grid grid-cols-3 gap-2.5">
              <Tile value={daily ? String(daily.streak) : "—"} label={daily?.streak === 1 ? "день подряд" : "дней подряд"} tone="text-amber" />
              <Tile value={rhythm ? `${rhythm.done_this_week} из ${rhythm.goal}` : "—"} label="занятий на неделе" />
              <Link href="/training" className="focus-ring rounded-card">
                <Tile value={forecast?.forecast != null ? String(forecast.forecast) : "—"} tone="text-sigtext"
                      label={forecast?.forecast != null ? `баллов ОГЭ из ${forecast.max_points}` : "прогноз — после 10 заданий"} />
              </Link>
            </section>

            <AchievementsCard onlyNew />
            <RecapCard />

            <div className="mt-4 overflow-hidden rounded-card border border-hairline bg-card">
              <Row title="Мой план на неделю"
                   hint={plan ? `задания ${plan.focus.map((f) => `№${f.number}`).join(", ")}` : "три задания, где быстрее прибавить баллы"}>
                <PlanCard plan={plan} />
              </Row>
              <Row title="Темы по порядку" hint={`пройдено ${path.steps.filter((s) => s.status === "mastered").length} из ${path.steps.length}`}>
                <Topics path={path} />
              </Row>
              {progress.open_mistakes > 0 && (
                <Link href="/mistakes" className="focus-ring flex min-h-[60px] items-center gap-3 border-t border-hairline px-4 hover:bg-paper">
                  <span className="flex-1">
                    <span className="block text-base font-medium text-ink">Повторить ошибки</span>
                    <span className="block text-sm text-muted">разобрать и закрыть похожим заданием</span>
                  </span>
                  <span className="rounded-full bg-amber-soft px-2.5 py-0.5 font-mono text-sm text-amber">{progress.open_mistakes}</span>
                </Link>
              )}
            </div>
            <MockCard />
          </>
        )}
      </div>
    </Shell>
  );
}

function Newcomer({ skipHref }: { skipHref: string }) {
  return (
    <>
      <p className="mt-3 text-[17px] leading-relaxed text-muted">
        Сначала короткая проверка — узнаем, что ты уже умеешь. Оценок за неё нет.
      </p>
      <section aria-label="Первый шаг" className="mt-6 rounded-[20px] border border-indigo/40 bg-card p-5 sm:p-6">
        <p className="text-xs font-semibold uppercase tracking-wider text-sigtext">Твой первый шаг</p>
        <p className="mt-2 text-[22px] font-bold text-ink">Узнать свой уровень</p>
        <p className="mt-1.5 text-base leading-relaxed text-muted">
          10 минут · 14 заданий. Не знаешь ответ — жми «Не знаю», это нормально.
        </p>
        <Link href="/placement" onClick={() => track("recommendation_clicked", { action: "placement", newcomer: true })}
              className="focus-ring mt-5 grid min-h-14 place-items-center rounded-xl bg-indigo text-lg font-bold text-onprimary hover:bg-indigo-hover">
          Начать
        </Link>
      </section>
      <section aria-labelledby="how-h" className="mt-7">
        <h2 id="how-h" className="text-[17px] font-semibold text-ink">Как это работает</h2>
        <ol className="mt-3 space-y-3">
          {["Проверяем уровень — и строим план именно для тебя", "Каждый день — одно занятие на 5 минут",
            "Ошибся — объясним и напомним повторить"].map((t, i) => (
            <li key={t} className="flex items-start gap-3.5">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-raised font-mono text-sm text-sigtext">{i + 1}</span>
              <span className="pt-1 text-base leading-snug text-ink">{t}</span>
            </li>
          ))}
        </ol>
      </section>
      <p className="mt-6 text-center">
        <Link href={skipHref} className="focus-ring inline-block rounded-md px-3 py-3 text-[15px] text-muted underline-offset-4 hover:text-ink hover:underline">
          Пропустить проверку
        </Link>
      </p>
    </>
  );
}

/** «На сегодня»: одно действие. Порядок — продолжить проверку уровня, пятиминутка, повторение, следующая тема. */
function TodayCard({ path, daily, recommended }: { path: PathData; daily: Daily | null; recommended: PathStep | null }) {
  const review = path.steps.find((s) => s.status === "review_due") ?? null;
  let action: { kind: string; title: string; hint: string; href: string; button: string };
  if (path.placement.state === "in_progress") {
    action = { kind: "placement", title: "Проверка уровня", href: "/placement", button: "Продолжить",
               hint: `осталось заданий: ${path.placement.total - path.placement.answered}` };
  } else if (daily && !daily.completed) {
    action = { kind: "daily", title: "Пятиминутка", href: "/daily", button: daily.done ? "Продолжить" : "Начать занятие",
               hint: daily.done ? `решено ${daily.done} из ${daily.tasks.length} — осталось немного` : "5 заданий · около 5 минут" };
  } else if (review) {
    action = { kind: "review", title: `Повторение: ${review.topic}`, href: lessonHref(review.topic, "review"),
               button: "Повторить", hint: "около 5 минут — чтобы тема не забылась" };
  } else if (recommended) {
    action = { kind: "lesson", title: recommended.topic, href: lessonHref(recommended.topic, "lesson"),
               button: recommended.status === "in_progress" ? "Продолжить" : "Начать занятие", hint: `${recommended.reason} · ~${recommended.minutes} мин` };
  } else {
    action = { kind: "variant", title: "Полный вариант ОГЭ", href: "/oge", button: "Начать вариант",
               hint: "все темы пройдены — проверь себя на экзамене целиком" };
  }
  return (
    <section aria-label="На сегодня" className="mt-5 rounded-[20px] border border-indigo/40 bg-card p-5 sm:p-6">
      <p className="text-xs font-semibold uppercase tracking-wider text-sigtext">На сегодня</p>
      {daily?.completed && action.kind !== "placement" && (
        <p className="mt-2 text-sm text-teal">Пятиминутка на сегодня решена ✓ Можно ещё:</p>
      )}
      <p className="mt-2 text-[22px] font-bold leading-snug text-ink">{action.title}</p>
      <p className="mt-1 text-base text-muted">{action.hint}</p>
      <Link href={action.href} onClick={() => track("recommendation_clicked", { action: action.kind })}
            className="focus-ring mt-5 grid min-h-14 place-items-center rounded-xl bg-indigo text-lg font-bold text-onprimary hover:bg-indigo-hover sm:inline-grid sm:px-10">
        {action.button}
      </Link>
    </section>
  );
}

function Tile({ value, label, tone = "text-ink" }: { value: string; label: string; tone?: string }) {
  return (
    <div className="h-full rounded-card bg-card px-3 py-3.5">
      <p className={`font-mono text-2xl font-semibold ${tone}`}>{value}</p>
      <p className="mt-1 text-[13px] leading-snug text-muted">{label}</p>
    </div>
  );
}

/** Свёрнутая строка: заголовок и подсказка, по нажатию раскрывается. */
function Row({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <details className="group border-t border-hairline first:border-t-0">
      <summary className="focus-ring flex min-h-[60px] cursor-pointer list-none items-center gap-3 px-4 hover:bg-paper [&::-webkit-details-marker]:hidden">
        <span className="flex-1">
          <span className="block text-base font-medium text-ink">{title}</span>
          <span className="block text-sm text-muted">{hint}</span>
        </span>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
             aria-hidden="true" className="text-muted transition-transform group-open:rotate-90"><path d="M9 6l6 6-6 6" /></svg>
      </summary>
      <div className="px-4 pb-4">{children}</div>
    </details>
  );
}

const STATUS_STYLES: Record<StepStatus, string> = {
  locked: "border-dashed border-hairline text-muted",
  available: "border-hairline text-ink",
  in_progress: "border-indigo text-sigtext",
  mastered: "border-indigo bg-indigo text-onprimary",
  review_due: "border-amber text-amber",
};

/** Семь тем ОГЭ по порядку; открыть можно любую, даже закрытую. */
function Topics({ path }: { path: PathData }) {
  return (
    <ol aria-label="Темы по порядку" className="space-y-2">
      {path.steps.map((s) => (
        <li key={s.topic}>
          <Link href={lessonHref(s.topic, s.status === "review_due" ? "review" : "lesson")}
                className={`focus-ring flex items-center gap-3.5 rounded-xl border bg-card px-3.5 py-3 hover:bg-paper ${
                  s.topic === path.recommended_topic ? "border-indigo/50" : "border-hairline"}`}>
            <span aria-hidden="true"
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 font-mono text-sm ${STATUS_STYLES[s.status]}`}>
              {s.status === "mastered" ? "✓" : s.order}
            </span>
            <span className="min-w-0 flex-1">
              <span className={`block text-base font-medium ${s.status === "locked" ? "text-muted" : "text-ink"}`}>{s.topic}</span>
              <span className="block text-sm text-muted">
                {STEP_STATUS_LABELS[s.status]}
                {s.placement && s.status === "available" ? ` · по проверке: ${PLACEMENT_LABELS[s.placement]}` : ""}
                {` · ~${s.minutes} мин`}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ol>
  );
}
