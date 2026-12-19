"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/Shell";
import { useHelpEnabled, useRequireAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { claimPending } from "@/lib/claims";
import { Skeleton } from "@/components/Skeleton";
import { PlanCard, type Plan } from "@/components/PlanCard";
import { MockCard } from "@/components/MockCard";
import { AchievementsCard } from "@/components/AchievementsCard";
import { RecapCard } from "@/components/RecapCard";
import { coinsText, plural, useGame, type Game } from "@/lib/game";
import { Bar, Icon, LevelBar, UserAvatar } from "@/components/game/parts";
import { QuestList } from "@/components/game/QuestList";
import { PENDING_JOIN_KEY } from "@/components/ClassCard";
import { browserTimezone, Progress, Rhythm } from "@/lib/progress";
import type { Daily } from "@/lib/daily";
import { MathText } from "@/components/MathText";
import { capital, type Recommendation } from "@/lib/topicLessons";
import {
  Goal, lessonHref, PathData, PathStep, PLACEMENT_LABELS, STEP_STATUS_LABELS, StepStatus,
} from "@/lib/learning";

type Forecast = { forecast: number | null; max_points: number; sample: number; min_sample: number };

/**
 * Главная — раскладка Валентины (components/HomePage.jsx), содержание наше.
 *
 * - Новичок (ещё ничего не решал и не начинал проверку уровня): «Узнать свой уровень» и три строки «как это работает».
 * - Обычный день: «На сегодня» — одно действие, которое выбираем сами (проверка уровня → пятиминутка → повторение →
 *   следующая тема), быстрые переходы, прогресс, план недели. Справа — задания дня, итог дня, ближайшее достижение.
 */
export default function HomePage() {
  const { user, loading: authLoading } = useRequireAuth();
  const router = useRouter();
  const game = useGame();
  const [path, setPath] = useState<PathData | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const [daily, setDaily] = useState<Daily | null>(null);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const help = useHelpEnabled();
  const [lessons, setLessons] = useState<Recommendation | null | undefined>(undefined);     // null — раздел «Уроки» закрыт или недоступен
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
      if (help) apiFetch<Recommendation>("/api/v1/topic-lessons").then(setLessons).catch(() => setLessons(null)); else setLessons(null);
      apiFetch<Plan>("/api/v1/progress/plan").then(setPlan).catch(() => setPlan(null));
      const tz = browserTimezone();
      if (tz && tz !== pr.timezone) {
        apiFetch("/api/v1/progress/settings", { method: "PATCH", body: JSON.stringify({ timezone: tz }) }).catch(() => {});
      }
    } catch {
      setError("Не получилось загрузить. Обнови страницу через минуту.");
    }
  }, [router, help]);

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
      <section className="homePage">
        <Hero newcomer={newcomer} />

        {classInvite && (
          <Link href="/account#class" className="gb homeCallout">
            <Icon name="user" size={28} /><span>Тебя пригласили в класс. Нажми, чтобы вступить</span><Icon name="arrow" size={18} />
          </Link>
        )}
        {error && <p role="alert" className="text-base text-brick">{error}</p>}
        {loading && !error && <div className="space-y-3"><Skeleton lines={3} /><Skeleton lines={4} /></div>}
        {!loading && (
          <div className="homeGrid">
            <div className="homeMain">
              {newcomer ? <Newcomer skipHref={help ? "/lessons" : recommended ? lessonHref(recommended.topic, "lesson") : "/daily"} /> : (
                <>
                  {lessons === undefined ? <div className="homeLesson profileCard"><Skeleton lines={3} label="Подбираю урок по твоим результатам" /></div>
                    : lessons && path.placement.state !== "in_progress" ? <LessonCard data={lessons} />
                    : <TodayCard path={path} daily={daily} recommended={recommended} />}
                  <QuickLinks mistakes={progress.open_mistakes} />
                  {lessons && daily && !daily.completed && (
                    <article className="homeCallout">
                      <Icon name="calendar" size={28} />
                      <div><b>Пятиминутка</b><small>{daily.done ? `Решено ${daily.done} из ${daily.tasks.length}, осталось немного.` : "5 заданий на сегодня, около 5 минут."}</small></div>
                      <Link href="/daily" className="gb">{daily.done ? "Продолжить" : "Начать"}</Link>
                    </article>
                  )}
                  {path.placement.state === "none" && (
                    <article className="homeCallout">
                      <Icon name="compass" size={28} />
                      <div><b>Узнай свой стартовый уровень</b><small>20–25 минут по заданиям 6–19 — и уроки будут подбираться точнее.</small></div>
                      <Link href="/placement" className="gb primary">Пройти</Link>
                    </article>
                  )}
                  <section aria-label="Мой прогресс" className="grid grid-cols-2 gap-3">
                    <Tile value={rhythm ? `${rhythm.done_this_week} из ${rhythm.goal}` : "—"} label="занятий на неделе" />
                    <Link href="/me" className="rounded-card">
                      <Tile value={forecast?.forecast != null ? String(forecast.forecast) : "—"} tone="text-sigtext"
                            label={forecast?.forecast != null ? `баллов ОГЭ из ${forecast.max_points}` : "прогноз после 10 заданий"} />
                    </Link>
                  </section>
                  <div className="own [&>*]:mt-0 space-y-4 empty:hidden"><AchievementsCard onlyNew /><RecapCard /></div>
                  <div className="own overflow-hidden rounded-card border border-hairline bg-card">
                    <Row title="Мой план на неделю"
                         hint={plan ? `задания ${plan.focus.map((f) => `№${f.number}`).join(", ")}` : "три задания, где быстрее прибавить баллы"}>
                      <PlanCard plan={plan} />
                    </Row>
                    <Row title="Темы по порядку" hint={`пройдено ${path.steps.filter((s) => s.status === "mastered").length} из ${path.steps.length}`}>
                      <Topics path={path} />
                    </Row>
                  </div>
                  <div className="own [&>*]:mt-0"><MockCard /></div>
                </>
              )}
            </div>
            {game && <HomeSide game={game} />}
          </div>
        )}
      </section>
    </Shell>
  );
}

