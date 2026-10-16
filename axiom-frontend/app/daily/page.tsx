"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { VisualSpec } from "@/components/VisualSpec";
import { RailCard, WithRail } from "@/components/WithRail";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { Button } from "@/components/ui";
import { apiFetch } from "@/lib/api";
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

  useEffect(() => {
    if (!user) return;
    apiFetch<Daily>("/api/v1/daily").then((d) => {
      setDaily(d);
      if (d.done === 0) track("daily_opened", { streak: d.streak });
    }).catch(() => setError(true));
  }, [user]);

  if (loading || !user) return null;
  const current = daily?.tasks.find((t) => t.answered === null);
  return (
    <Shell>
      <WithRail label="О пятиминутке" mainClassName="max-w-2xl xl:max-w-3xl" rail={daily && (
        <>
          <RailCard title="Серия">
            <p className="font-mono text-3xl text-ink">{daily.streak} <span className="text-base text-muted">{days(daily.streak)} подряд</span></p>
            <p className="mt-1 text-xs text-muted">Пятиминутка засчитывается, когда решены все 5 заданий. Сегодня не успел — серия держится до конца дня.</p>
          </RailCard>
          <RailCard title="Из чего набор">
            <ul className="space-y-1.5 text-sm text-ink">
              <li><span className="text-sigtext">●</span> похожие на твои ошибки — верный ответ через день закрывает ошибку</li>
              <li><span className="text-ai">●</span> повторение тем, которые давно не трогал</li>
              <li><span className="text-muted">●</span> номера ОГЭ, где пока меньше всего верных</li>
            </ul>
          </RailCard>
        </>
      )}>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Пятиминутка</h1>
        <p className="mt-1 text-sm text-muted">5 заданий на сегодня. Это около пяти минут — и каждый день чуть увереннее.</p>
        {error && <p className="mt-6 text-sm text-brick">Не получилось собрать пятиминутку. Обнови страницу через минуту.</p>}
        {!daily && !error && <div className="mt-6"><Skeleton lines={4} /></div>}
        {daily && (
          <>
            <ol className="mt-5 flex gap-2" aria-label={`Решено ${daily.done} из ${daily.tasks.length}`}>
              {daily.tasks.map((t) => (
                <li key={t.id} className={`h-2 flex-1 rounded-full ${t.answered === true ? "bg-sigtext" : t.answered === false ? "bg-brick/70" : t === current ? "bg-indigo/40" : "bg-hairline"}`} />
              ))}
            </ol>
            {current ? (
              <DailyCard key={current.id} task={current} index={daily.tasks.indexOf(current) + 1}
                onAnswered={(r) => setDaily((d) => d && ({
                  ...d, done: r.done, completed: r.completed, streak: r.streak,
                  tasks: d.tasks.map((t) => (t.id === current.id ? { ...t, answered: r.is_correct } : t)),
                }))} />
            ) : (
              <Finished daily={daily} />
            )}
          </>
        )}
      </WithRail>
    </Shell>
  );
}

function days(n: number) {
  const m10 = n % 10, m100 = n % 100;
  return m10 === 1 && m100 !== 11 ? "день" : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? "дня" : "дней";
}

function DailyCard({ task, index, onAnswered }: { task: DailyTask; index: number; onAnswered: (r: DailyAnswer) => void }) {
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
    } catch {
      setError("Не получилось проверить. Попробуй ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article aria-label={`Задание ${index} из 5`} className="mt-5 rounded-card border border-hairline bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
        <span className="font-medium uppercase tracking-wide text-sigtext">{REASON_LABEL[task.reason]} · {task.topic}</span>
        <span className="font-mono text-muted">{index} из 5{task.oge_number ? ` · №${task.oge_number} ОГЭ` : ""}</span>
      </div>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
      {task.visual && (task.source === "oge"
        ? <TaskVisual number={task.oge_number ?? 0} visual={task.visual} taskId={task.id} />
        : <VisualSpec spec={task.visual} />)}
      {!result ? (
        <div className="mt-5">
          {task.options ? (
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
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void submit(answer); }}>
              <input value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="Твой ответ" autoComplete="off"
                aria-label="Ответ" className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
              <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : "Ответить"}</Button>
            </form>
          )}
          {error && <p className="mt-2 text-sm text-brick">{error}</p>}
        </div>
      ) : (
        <div className="mt-5 space-y-3 text-sm">
          <div className={`flex flex-wrap items-baseline justify-between gap-2 rounded-lg px-4 py-3 ${result.is_correct ? "success-pop bg-teal-soft text-teal" : "bg-paper text-ink"}`}>
            <span className="font-medium">{result.is_correct ? "Верно" : "Пока неверно"}</span>
            {result.xp_awarded > 0 && <span className="delta-pop font-mono">+{result.xp_awarded} XP</span>}
          </div>
          {result.mistakes_fixed > 0 && <p className="font-medium text-teal">Ошибка из журнала закрыта!</p>}
          {!result.is_correct && (
            <div className="space-y-1 text-ink">
              <p>Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span></p>
              {result.explanation && <p className="whitespace-pre-line leading-relaxed"><MathText text={result.explanation} /></p>}
            </div>
          )}
          <Button onClick={() => onAnswered(result)}>{result.completed ? "Готово" : "Дальше →"}</Button>
        </div>
      )}
      <ReportProblem kind="task" taskId={task.id} context={result ? { student_answer: sent } : undefined} />
    </article>
  );
}

function Finished({ daily }: { daily: Daily }) {
  const right = daily.tasks.filter((t) => t.answered).length;
  return (
    <section aria-label="Итог пятиминутки" className="success-pop mt-5 rounded-card border border-indigo/40 bg-card p-6 text-center">
      <p className="font-mono text-4xl text-sigtext">{right} / {daily.tasks.length}</p>
      <p className="mt-2 font-display text-lg font-semibold text-ink">Пятиминутка на сегодня — готово!</p>
      <p className="mt-1 text-sm text-muted">Серия: <span className="font-mono text-ink">{daily.streak}</span> {days(daily.streak)} подряд. Завтра будет новый набор.</p>
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        <Link href="/path" className="focus-ring rounded-lg bg-indigo px-4 py-2 text-sm font-semibold text-onprimary hover:bg-indigo-hover">На главную</Link>
        <Link href="/mistakes" className="focus-ring rounded-lg border border-hairline px-4 py-2 text-sm text-ink hover:bg-raised">Журнал ошибок</Link>
      </div>
    </section>
  );
}
