"use client";

import Link from "next/link";
import { AnswerKeys } from "@/components/AnswerKeys";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { MathText } from "@/components/MathText";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import type { OgeTask } from "@/lib/oge";
import { QUIZ_KEY } from "@/lib/quiz";

type Result = {
  answered: number; correct: number; part1_estimate: number; grade_hint: number | null;
  strong: number[]; weak: number[]; note: string;
};

/**
 * «Узнай свой прогноз ОГЭ за 10 минут» — без регистрации (growth-features A1): 12 заданий части 1, ответы — на сервере
 * (сутки, без личных данных), в конце — ориентир и сильные/слабые номера. После регистрации ответы переносятся в аккаунт.
 */
export default function QuizPage() {
  const [quiz, setQuiz] = useState<{ id: string; tasks: OgeTask[] } | null>(null);
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const q = await apiFetch<{ id: string; tasks: OgeTask[] }>("/api/v1/quiz", { method: "POST" });
      setQuiz(q);
      setIndex(0);
      try { localStorage.setItem(QUIZ_KEY, q.id); } catch { /* перенос в аккаунт не сработает — не страшно */ }
      track("quiz_started", {});
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Не получилось начать. Попробуйте позже");
    } finally {
      setBusy(false);
    }
  }

  async function submit(value: string) {
    if (!quiz) return;
    const task = quiz.tasks[index];
    setBusy(true);
    try {
      if (value.trim()) {
        await apiFetch(`/api/v1/quiz/${quiz.id}/answer`, { method: "POST", body: JSON.stringify({ task_id: task.id, answer: value.trim() }) });
      }
      setAnswer("");
      if (index + 1 < quiz.tasks.length) {
        setIndex(index + 1);
      } else {
        const r = await apiFetch<Result>(`/api/v1/quiz/${quiz.id}/result`);
        setResult(r);
        track("quiz_finished", { correct: r.correct, estimate: r.part1_estimate });
      }
    } catch (e) {
      setError(clarification(e, "quiz") ?? (e instanceof ApiError ? e.message : "Не получилось сохранить ответ"));
    } finally {
      setBusy(false);
    }
  }

  const task = quiz?.tasks[index];
  return (
    <div className="min-h-screen bg-dot-grid px-4 py-10">
      <div className="mx-auto max-w-2xl">
        <Link href="/" className="inline-block focus-ring"><Logo className="text-xl" /></Link>

        {!quiz && (
          <section className="mt-6 rounded-card border border-hairline bg-card p-6">
            <h1 className="font-display text-2xl font-semibold text-ink">Узнай свой прогноз ОГЭ за 10 минут</h1>
            <p className="mt-2 text-sm leading-relaxed text-ink">
              12 заданий первой части, по одному на номер. Без регистрации. В конце покажем твои баллы
              и номера, которые стоит подтянуть.
            </p>
            <p className="mt-2 text-xs text-muted">Не знаешь ответ? Жми «не знаю», не угадывай.</p>
            <Button onClick={start} disabled={busy} className="mt-5">{busy ? "Готовим задания…" : "Начать"}</Button>
            {error && <p className="mt-3 text-sm text-brick">{error}</p>}
          </section>
        )}

        {quiz && task && !result && (
          <section aria-label={`Задание ${task.number}`} className="mt-6 rounded-card border border-hairline bg-card p-6">
            <div className="flex items-baseline justify-between text-xs text-muted">
              <span>Задание {index + 1} из {quiz.tasks.length} · №{task.number} ОГЭ</span>
              <span className="font-mono">{Math.round((100 * index) / quiz.tasks.length)} %</span>
            </div>
            <div className="mt-1 h-1.5 rounded bg-hairline"><div className="h-1.5 rounded bg-indigo" style={{ width: `${(100 * index) / quiz.tasks.length}%` }} /></div>
            <p className="mt-4 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
            <TaskVisual number={task.number} visual={task.visual} taskId={task.id} />
            {task.options ? (
              <div className="mt-4 grid gap-2">
                {task.options.map((o, i) => (
                  <button key={i} type="button" disabled={busy} onClick={() => submit(String(i + 1))}
                          className="focus-ring rounded-lg border border-hairline px-3 py-2 text-left text-sm text-ink hover:bg-paper">
                    <span className="mr-2 font-mono text-muted">{i + 1})</span><MathText text={o} />
                  </button>
                ))}
              </div>
            ) : (
              <>
              <div className="mt-4"><AnswerKeys question={task.question} inputId="quiz-answer" value={answer} onChange={setAnswer} /></div>
              <form className="mt-1 flex gap-2" onSubmit={(e) => { e.preventDefault(); void submit(answer); }}>
                <input id="quiz-answer" aria-label="Ответ" value={answer} onChange={(e) => setAnswer(e.target.value)} autoFocus
                       className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink" />
                <Button type="submit" disabled={busy || !answer.trim()}>Ответить</Button>
              </form>
              </>
            )}
            <button type="button" disabled={busy} onClick={() => submit("")} className="focus-ring mt-3 text-sm text-muted hover:text-ink">
              Не знаю, дальше →
            </button>
            {error && <p className="mt-3 text-sm text-brick">{error}</p>}
          </section>
        )}

        {result && (
          <section aria-label="Результат" className="mt-6 rounded-card border border-hairline bg-card p-6">
            <h1 className="font-display text-2xl font-semibold text-ink">
              Часть 1: около <span className="font-mono">{result.part1_estimate}</span> из 19 баллов
            </h1>
            <p className="mt-1 text-sm text-muted">Верно {result.correct} из 12{result.grade_hint ? `, это уровень «${result.grade_hint}» по прошлогодней шкале` : ""}.</p>
            {result.weak.length > 0 && (
              <p className="mt-4 text-sm text-ink">
                Где лежат баллы: номера <b className="font-mono">{result.weak.map((n) => `№${n}`).join(", ")}</b>. Подтяни их, и прогноз вырастет быстрее всего.
              </p>
            )}
            {result.strong.length > 0 && (
              <p className="mt-2 text-sm text-ink">Уже получается: <span className="font-mono">{result.strong.map((n) => `№${n}`).join(", ")}</span>.</p>
            )}
            <p className="mt-3 text-xs text-muted">{result.note}</p>
            <div className="mt-5 flex flex-col gap-3 sm:flex-row">
              <Link href="/register" onClick={() => track("quiz_register_clicked", {})}
                    className="ui-button ui-button-primary focus-ring grid min-h-12 place-items-center rounded-lg bg-indigo px-6 text-sm font-semibold text-onprimary hover:bg-indigo-hover">
                Сохранить результат и получить план
              </Link>
              <Link href="/login" className="ui-button ui-button-secondary focus-ring grid min-h-12 place-items-center rounded-lg border border-hairline px-6 text-sm font-semibold text-ink">
                У меня уже есть аккаунт
              </Link>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
