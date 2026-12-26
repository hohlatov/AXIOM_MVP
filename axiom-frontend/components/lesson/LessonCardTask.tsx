"use client";

import { useState } from "react";
import { AnswerKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Button } from "@/components/ui";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { useHelpEnabled } from "@/lib/auth";
import type { LessonAnswer, LessonStep } from "@/lib/learning";
import { hintSteps, type PracticeLesson } from "@/lib/practice";

// как записать ответ, если в нём не одно число (её проверка понимает и другие записи)
const PLACEHOLDER: Record<string, string> = { number_set: "Например: -2; 3", interval: "Например: (-∞; 5]" };

/** Правило навыка, шаги и пример из её движка. Контрольной группе сервер их не присылает. */
export function Theory({ theory }: { theory: PracticeLesson }) {
  return (
    <div className="mt-4 rounded-lg bg-paper p-4 text-sm text-ink">
      {theory.title && <p className="text-xs font-medium uppercase tracking-wide text-muted">{theory.title}</p>}
      {theory.rule && <p className="mt-2 leading-relaxed"><MathText text={theory.rule} /></p>}
      {theory.steps.length > 0 && (
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          {theory.steps.map((s, i) => (
            <li key={i} className="leading-relaxed"><MathText text={s.detail ? `${s.action} ${s.detail}` : s.action} /></li>
          ))}
        </ol>
      )}
      {theory.example.map((x, i) => <p key={i} className="mt-2 leading-relaxed"><MathText text={typeof x === "string" ? x : `${x.top} ${x.operator} ${x.bottom} = ${x.result}`} /></p>)}
    </div>
  );
}

/**
 * Задание занятия из банка Валентины (docs/product/lesson-design-discussion.md). Ход занятия — как у TaskCard на
 * странице занятия: чек без обратной связи, в тренировке «Ещё раз» один раз (верно после разбора — «с помощью»),
 * «Разобрать» — её шаги и правило.
 */
