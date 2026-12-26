"use client";

import { useRef, useState } from "react";
import { ErrorHint } from "@/components/ErrorHint";
import { AnswerKeys, needsIntervalKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { Button } from "@/components/ui";
import { OgeTableView } from "@/components/oge/OgeContextBlock";
import { OgeHintPanel } from "@/components/oge/OgeHintPanel";
import { ReportProblem } from "@/components/ReportProblem";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { apiFetch } from "@/lib/api";
import { answerKey } from "@/lib/answerKey";
import { clarification } from "@/lib/answerNotation";
import { useHelpEnabled } from "@/lib/auth";
import { track } from "@/lib/analytics";
import {
  FIRST_CHOICE, FIX_ANSWER, SOLUTION_WARNING, noPointNote, retryActions, taskTable,
  type NoPoint, type OgeAnswer, type OgeSolution, type OgeTask,
} from "@/lib/oge";

export type SimilarOffer = { open: () => void; busy: boolean; failed: boolean };

/**
 * Задание ОГЭ с кратким ответом (1–19): условие, таблица и рисунок, варианты ответа (отправляется номер варианта,
 * как в бланке ОГЭ), поле ответа с быстрым вводом ∞ для №13, затем результат, разбор и повторная попытка.
 * Ответ записывается на сервере так же, как в практике: XP, журнал ошибок, карта навыков.
 * В варианте решение приходит отдельным запросом: после просмотра балл за номер не засчитывается.
 */
export function OgeTaskCard({
  task, variantId, solved = false, noPoint, onAnswered, onSolution, similar, source = variantId ? "oge_variant" : "oge_training",
}: {
  task: OgeTask;
  variantId?: string;
  solved?: boolean;
  noPoint?: NoPoint;        // вариант: балл за номер уже не получить
  onAnswered?: (result: OgeAnswer) => void;
  onSolution?: () => void;  // вариант: ученик увидел решение
  similar?: SimilarOffer;   // есть похожие задания: после ошибки предлагаем их вместо повтора того же
  source?: string;          // откуда ответ — для аналитики
}) {
  const help = useHelpEnabled();   // контрольной группе эксперимента подсказок и «Решим вместе» нет
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<OgeAnswer | null>(null);
  const [showSolution, setShowSolution] = useState(false);
  const [opening, setOpening] = useState(false);
  const [openFailed, setOpenFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState("");   // отправленный ответ — для «Сообщить об ошибке»
  const input = useRef<HTMLInputElement>(null);
  const table = taskTable(task);
  const why = result?.no_point ?? noPoint;
  const note = result && !result.counted ? noPointNote(why, result.is_correct) : null;
  const again = retryActions({ similar: !!similar, failed: similar?.failed, choice: !!task.options, solutionShown: showSolution });

  function retry() {
    setResult(null);
    if (again.same !== FIX_ANSWER) setAnswer("");
    setShowSolution(false);
    setOpenFailed(false);
  }

  async function openSolution() {
    if (!result) return;
    let shown = result;
    if (result.solution_hidden) {
      setOpening(true);
      setOpenFailed(false);
      try {
        const s = await apiFetch<OgeSolution>(`/api/v1/oge/variants/${variantId}/solution`, {
          method: "POST", body: JSON.stringify({ number: task.number }),
        });
        shown = { ...result, ...s, solution_hidden: false };
      } catch {
        setOpenFailed(true);
        return;
      } finally {
        setOpening(false);
      }
      setResult(shown);
      onSolution?.();
    }
    setShowSolution(true);
    if (shown.mistake_id) apiFetch(`/api/v1/mistakes/${shown.mistake_id}/review`, { method: "POST" }).catch(() => {});
  }

  async function submit(value: string) {
    if (!value.trim()) {
      setError("Введи ответ");
      return;
    }
    setBusy(true);
    setError(null);
    setSent(value);
    try {
      // повтор того же ответа после обрыва уходит с тем же ключом — сервер не засчитает его второй раз (E3)
      const r = await apiFetch<OgeAnswer>("/api/v1/oge/answer", {
        method: "POST",
        headers: { "Idempotency-Key": answerKey("oge", task.id, value, variantId ?? "") },
        body: JSON.stringify({ task_id: task.id, answer: value, variant_id: variantId ?? null }),
      });
      track(r.is_correct ? "task_completed" : "task_failed", {
        task_id: task.id, topic: task.topic, oge_number: task.number, source,
      });
      setResult(r);
      setShowSolution(false);
      onAnswered?.(r);
    } catch (e) {
      setError(clarification(e, "oge") ?? "Не получилось проверить ответ. Проверь соединение и попробуй ещё раз.");
    } finally {
      setBusy(false);
    }
  }


  return (
    <article aria-label={`Задание ${task.number}`} data-done={solved && !result ? "" : undefined} className="rounded-card border border-hairline bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-display text-[22px] font-bold leading-tight text-ink">
          Задание {task.number}{task.subtopic && <span className="ml-2.5 text-sm font-normal text-muted">{task.subtopic}</span>}
        </h2>
        {solved && !result && <span className="font-mono text-xs text-sigtext">✓ решено</span>}
        {!solved && !result && noPoint && <span className="text-xs text-muted">{noPointNote(noPoint, false)}</span>}
      </div>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
      {table && <OgeTableView table={table} />}
      <TaskVisual number={task.number} visual={task.visual} taskId={task.id} />

      {!result ? (
        <div className="mt-5">
          {task.options && variantId && !solved && !noPoint && <p className="mb-2 text-sm text-muted">{FIRST_CHOICE}</p>}
          {task.options ? (
            <ol className="flex flex-col gap-2" aria-label="Варианты ответа">
              {task.options.map((o, i) => (
                <li key={i}>
                  <button
                    onClick={() => submit(String(i + 1))}
                    disabled={busy}
                    className="focus-ring flex w-full items-center gap-3 rounded-lg border border-hairline px-4 py-2.5 text-left text-sm text-ink hover:bg-paper disabled:opacity-50"
                  >
                    <span className="kbd">{i + 1}</span>
                    <MathText text={o} />
                  </button>
                </li>
              ))}
            </ol>
          ) : (
            <>
              {needsIntervalKeys(task.question, task.number) ? (
                <AnswerKeys question={task.question} ogeNumber={task.number} inputId={`oge-answer-${task.id}`} value={answer}
                            onChange={setAnswer} example={task.answer_format} />
              ) : task.answer_format && <p className="mb-2 text-sm text-muted">{task.answer_format}</p>}
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(answer); }}>
                <input
                  ref={input}
                  id={`oge-answer-${task.id}`}
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  placeholder="Твой ответ"
                  aria-label={`Ответ на задание ${task.number}`}
                  autoComplete="off"
                  className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
                />
                <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : "Проверить"}</Button>
              </form>
            </>
          )}
          {error && <p className="mt-2 text-sm text-brick">{error}</p>}
        </div>
      ) : (
        <div className="mt-5">
          {result.is_correct ? (
            <div className="success-pop flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-teal-soft px-4 py-3 text-sm">
              <span className="font-medium text-teal">Верно</span>
              {result.xp_awarded > 0 && <span className="delta-pop font-mono text-teal">+{result.xp_awarded} XP</span>}
            </div>
          ) : (
            <div className="answerMiss rounded-lg bg-paper px-4 py-3 text-sm text-ink">Не сошлось. Ошибка записана в журнал.</div>
          )}
          {note && <p className="mt-3 text-sm text-ink">{note}</p>}
          {!result.is_correct && <ErrorHint title={result.error_title} hint={result.error_hint} className="mt-3" />}
          {showSolution && (
            <div className="mt-3 space-y-2 text-sm">
              {result.correct_answer && <p className="text-ink">Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span></p>}
              {result.explanation && <p className="leading-relaxed text-ink"><MathText text={result.explanation} /></p>}
            </div>
          )}
          {!result.is_correct && similar?.failed && (
            <p role="alert" className="mt-3 text-sm text-brick">Похожее задание не загрузилось. Попробуй снова или реши пока это.</p>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {!result.is_correct && again.similar && (
              <Button onClick={similar?.open} disabled={similar?.busy}>{similar?.busy ? "Подбираем…" : "Решить похожее"}</Button>
            )}
            {!result.is_correct && again.same && (
              <Button variant="secondary" onClick={retry} disabled={similar?.busy || opening}>{again.same}</Button>
            )}
            {!showSolution && (
              <Button
                variant="secondary"
                onClick={() => void openSolution()}
                disabled={opening}
              >
                {opening ? "Открываем…" : "Показать решение"}
              </Button>
            )}
          </div>
          {!showSolution && result.solution_hidden && !why && <p className="mt-2 text-xs text-muted">{SOLUTION_WARNING}</p>}
          {openFailed && <p role="alert" className="mt-2 text-sm text-brick">Решение не загрузилось. Попробуй ещё раз.</p>}
        </div>
      )}
      {!result?.is_correct && help && (
        <OgeHintPanel taskId={task.id} number={task.number} pointAtRisk={!!variantId && !solved && !why} onFullSolution={onSolution} />
      )}
      <ReportProblem kind="task" taskId={task.id} context={result ? { student_answer: sent } : undefined} />
    </article>
  );
}