function Newcomer({ skipHref }: { skipHref: string }) {
  return (
    <>
      <section aria-label="Первый шаг" className="homeLesson profileCard">
        <span className="homeLabel"><Icon name="compass" size={16} />Твой первый шаг</span>
        <h2>Узнать свой уровень</h2>
        <p>Короткая проверка: номера 6–19 первой части ОГЭ, 20–25 минут. Оценок за неё нет. Не знаешь ответ, жми «Не знаю».</p>
        <div className="homeActions">
          <Link href="/placement" onClick={() => track("recommendation_clicked", { action: "placement", newcomer: true })} className="gb primary">
            Начать <Icon name="arrow" size={16} />
          </Link>
          <Link href={skipHref} className="gb">Пропустить проверку</Link>
        </div>
      </section>
      <section aria-labelledby="how-h" className="profileCard">
        <h2 id="how-h" className="text-[17px] font-semibold">Как это работает</h2>
        <ol className="mt-3 space-y-3">
          {["Проверяем уровень и строим план для тебя", "Каждый день одно занятие на 5 минут",
            "Ошибся? Объясним и напомним повторить"].map((t, i) => (
            <li key={t} className="flex items-start gap-3.5">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-indigo-soft font-mono text-sm text-sigtext">{i + 1}</span>
              <span className="pt-1 text-base leading-snug text-ink">{t}</span>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

const GREETINGS: [number, string][] = [[5, "Доброй ночи"], [12, "Доброе утро"], [18, "Добрый день"], [23, "Добрый вечер"], [24, "Доброй ночи"]];

function Hero({ newcomer }: { newcomer: boolean }) {
  const game = useGame();
  const hour = new Date().getHours(), name = game?.profile.nickname;
  const title = newcomer ? "Давай знакомиться" : game?.streak.today_active ? "Сегодня ты уже в деле — продолжай" : "С чего начнём сегодня?";
  return (
    <header className="homeHero">
      <UserAvatar size={80} />
      <div className="homeHeroText">
        <span suppressHydrationWarning>{GREETINGS.find(([limit]) => hour < limit)![1]}{name ? `, ${name}` : ""}!</span>
        <h1>{title}</h1>
        {game && <LevelBar game={game} />}
      </div>
      {game && (
        <div className="homeHeroStats">
          <div><Icon name="flame" size={22} /><b>{game.streak.current}</b><small>{plural(game.streak.current, "день", "дня", "дней")} подряд</small></div>
          <div><Icon name="coin" size={22} /><b>{game.coins}</b><small>{plural(game.coins, "коин", "коина", "коинов")}</small></div>
          <Link href="/me?tab=look" className="gb"><Icon name="palette" size={16} />Оформление</Link>
        </div>
      )}
    </header>
  );
}

function QuickLinks({ mistakes }: { mistakes: number }) {
  const help = useHelpEnabled();
  const links = [
    { href: "/practice", icon: "stack", title: "Тренажёр навыков", text: "Номера ОГЭ — от простого к сложному" },
    { href: "/oge", icon: "exam", title: "Вариант ОГЭ", text: "Полный вариант или отдельные номера" },
    ...(help ? [{ href: "/assistant", icon: "sparkles", title: "Спросить AI-помощника", text: "Объяснит тему или непонятный шаг" }] : []),
    { href: "/mistakes", icon: "repeat", title: "Повторить ошибки", text: mistakes ? `Ждут разбора: ${mistakes}` : "Сейчас разбирать нечего" },
  ];
  return (
    <div className="homeQuick">
      {links.map((l) => <Link key={l.href} href={l.href} className="gb"><Icon name={l.icon} size={22} /><b>{l.title}</b><small>{l.text}</small></Link>)}
    </div>
  );
}

/** Правая колонка: задания дня, итог сегодняшнего дня, ближайшее достижение. */
function HomeSide({ game }: { game: Game }) {
  const t = game.today_stats;
  const next = game.achievements.filter((a) => !a.unlocked_at && a.value > 0).sort((a, b) => b.value / b.target - a.value / a.target)[0];
  const today: [number, string][] = [
    [t.correct, `${plural(t.correct, "задача", "задачи", "задач")} верно`], [t.lessons, plural(t.lessons, "урок", "урока", "уроков")],
    [t.minutes, "мин"], [t.coins, plural(t.coins, "коин", "коина", "коинов")],
  ];
  return (
    <aside className="homeSide" aria-label="Задания и награды">
      <QuestList game={game} />
      <section className="homeToday" aria-label="Сегодня">
        <h3>Сегодня</h3>
        <div>{today.map(([value, label], i) => <span key={i}><b>{value}</b><small>{label}</small></span>)}</div>
        {game.streak.freezes > 0 && <p><Icon name="snow" size={14} />Заморозок серии: {game.streak.freezes}</p>}
      </section>
      {next && (
        <Link href="/me?tab=achievements" className="homeNext">
          <span className="achIcon"><Icon name={next.icon} size={22} /></span>
          <div><small>Ближайшее достижение</small><b>{next.title}</b><span>{next.text}</span>
            <Bar small value={next.value} max={next.target} label={next.title} />
            <small>{next.value} из {next.target}{next.coins ? ` · +${coinsText(next.coins)}` : ""}</small></div>
        </Link>
      )}
    </aside>
  );
}

/** «Урок на сегодня» — её карточка: начатый урок продолжаем, иначе предлагаем рекомендованный. */
function LessonCard({ data }: { data: Recommendation }) {
  const { current, recommended: next } = data;
  return (
    <section aria-label="На сегодня" className="homeLesson profileCard">
      <span className="homeLabel"><Icon name="book" size={16} />{current ? "Урок не закончен" : `Урок на сегодня · №${next.number} · ~${next.minutes} мин`}</span>
      <h2>{current ? current.title : next.title}</h2>
      {current ? <p>№{current.number} · прогресс сохранён, продолжишь с того же места.</p> : (
        <>
          <p><MathText text={next.goal} /></p>
          {next.why[0] && <p className="homeReason"><Icon name="compass" size={15} />{capital(next.why[0])}</p>}
        </>
      )}
      <div className="homeActions">
        <Link href={current ? "/lessons" : `/lessons?start=${encodeURIComponent(next.id)}`} className="gb primary"
              onClick={() => track("recommendation_clicked", { action: current ? "topic_lesson_continue" : "topic_lesson", topic: current?.lesson_id ?? next.id })}>
          {current ? "Продолжить урок" : "Начать урок"} <Icon name="arrow" size={16} />
        </Link>
      </div>
    </section>
  );
}

/** Когда «Уроки» закрыты (контрольная группа, сервис недоступен) или идёт проверка уровня. «На сегодня»: одно действие. Порядок — продолжить проверку уровня, пятиминутка, повторение, следующая тема. */
function TodayCard({ path, daily, recommended }: { path: PathData; daily: Daily | null; recommended: PathStep | null }) {
  const review = path.steps.find((s) => s.status === "review_due") ?? null;
  let action: { kind: string; title: string; hint: string; href: string; button: string };
  if (path.placement.state === "in_progress") {
    action = { kind: "placement", title: "Проверка уровня", href: "/placement", button: "Продолжить",
               hint: `отвечено заданий: ${path.placement.answered}` };
  } else if (daily && !daily.completed) {
    action = { kind: "daily", title: "Пятиминутка", href: "/daily", button: daily.done ? "Продолжить" : "Начать занятие",
               hint: daily.done ? `решено ${daily.done} из ${daily.tasks.length}, осталось немного` : "5 заданий · около 5 минут" };
  } else if (review) {
    action = { kind: "review", title: `Повторение: ${review.topic}`, href: lessonHref(review.topic, "review"),
               button: "Повторить", hint: "около 5 минут, чтобы тема не забылась" };
  } else if (recommended) {
    action = { kind: "lesson", title: recommended.topic, href: lessonHref(recommended.topic, "lesson"),
               button: recommended.status === "in_progress" ? "Продолжить" : "Начать занятие", hint: `${recommended.reason} · ~${recommended.minutes} мин` };
  } else {
    action = { kind: "variant", title: "Полный вариант ОГЭ", href: "/oge", button: "Начать вариант",
               hint: "все темы пройдены, проверь себя на полном варианте" };
  }
  return (
    <section aria-label="На сегодня" className="homeLesson profileCard">
      <span className="homeLabel"><Icon name="book" size={16} />На сегодня</span>
      {daily?.completed && action.kind !== "placement" && <p className="homeReason"><Icon name="check" size={15} />Пятиминутка на сегодня решена. Можно ещё:</p>}
      <h2>{action.title}</h2>
      <p>{action.hint}</p>
      <div className="homeActions">
        <Link href={action.href} onClick={() => track("recommendation_clicked", { action: action.kind })} className="gb primary">
          {action.button} <Icon name="arrow" size={16} />
        </Link>
      </div>
    </section>
  );
}

function Tile({ value, label, tone = "text-ink" }: { value: string; label: string; tone?: string }) {
  return (
    <div className="h-full rounded-card border border-hairline bg-card px-4 py-3.5">
      <p className={`text-2xl font-extrabold ${tone}`}>{value}</p>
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
