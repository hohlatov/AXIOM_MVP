"use client";

import Link from "next/link";
import { AnswerKeys } from "@/components/AnswerKeys";
import { CardAnswer, CardExplanation, CardStatement } from "@/components/lesson/CardParts";
import { useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { VisualSpec } from "@/components/VisualSpec";
import { Info } from "@/components/Info";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import { REASON_LABEL, type Daily, type DailyAnswer, type DailyTask } from "@/lib/daily";

/**
 * «Пятиминутка» — 5 заданий в день: похожие на твои ошибки, повторение давних тем и слабые номера ОГЭ.
 * Набор фиксируется на день; серия — дни подряд, когда все пять решены.
 */
export default function DailyPage() {
  const { user, loading } = useRequireAuth();
  const [daily, setDaily] = useState<Daily | null>(null);
  const [error, setError] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);   // набор на сервере изменился: что случилось с заданием

  useEffect(() => {
    if (!user) return;
    apiFetch<Daily>("/api/v1/daily").then((d) => {
      setDaily(d);
      if (d.done === 0) track("daily_opened", { streak: d.streak });
    }).catch(() => setError(true));
  }, [user]);

  if (loading || !user) return null;
  const current = daily?.tasks.find((t) => t.answered === null);

  /** Ответ не принят: карточку убрали, на неё уже ответили или наступил новый день. Верим серверу. */
  async function refresh(why: string) {
    setNotice(why);
    try { setDaily(await apiFetch<Daily>("/api/v1/daily")); } catch { setError(true); }
  }
  return (
    <Shell>
      <div className="mx-auto max-w-2xl">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Пятиминутка</h1>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-base text-muted">
          5 заданий, около 5 минут{daily && daily.streak > 0 && <> · серия <span className="font-mono text-amber">{daily.streak}</span> {days(daily.streak)}</>}
          <Info label="Из чего набор">
            Задания похожи на твои ошибки, повторяют давние темы и номера, где пока меньше всего верных. Серия растёт, когда
            решены все 5 заданий за день.
          </Info>
        </p>
        {error && <p className="mt-6 text-sm text-brick">Не получилось собрать пятиминутку. Обнови страницу через минуту.</p>}
        {!daily && !error && <div className="mt-6"><Skeleton lines={4} /></div>}
        {daily && (
          <>
            <ol className="mt-5 flex gap-2" aria-label={`Решено ${daily.done} из ${daily.tasks.length}`}>
              {daily.tasks.map((t) => (
                <li key={t.id} className={`h-2 flex-1 rounded-full ${t.answered === true ? "bg-sigtext" : t.answered === false ? "dayMiss bg-brick/70" : t === current ? "bg-indigo/40" : "bg-hairline"}`} />
              ))}
            </ol>
            {notice && <p role="status" className="mt-4 rounded-lg bg-amber-soft px-4 py-3 text-sm text-ink">{notice}</p>}
            {current ? (
              <DailyCard key={current.id} task={current} index={daily.tasks.indexOf(current) + 1} total={daily.tasks.length}
                onStale={refresh}
                onAnswered={(r) => { setNotice(null); setDaily((d) => d && ({
                  ...d, done: r.done, completed: r.completed, streak: r.streak,
                  tasks: d.tasks.map((t) => (t.id === current.id ? { ...t, answered: r.is_correct } : t)),
                })); }} />
            ) : (
              <Finished daily={daily} />
            )}
          </>
        )}
      </div>
    </Shell>
  );
}

function days(n: number) {
  const m10 = n % 10, m100 = n % 100;
  return m10 === 1 && m100 !== 11 ? "день" : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? "дня" : "дней";
}

