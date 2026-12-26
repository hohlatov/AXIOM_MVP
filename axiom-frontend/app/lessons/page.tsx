"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { LessonPlayer } from "@/components/study/LessonPlayer";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useHelpEnabled, useRequireAuth } from "@/lib/auth";
import {
  capital, positionSaved, STATE_LABELS, type LessonCatalogue, type LessonPick, type LessonState, type Recommendation, type TopicLesson,
} from "@/lib/topicLessons";

/**
 * «Уроки» — раздел Валентины (LessonsPage.jsx): рекомендованный урок, ещё три на выбор, каталог по номерам, сам урок.
 * Начатый урок открывается сразу с того места, где ученик остановился. /lessons?start=<id> начинает урок с главной.
 */
export default function LessonsPage() {
  const { user, loading } = useRequireAuth();
  const help = useHelpEnabled();
  const router = useRouter();
  const [lesson, setLesson] = useState<TopicLesson | null | undefined>(undefined);      // undefined — ещё не знаем
  const [data, setData] = useState<Recommendation | null>(null);
  const [view, setView] = useState<"pick" | "catalog">("pick");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fail = (e: unknown) => setError(e instanceof ApiError && [422, 503].includes(e.status) ? e.message
    : "Уроки сейчас недоступны. Попробуй чуть позже, а пока можно порешать в «Практике».");

  const refresh = useCallback(() => {
    setError(null);
    apiFetch<Recommendation>("/api/v1/topic-lessons").then(setData).catch(fail);
  }, []);

  const start = useCallback(async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      const l = await apiFetch<TopicLesson>("/api/v1/topic-lessons", { method: "POST", body: JSON.stringify({ lesson_id: id }) });
      track("lesson_started", { source: "topic_lesson", topic: id, number: l.number });
      setLesson(l);
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }, []);

  const open = useCallback(async () => {
    const asked = new URLSearchParams(window.location.search).get("start");
    if (asked) window.history.replaceState(null, "", "/lessons");
    await positionSaved();
    try {
      const current = await apiFetch<TopicLesson | null>("/api/v1/topic-lessons/current");
      setLesson(current);
      if (!current && asked) await start(asked);
    } catch (e) {
      setLesson(null);
      fail(e);
    }
    refresh();
  }, [refresh, start]);

  useEffect(() => { if (user && help) void open(); }, [user, help, open]);

  if (loading || !user) return null;
  if (!help) return <Shell><div className="studyPage lessonPage"><p className="errorBox">Этот раздел недоступен.</p></div></Shell>;
  if (lesson) {
    const leave = () => { setLesson(null); setData(null); setView("pick"); refresh(); window.scrollTo(0, 0); };
    return <Shell><LessonPlayer key={lesson.id} lesson={lesson} onPause={() => router.push("/path")} onLeave={leave} /></Shell>;
  }
  return (
    <Shell>
      <section className="studyPage lessonPage lessonPlanner">
        <header className="lessonHeader">
          <div><span>Уроки по темам</span><h1>{view === "catalog" ? "Все уроки" : "Следующий урок"}</h1></div>
          <div className="placementActions">
            <button type="button" className="sb" onClick={() => setView(view === "pick" ? "catalog" : "pick")}>{view === "pick" ? "Все уроки" : "Рекомендация"}</button>
            <Link href="/me" className="sb">Мой прогресс</Link>
          </div>
        </header>
        {error && <p role="alert" className="errorBox">{error}</p>}
        {busy && <p role="status" className="lessonPlannerLead">Собираю урок…</p>}
        {view === "pick" && !data && !error && <div className="mt-4"><Skeleton lines={5} label="Подбираю урок по твоим результатам" /></div>}
        {view === "pick" && data && (
          <>
            <p className="lessonPlannerLead">Урок подобран по твоим результатам: ошибкам в задачах, входной диагностике и уже пройденным урокам.</p>
            <LessonCard item={data.recommended} onStart={start} busy={busy} primary />
            {data.alternatives.length > 0 && (
              <>
                <h2 className="lessonAltTitle">Или выбери другой урок</h2>
                <div className="lessonAlternatives">{data.alternatives.map((x) => <LessonCard key={x.id} item={x} onStart={start} busy={busy} />)}</div>
              </>
            )}
          </>
        )}
        {view === "catalog" && <Catalogue states={data?.states ?? {}} onStart={start} busy={busy} />}
      </section>
    </Shell>
  );
}

type Start = { onStart: (id: string) => void; busy: boolean };

function LessonCard({ item, onStart, busy, primary = false }: { item: LessonPick; primary?: boolean } & Start) {
  return (
    <article className={primary ? "lessonPick primary" : "lessonPick"} aria-label={`Урок: ${item.title}`}>
      <span>№{item.number} · ~{item.minutes} мин{item.state !== "new" ? ` · ${STATE_LABELS[item.state]}` : ""}</span>
      <h3>{item.title}</h3>
      <p><MathText text={item.goal} /></p>
      {item.why.length > 0 && <ul className="lessonReasons">{item.why.map((r) => <li key={r}>{capital(r)}</li>)}</ul>}
      <small>{item.stages.map((s) => s.title).join(" · ")}</small>
      <button type="button" className={primary ? "sb primary" : "sb"} disabled={busy} onClick={() => onStart(item.id)}>Начать урок</button>
    </article>
  );
}

function Catalogue({ states, onStart, busy }: { states: Record<string, LessonState> } & Start) {
  const [data, setData] = useState<LessonCatalogue | null>(null);
  const [number, setNumber] = useState(6);
  const [error, setError] = useState(false);
  useEffect(() => { apiFetch<LessonCatalogue>("/api/v1/topic-lessons/catalogue").then(setData).catch(() => setError(true)); }, []);
  if (error) return <p role="alert" className="errorBox">Не получилось загрузить уроки. Обнови страницу через минуту.</p>;
  if (!data) return <div className="mt-4"><Skeleton lines={5} label="Загружаю уроки" /></div>;
  return (
    <section className="lessonCatalog">
      <div className="lessonNumberTabs" role="group" aria-label="Номер ОГЭ">
        {data.numbers.map((g) => (
          <button key={g.number} type="button" aria-pressed={g.number === number} className={g.number === number ? "sb active" : "sb"} onClick={() => setNumber(g.number)}>№{g.number}</button>
        ))}
      </div>
      <ol className="lessonList" aria-label={`Уроки к заданию ${number}`}>
        {data.numbers.find((g) => g.number === number)?.lessons.map((x) => {
          const state = states[x.id] ?? "new";
          return (
            <li key={x.id} className={state}>
              <div><b>{x.title}</b><span className="lessonState">{STATE_LABELS[state]}</span><small>{x.stages.map((s) => s.title).join(" · ")}</small></div>
              <button type="button" className="sb" disabled={busy} onClick={() => onStart(x.id)} aria-label={`Открыть урок: ${x.title}`}>Открыть</button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
