"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnswerKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { Skeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { blitzSummary, type BlitzResult, type BlitzTask, type PracticeBranch } from "@/lib/practice";

/**
 * Быстрая проверка №6 (макет 26.10.2026, экраны 4–5): 5 заданий как на ОГЭ, ответы и итог в конце.
 * Итог по группам и ветка, с которой начать, приходят с сервера; «Тренировать» открывает эту ветку.
 */
export function PracticeBlitz({ branches, onExit, onTrain }: {
  branches: PracticeBranch[]; onExit: () => void; onTrain: (branch: string) => void;
}) {
  const [tasks, setTasks] = useState<BlitzTask[] | null>(null);
  const [answers, setAnswers] = useState<string[]>([]);
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<BlitzResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setTasks((await apiFetch<{ tasks: BlitzTask[] }>("/api/v1/practice/6/blitz")).tasks);
      track("diagnostic_started", { source: "practice_blitz", number: 6 });
    } catch {
      setError("Проверка сейчас недоступна. Попробуй чуть позже.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function submit(all: string[]) {
    if (!tasks) return;
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<BlitzResult>("/api/v1/practice/6/blitz", {
        method: "POST", body: JSON.stringify({ answers: tasks.map((t, i) => ({ task_id: t.id, answer: all[i] ?? "" })) }),
      });
      setResult(r);
      track("diagnostic_completed", { source: "practice_blitz", number: 6, correct: r.correct, total: r.total });
    } catch (e) {
      setError(e instanceof ApiError && e.status === 422 ? e.message : "Не получилось проверить. Проверь соединение и попробуй ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  function go(value: string) {
    if (!tasks) return;
    const all = [...answers.slice(0, index), value.trim()];
    setAnswers(all);
    if (index + 1 < tasks.length) {
      setAnswer("");
      setIndex(index + 1);
      input.current?.focus();
    } else {
      void submit(all);            // ответ остаётся в поле: если отправка не удалась, «Готово» ещё раз
    }
  }

  function onNext() {
    if (!answer.trim()) {
      setError("Впиши ответ или нажми «Не знаю»");
      input.current?.focus();
      return;
    }
    setError(null);
    go(answer);
  }

  const header = (title: string, sub?: string) => (
    <div className="flex items-center gap-3">
      <button type="button" onClick={onExit} aria-label="Назад к выбору"
              className="focus-ring grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-card text-ink">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
      </button>
      <div className="min-w-0 flex-1">
        <p className="text-[15px] font-semibold text-ink">{title}</p>
        {sub && <p className="text-[13px] text-muted">{sub}</p>}
      </div>
    </div>
  );

  if (result) {
    const start = branches.find((b) => b.id === result.recommended);
    return (
      <div className="mx-auto max-w-xl pb-2">
        {header("Итог проверки")}
        <p className="mt-6 font-display text-[40px] font-bold leading-none text-ink">{result.correct} из {result.total}</p>
        <p className="mt-2 text-base text-muted">{blitzSummary(result.correct, result.total)}</p>

        <ul className="mt-6 space-y-3" aria-label="По темам">
          {result.groups.map((g) => (
            <li key={g.branch} className="rounded-2xl border border-hairline bg-card p-4">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-[17px] font-semibold text-ink">{g.title}</span>
                <span className="shrink-0 text-[15px] text-muted">{g.correct} из {g.total}</span>
              </div>
              <span className="mt-2 block h-1.5 rounded-full bg-hairline">
                <span className={`block h-1.5 rounded-full ${g.correct === g.total ? "bg-teal" : "bg-amber"}`}
                      style={{ width: `${g.total ? Math.round((g.correct / g.total) * 100) : 0}%` }} />
              </span>
            </li>
          ))}
        </ul>

        {start && (
          <div className="mt-6 rounded-2xl bg-indigo-soft p-4">
            <p className="text-sm text-muted">Начни отсюда</p>
            <p className="mt-1 text-[17px] font-semibold text-ink">
              {start.title}{start.stages ? `: ${start.stages} ${steps(start.stages)}` : ""}
            </p>
          </div>
        )}
        <button type="button" onClick={() => onTrain(result.recommended)}
                className="ui-button ui-button-primary focus-ring mt-4 h-14 w-full rounded-2xl bg-indigo text-[17px] font-bold text-onprimary">
          Тренировать
        </button>

        <details className="mt-3 rounded-2xl border border-hairline bg-card px-4 py-3">
          <summary className="cursor-pointer text-base font-medium text-ink">Посмотреть ответы</summary>
          <ol className="mt-3 space-y-3">
            {result.results.map((r, i) => (
              <li key={r.task_id} className="border-t border-hairline pt-3 first:border-0 first:pt-0">
                <p className="text-sm text-muted">Задание {i + 1}</p>
                <p className="mt-1 text-base text-ink"><MathText text={r.statement} /></p>
                <p className={`mt-1 text-base ${r.correct ? "text-teal" : r.skipped ? "text-muted" : "missText text-brick"}`}>
                  {r.skipped ? "Пропущено" : `Твой ответ: ${r.answer}. ${r.correct ? "Верно" : "Неверно"}`}
                </p>
              </li>
            ))}
          </ol>
        </details>
      </div>
    );
  }

  const task = tasks?.[index];
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-xl flex-col">
      {header("Проверка №6", tasks ? `${index + 1} из ${tasks.length}. Ответы покажем в конце.` : undefined)}
      {tasks && (
        <div className="mt-3 h-1.5 rounded-full bg-hairline" role="progressbar" aria-label="Пройдено"
             aria-valuemin={0} aria-valuemax={tasks.length} aria-valuenow={index}>
          <div className="h-1.5 rounded-full bg-indigo transition-[width]" style={{ width: `${(index / tasks.length) * 100}%` }} />
        </div>
      )}

      {!tasks && busy && <div className="mt-8"><Skeleton lines={3} label="Загружаем проверку" /></div>}
      {!tasks && !busy && error && (
        <div className="mt-8 space-y-3">
          <p className="text-base text-brick">{error}</p>
          <button type="button" onClick={() => void load()} className="ui-button ui-button-secondary focus-ring rounded-xl border border-hairline px-4 py-2.5 text-base text-ink">Ещё раз</button>
        </div>
      )}

      {task && (
        <article aria-label="Задание" className="mt-7 flex flex-1 flex-col">
          <p className="text-[19px] leading-relaxed text-ink"><MathText text={task.statement} /></p>
          <div className="mt-6">
            <AnswerKeys question={task.statement} ogeNumber={6} inputId="blitz-answer" value={answer} onChange={setAnswer} />
            <label htmlFor="blitz-answer" className="text-sm text-muted">Ответ</label>
            <input id="blitz-answer" ref={input} value={answer} autoComplete="off" inputMode="text" placeholder="Твой ответ"
                   onChange={(e) => setAnswer(e.target.value)}
                   onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); onNext(); } }}
                   className="focus-ring mt-1 block h-14 w-full rounded-2xl border border-hairline bg-card px-4 text-[20px] font-semibold text-ink" />
          </div>
          {error && <p role="alert" className="mt-3 text-base text-brick">{error}</p>}
          <div className="flex-1" />
          <div className="mt-6 space-y-2 pb-2">
            <button type="button" onClick={onNext} disabled={busy}
                    className="ui-button ui-button-primary focus-ring h-14 w-full rounded-2xl bg-indigo text-[17px] font-bold text-onprimary disabled:opacity-50">
              {busy ? "Проверяем…" : index + 1 === tasks!.length ? "Готово" : "Дальше"}
            </button>
            <button type="button" onClick={() => { setError(null); go(""); }} disabled={busy}
                    className="focus-ring flex h-11 w-full items-center justify-center text-[15px] text-muted hover:text-ink disabled:opacity-50">
              Не знаю, пропустить
            </button>
          </div>
        </article>
      )}
    </div>
  );
}

function steps(n: number): string {
  const d = n % 10, h = n % 100;
  if (d === 1 && h !== 11) return "шаг";
  if (d >= 2 && d <= 4 && (h < 12 || h > 14)) return "шага";
  return "шагов";
}