function DailyCard({ task, index, total, onAnswered, onStale }: {
  task: DailyTask; index: number; total: number; onAnswered: (r: DailyAnswer) => void; onStale: (why: string) => Promise<void>;
}) {
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<DailyAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState("");   // отправленный ответ — для «Сообщить об ошибке»

  async function submit(value: string) {
    if (!value.trim()) { setError("Введи ответ"); return; }
    setBusy(true);
    setError(null);
    setSent(value);
    try {
      const r = await apiFetch<DailyAnswer>("/api/v1/daily/answer", { method: "POST", body: JSON.stringify({ task_id: task.id, answer: value }) });
      setResult(r);
      track(r.is_correct ? "task_completed" : "task_failed", { task_id: task.id, topic: task.topic, source: "daily", reason: task.reason });
      if (r.completed) track("daily_completed", { streak: r.streak });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) { await onStale(e.message); return; }
      setError(clarification(e, "daily") ?? "Не получилось проверить. Попробуй ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article aria-label={`Задание ${index} из ${total}`} className="mt-5 rounded-card border border-hairline bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
        <span className="font-medium uppercase tracking-wide text-sigtext">{REASON_LABEL[task.reason]} · {task.topic}</span>
        <span className="font-mono text-muted">{index} из {total}{task.oge_number ? ` · №${task.oge_number} ОГЭ` : ""}</span>
      </div>
      {task.card ? <CardStatement card={task.card} /> : <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>}
      {task.visual && (task.source === "oge"
        ? <TaskVisual number={task.oge_number ?? 0} visual={task.visual} taskId={task.id} />
        : <VisualSpec spec={task.visual} />)}
      {!result ? (
        <div className="mt-5">
          {task.card ? (
            <CardAnswer card={task.card} inputId={`daily-answer-${index}`} value={answer} onChange={setAnswer} busy={busy}
                        onSubmit={() => void submit(answer)} />
          ) : task.options ? (
            <ol className="flex flex-col gap-2" aria-label="Варианты ответа">
              {task.options.map((o, i) => (
                <li key={i}>
                  <button onClick={() => submit(String(i + 1))} disabled={busy}
                    className="focus-ring flex w-full items-center gap-3 rounded-lg border border-hairline px-4 py-2.5 text-left text-sm text-ink hover:bg-paper disabled:opacity-50">
                    <span className="kbd">{i + 1}</span><MathText text={o} />
                  </button>
                </li>
              ))}
            </ol>
          ) : (
            <>
            <AnswerKeys question={task.question} ogeNumber={task.oge_number} inputId={`daily-answer-${task.id}`} value={answer} onChange={setAnswer} />
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void submit(answer); }}>
              <input id={`daily-answer-${task.id}`} value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="Твой ответ" autoComplete="off"
                aria-label="Ответ" className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
              <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : "Ответить"}</Button>
            </form>
            </>
          )}
          {error && <p role="alert" className="mt-2 text-sm text-brick">{error}</p>}
        </div>
      ) : (
        <div className="mt-5 space-y-3 text-sm">
          <div className={`flex flex-wrap items-baseline justify-between gap-2 rounded-lg px-4 py-3 ${result.is_correct ? "success-pop bg-teal-soft text-teal" : "answerMiss bg-paper text-ink"}`}>
            <span className="font-medium">{result.is_correct ? "Верно" : result.verdict ? <MathText text={result.verdict} /> : "Пока неверно"}</span>
            {result.xp_awarded > 0 && <span className="delta-pop font-mono">+{result.xp_awarded} XP</span>}
          </div>
          {result.mistakes_fixed > 0 && <p className="font-medium text-teal">Ошибка из журнала закрыта!</p>}
          {!result.is_correct && (
            <div className="space-y-1 text-ink">
              {result.correct_answer && <p>Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span></p>}
              {task.card && <CardExplanation hint={result.hint} lesson={result.lesson} />}
              {result.explanation && <p className="whitespace-pre-line leading-relaxed"><MathText text={result.explanation} /></p>}
            </div>
          )}
          <Button onClick={() => onAnswered(result)}>{result.completed ? "Готово" : "Дальше →"}</Button>
        </div>
      )}
      {task.card
        ? <ReportProblem kind="task" context={{ practice_task: task.id, statement: task.question, ...(result ? { student_answer: sent } : {}) }} />
        : <ReportProblem kind="task" taskId={task.id} context={result ? { student_answer: sent } : undefined} />}
    </article>
  );
}

function Finished({ daily }: { daily: Daily }) {
  const right = daily.tasks.filter((t) => t.answered).length;
  return (
    <section aria-label="Итог пятиминутки" className="success-pop mt-5 rounded-card border border-indigo/40 bg-card p-6 text-center">
      <p className="font-mono text-4xl text-sigtext">{right} / {daily.tasks.length}</p>
      <p className="mt-2 font-display text-lg font-semibold text-ink">Пятиминутка на сегодня готова!</p>
      <p className="mt-1 text-sm text-muted">Серия: <span className="font-mono text-ink">{daily.streak}</span> {days(daily.streak)} подряд. Завтра будет новый набор.</p>
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        <Link href="/path" className="ui-button ui-button-primary focus-ring rounded-lg bg-indigo px-4 py-2 text-sm font-semibold text-onprimary hover:bg-indigo-hover">На главную</Link>
        <Link href="/mistakes" className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-4 py-2 text-sm text-ink hover:bg-raised">Журнал ошибок</Link>
      </div>
    </section>
  );
}