export function LessonCardTask({ step, onNext, onSkipCheck, onAnswered }: {
  step: LessonStep; onNext: () => void; onSkipCheck: () => void; onAnswered: (r: LessonAnswer, phase: string) => void;
}) {
  const card = step.card!;
  const phase = step.phase;
  const helpEnabled = useHelpEnabled();
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<LessonAnswer | null>(null);
  const [retried, setRetried] = useState(false);
  const [showSolution, setShowSolution] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(value: string | null) {
    if (value !== null && !value.trim()) {
      setError("Введи ответ" + (phase === "check" ? " или нажми «Не знаю»" : ""));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<LessonAnswer>(`/api/v1/lessons/${step.id}/answer`, {
        method: "POST", body: JSON.stringify({ card_id: card.id, answer: value, retry: retried }),
      });
      track(r.is_correct === false ? "task_failed" : "task_completed", {
        task_id: card.id, topic: step.topic, phase, retry: retried, lesson_id: step.id, source: "lesson_card",
      });
      if (r.level_up) track("level_up", { level: r.level });
      onAnswered(r, phase);
      if (phase === "check") { onNext(); return; }   // чек — разведка: без обратной связи по каждому заданию
      setResult(r);
    } catch (e) {
      setError(clarification(e, "lesson_card") ?? (e instanceof ApiError && e.status === 503 ? e.message
        : e instanceof ApiError && e.status === 409 ? "Задание уже сменилось. Нажми «Дальше»."
        : "Не получилось отправить ответ. Проверь соединение"));
    } finally {
      setBusy(false);
    }
  }

  function retry() {
    track("mistake_retry", { task_id: card.id, topic: step.topic });
    setRetried(true);
    setResult(null);
    setAnswer("");
  }

  const headline =
    phase === "check" ? "Чек · это не оценка"
      : phase === "control" ? "Контроль: без подсказок"
      : phase === "review" ? "Повторение"
      : `Блок ${step.progress.block} из ${step.progress.blocks}`;
  const steps = result ? hintSteps(result.hint ?? "", result.lesson ?? null) : [];
  const canExplain = helpEnabled && (steps.length > 0 || !!result?.lesson?.rule);

  return (
    <div className="mt-6 rounded-card border border-hairline bg-card p-6">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">{headline}</p>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={card.statement} /></p>
      {card.graph_spec && <PracticeVisual spec={card.graph_spec} />}
      {card.diagram && <PracticeVisual spec={card.diagram} />}

      {!result ? (
        <div className="mt-5">
          {!!card.options?.length && (
            <ol aria-label="Варианты" className="mb-3 space-y-2">
              {card.options.map((o, i) => {
                const picked = answer.trim() === String(i + 1);
                return (
                  <li key={i}>
                    <button type="button" onClick={() => setAnswer(String(i + 1))} aria-pressed={picked} disabled={busy}
                            className={`focus-ring flex w-full items-center gap-3 rounded-lg border px-4 py-2.5 text-left text-sm text-ink hover:bg-paper ${picked ? "border-2 border-indigo" : "border-hairline"}`}>
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-raised text-xs font-semibold">{i + 1}</span>
                      <MathText text={o} />
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
          <AnswerKeys question={card.statement} answerType={card.answer_type} inputId="lesson-card-answer" value={answer} onChange={setAnswer} />
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void submit(answer); }}>
            <input id="lesson-card-answer" value={answer} onChange={(e) => setAnswer(e.target.value)} autoComplete="off"
                   aria-label="Ответ" placeholder={PLACEHOLDER[card.answer_type] ?? "Твой ответ"}
                   className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
            <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : "Ответить"}</Button>
          </form>
          {card.unit_help && <p className="mt-1.5 text-sm text-muted"><MathText text={card.unit_help} /></p>}
          {phase === "check" && (
            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
              <button onClick={() => void submit(null)} disabled={busy} className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Не знаю
              </button>
              <button onClick={onSkipCheck} disabled={busy} className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Я эту тему совсем не знаю
              </button>
            </div>
          )}
          {error && <p role="alert" className="mt-2 text-sm text-brick">{error}</p>}
        </div>
      ) : result.is_correct ? (
        <div className="mt-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-teal-soft px-4 py-3 text-sm">
            <span className="font-medium text-teal">Верно</span>
            {result.xp_awarded > 0 && <span className="font-mono text-teal">+{result.xp_awarded} XP</span>}
          </div>
          {retried && <p className="mt-3 text-sm text-muted">Со второй попытки: засчитано как решённое с помощью.</p>}
          <Button onClick={onNext} className="mt-4">Дальше</Button>
        </div>
      ) : (
        <div className="mt-5">
          <div role="status" className="answerMiss rounded-lg bg-amber-soft px-4 py-3 text-sm text-ink">
            <MathText text={result.verdict || "Не сошлось."} />
          </div>
          {showSolution && (
            <div className="mt-4 space-y-2 text-sm">
              {steps.length > 0 && (
                <ol className="list-decimal space-y-1 pl-5 text-ink">
                  {steps.map((s, i) => <li key={i} className="leading-relaxed"><MathText text={s} /></li>)}
                </ol>
              )}
              {result.lesson && (result.lesson.rule || result.lesson.example.length > 0) && (
                <Theory theory={{ ...result.lesson, steps: [] }} />
              )}
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {phase === "training" && !retried && (
              <Button variant="secondary" onClick={retry}>Ещё раз</Button>
            )}
            {canExplain && !showSolution && (
              <Button variant="secondary" onClick={() => {
                setShowSolution(true);
                track("mistake_review_opened", { task_id: card.id, topic: step.topic, source: "lesson_card" });
              }}>
                Разобрать
              </Button>
            )}
            <Button onClick={onNext}>Дальше</Button>
          </div>
        </div>
      )}
      {/* id карточки её банка не UUID нашего задания — передаём его в контексте сообщения */}
      <ReportProblem kind="task" context={{ practice_task: card.id, statement: card.statement, ...(result ? { student_answer: answer || "не знаю" } : {}) }} />
    </div>
  );
}
