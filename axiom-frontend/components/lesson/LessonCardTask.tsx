"use client";

import { useState } from "react";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Button } from "@/components/ui";
import { CardAnswer, CardExplanation, CardStatement } from "@/components/lesson/CardParts";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { useHelpEnabled } from "@/lib/auth";
import type { LessonAnswer, LessonStep } from "@/lib/learning";
import { hintSteps } from "@/lib/practice";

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
      <CardStatement card={card} />

      {!result ? (
        <div className="mt-5">
          <CardAnswer card={card} inputId="lesson-card-answer" value={answer} onChange={setAnswer} busy={busy}
                      onSubmit={() => void submit(answer)} />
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
          {result.mistakes_fixed > 0 && (
            <p className="mt-3 text-sm text-ink">Старая ошибка по этой теме исправлена.</p>
          )}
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
              <CardExplanation hint={result.hint} lesson={result.lesson} />
              {result.mistake_id && (
                <p className="text-muted">Ошибка в журнале. Завтра дадим похожее задание. Решишь, и она закроется.</p>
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
                if (result.mistake_id) apiFetch(`/api/v1/mistakes/${result.mistake_id}/review`, { method: "POST" }).catch(() => {});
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
