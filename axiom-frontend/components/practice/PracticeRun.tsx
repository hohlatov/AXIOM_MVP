"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnswerKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Skeleton } from "@/components/Skeleton";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import { ApiError, apiFetch } from "@/lib/api";
import { answerKey } from "@/lib/answerKey";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { useHelpEnabled } from "@/lib/auth";
import {
  hintSteps, type PracticeCheck, type PracticeHint, type PracticeLesson, type PracticeProgress, type PracticeTask,
} from "@/lib/practice";

// как записать ответ, если в нём не одно число (её проверка понимает и другие записи)
const PLACEHOLDER: Record<string, string> = { number_set: "Например: -2; 3", interval: "Например: (-∞; 5]" };

type Help = { steps: string[]; shown: number; lesson: PracticeLesson | null };

/**
 * Решаем по шагам (макет 26.10.2026, экраны 2–3): одно задание на экране, «?» — подсказка, «Проверить».
 * После ошибки — одна строка, что не так, и подсказка по одному шагу. Верно — сразу «Дальше».
 */
export function PracticeRun({ number, branch, level, start, onExit }: {
  number: number; branch: string; level: number; start: PracticeProgress; onExit: () => void;
}) {
  const helpEnabled = useHelpEnabled();   // контрольной группе эксперимента кнопки «?» нет
  const [progress, setProgress] = useState(start);
  const [task, setTask] = useState<PracticeTask | null>(start.task);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<PracticeCheck | null>(null);
  const [help, setHelp] = useState<Help | null>(null);
  const [passed, setPassed] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const next = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const t = await apiFetch<PracticeTask>(`/api/v1/practice/${number}/next`, {
        method: "POST", body: JSON.stringify({ branch, difficulty: level }),
      });
      setTask(t);
      setAnswer("");
      setResult(null);
      setHelp(null);
      setPassed(null);
      track("task_started", { task_id: t.id, source: "practice", number });
    } catch (e) {
      setError(e instanceof ApiError && e.status !== 500 ? e.message : "Не получилось загрузить задание. Проверь соединение.");
    } finally {
      setBusy(false);
    }
  }, [number, branch, level]);

  useEffect(() => { if (!start.task) void next(); }, [start.task, next]);

  async function check() {
    if (!task) return;
    if (!answer.trim()) {
      setError("Сначала впиши ответ");
      input.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      // повтор того же ответа после обрыва уходит с тем же ключом — сервер не засчитает его второй раз (E3)
      const r = await apiFetch<PracticeCheck>(`/api/v1/practice/${number}/check`, {
        method: "POST", body: JSON.stringify({ branch, task_id: task.id, answer }),
        headers: { "Idempotency-Key": answerKey(`practice:${number}:${branch}`, task.id, answer) },
      });
      track(r.correct ? "task_completed" : "task_failed", { task_id: task.id, source: "practice", number, assisted: !!help });
      if (r.correct && r.progress.completed_stages > progress.completed_stages) {
        const done = r.progress.stages.filter((s) => s.completed).map((s) => s.title);
        setPassed(done[done.length - 1] ?? null);
      }
      setProgress(r.progress);
      setResult(r);
      if (!r.correct) {
        const steps = hintSteps(r.hint, r.lesson);
        setHelp(steps.length ? { steps, shown: 1, lesson: r.lesson } : null);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) { await next(); return; }
      setError(clarification(e, "practice") ?? (e instanceof ApiError && e.status === 422 ? e.message
        : e instanceof ApiError && e.status === 503 ? "Проверка сейчас недоступна. Попробуй через минуту."
        : "Не получилось проверить. Проверь соединение и попробуй ещё раз."));
    } finally {
      setBusy(false);
    }
  }

  async function askHint() {
    if (!task) return;
    if (help) { setHelp({ ...help, shown: Math.min(help.steps.length, help.shown + 1) }); return; }
    setBusy(true);
    setError(null);
    try {
      const h = await apiFetch<PracticeHint>(`/api/v1/practice/${number}/hint`, {
        method: "POST", body: JSON.stringify({ branch, task_id: task.id, answer }),
      });
      const steps = hintSteps(h.hint, h.lesson);
      setHelp(steps.length ? { steps, shown: 1, lesson: h.lesson } : null);
      if (!steps.length) setError("Для этого задания подсказки пока нет");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) { await next(); return; }
      setError("Подсказка сейчас недоступна");
    } finally {
      setBusy(false);
    }
  }

  const solved = result?.correct === true;
  const total = progress.stages.length || 1;
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-xl flex-col">
      <div className="flex items-center gap-3">
        <button type="button" onClick={onExit} aria-label="Назад к выбору"
                className="focus-ring grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-card text-ink">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] text-muted">{progress.title} · шаг {Math.min(progress.current_stage, total)} из {total}</p>
          <div className="mt-1.5 h-1.5 rounded-full bg-hairline" role="progressbar" aria-label="Пройдено"
               aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress.percent}>
            <div className="h-1.5 rounded-full bg-indigo transition-[width]" style={{ width: `${progress.percent}%` }} />
          </div>
        </div>
      </div>

      {!task && busy && <div className="mt-8"><Skeleton lines={3} label="Подбираем задание" /></div>}
      {!task && !busy && error && (
        <div className="mt-8 space-y-3">
          <p className="text-base text-brick">{error}</p>
          <button type="button" onClick={() => void next()} className="focus-ring rounded-xl border border-hairline px-4 py-2.5 text-base text-ink">Ещё раз</button>
        </div>
      )}

      {task && (
        <article aria-label="Задание" className="mt-7 flex flex-1 flex-col">
          {task.skill && <span className="self-start rounded-lg bg-raised px-2.5 py-1 text-[13px] text-muted">{task.skill}</span>}
          <p className="mt-3 text-[19px] leading-relaxed text-ink"><MathText text={task.statement} /></p>
          {task.graph_spec && <PracticeVisual spec={task.graph_spec} />}
          {task.diagram && <PracticeVisual spec={task.diagram} />}

          {result && !solved && (
            <div role="status" className="mt-5 flex gap-3 rounded-2xl bg-amber-soft px-4 py-3.5">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
                   aria-hidden="true" className="mt-0.5 shrink-0 text-amber"><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" /></svg>
              <p className="text-base text-ink"><MathText text={result.verdict || "Пока неверно"} /></p>
            </div>
          )}

          {solved && (
            <div role="status" className="success-pop mt-5 rounded-2xl bg-teal-soft px-4 py-3.5">
              <p className="text-base font-semibold text-teal">Верно!</p>
              {passed && <p className="mt-1 text-base text-ink">Шаг «{passed}» пройден</p>}
            </div>
          )}

          {help && !solved && (
            <section aria-label="Подсказка" className="mt-5">
              <p className="text-sm text-muted">Подсказка {help.shown} из {help.steps.length}</p>
              <ol className="mt-2 space-y-2">
                {help.steps.slice(0, help.shown).map((s, i) => (
                  <li key={i} className="rounded-2xl border border-hairline bg-card px-4 py-3 text-base leading-relaxed text-ink">
                    <MathText text={s} />
                  </li>
                ))}
              </ol>
              {help.shown < help.steps.length && (
                <button type="button" onClick={() => void askHint()}
                        className="focus-ring mt-1 min-h-11 px-1 text-base font-semibold text-sigtext">Ещё подсказка</button>
              )}
              {help.shown === help.steps.length && (help.lesson?.rule || help.lesson?.example.length) ? (
                <details className="mt-2 rounded-2xl bg-paper px-4 py-3 text-base text-ink">
                  <summary className="cursor-pointer font-medium">Правило и пример</summary>
                  {help.lesson?.rule && <p className="mt-2"><MathText text={help.lesson.rule} /></p>}
                  {help.lesson?.example.map((x, i) => <p key={i} className="mt-2"><MathText text={x} /></p>)}
                </details>
              ) : null}
            </section>
          )}

          {!solved && !!task.options?.length && (
            <ol aria-label="Варианты" className="mt-5 space-y-2">
              {task.options.map((o, i) => {
                const picked = answer.trim() === String(i + 1);
                return (
                  <li key={i}>
                    <button type="button" onClick={() => setAnswer(String(i + 1))} aria-pressed={picked}
                            className={`focus-ring flex min-h-12 w-full items-center gap-3 rounded-2xl border bg-card px-4 py-2.5 text-left text-base text-ink ${picked ? "border-2 border-indigo" : "border-hairline"}`}>
                      <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-raised text-sm font-semibold">{i + 1}</span>
                      <MathText text={o} />
                    </button>
                  </li>
                );
              })}
            </ol>
          )}

          {!solved && (
            <div className="mt-6">
              <AnswerKeys question={task.statement} ogeNumber={number} answerType={task.answer_type} inputId="practice-answer" value={answer} onChange={setAnswer} />
              <label htmlFor="practice-answer" className="text-sm text-muted">Ответ</label>
              <input id="practice-answer" ref={input} value={answer} autoComplete="off" inputMode="text" placeholder={PLACEHOLDER[task.answer_type] ?? "Твой ответ"}
                     onChange={(e) => setAnswer(e.target.value)}
                     onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void check(); } }}
                     className="focus-ring mt-1 block h-14 w-full rounded-2xl border border-hairline bg-card px-4 text-[20px] font-semibold text-ink" />
              {/* как записать ответ: короткое сразу, длинное (№15, три строки) — только после ошибки */}
              {task.unit_help && (task.unit_help.length <= 60 || result) && (
                <p className="mt-1.5 text-sm text-muted"><MathText text={task.unit_help} /></p>
              )}
            </div>
          )}

          {error && task && <p role="alert" className="mt-3 text-base text-brick">{error}</p>}

          <div className="flex-1" />
          <div className="mt-6 flex gap-2.5 pb-2">
            {solved ? (
              <button type="button" onClick={() => void next()} disabled={busy}
                      className="focus-ring h-14 flex-1 rounded-2xl bg-indigo text-[17px] font-bold text-onprimary disabled:opacity-50">
                Дальше
              </button>
            ) : (
              <>
                {helpEnabled && (
                  <button type="button" onClick={() => void askHint()} disabled={busy || (!!help && help.shown >= help.steps.length)}
                          aria-label="Подсказка"
                          className="focus-ring grid h-14 w-14 shrink-0 place-items-center rounded-2xl border border-hairline bg-card text-[22px] font-bold text-ink disabled:opacity-40">
                    ?
                  </button>
                )}
                <button type="button" onClick={() => void check()} disabled={busy}
                        className="focus-ring h-14 flex-1 rounded-2xl bg-indigo text-[17px] font-bold text-onprimary disabled:opacity-50">
                  {busy ? "Проверяем…" : result ? "Проверить ещё раз" : "Проверить"}
                </button>
              </>
            )}
          </div>
          {/* id карточки её банка не UUID нашего задания — передаём его в контексте сообщения */}
          <ReportProblem kind="task" context={{ practice_task: task.id, statement: task.statement, ...(result ? { student_answer: answer } : {}) }} />
        </article>
      )}
    </div>
  );
}
