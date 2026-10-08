"use client";

import { useEffect, useRef, useState } from "react";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { MathText } from "@/components/MathText";
import { ErrorHint } from "@/components/ErrorHint";
import { SUBJECT_LABELS, SubmitResult, Task } from "@/lib/progress";
import { ENABLED_SUBJECTS, HAS_SUBJECT_CHOICE, Subject } from "@/lib/subjects";

export default function TrainerPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const [subject, setSubject] = useState<Subject>("math");
  const [task, setTask] = useState<Task | null>(null);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showSolution, setShowSolution] = useState(false);
  const taskStartedAtRef = useRef<number | null>(null);

  async function loadNext() {
    setLoading(true);
    setResult(null);
    setAnswer("");
    setError(null);
    setShowSolution(false);
    try {
      const t = await apiFetch<Task>(`/api/v1/trainer/next-task?subject=${subject}`);
      setTask(t);
      taskStartedAtRef.current = Date.now();
      track("task_started", { subject: t.subject, topic: t.topic, task_id: t.id, difficulty: t.difficulty });
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 404
          ? "Для этого предмета пока нет заданий"
          : "Не удалось загрузить задание"
      );
      setTask(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!user) return;
    loadNext();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, subject]);

  async function handleSubmit(chosenAnswer?: string) {
    const value = chosenAnswer ?? answer;
    if (!value.trim()) {
      setError("Введи ответ перед проверкой");
      return;
    }
    if (!task) return;
    setSubmitting(true);
    setError(null);
    try {
      const r = await apiFetch<SubmitResult>("/api/v1/trainer/submit", {
        method: "POST",
        body: JSON.stringify({ task_id: task.id, answer: value }),
      });
      const timeToAnswerSeconds = taskStartedAtRef.current
        ? Math.round((Date.now() - taskStartedAtRef.current) / 1000)
        : null;
      const eventProps = {
        task_id: task.id,
        subject: task.subject,
        topic: task.topic,
        difficulty: task.difficulty,
        time_to_answer_seconds: timeToAnswerSeconds,
      };
      track(r.is_correct ? "task_completed" : "task_failed", eventProps);
      setResult(r);
    } catch {
      setError("Не получилось проверить ответ. Проверь соединение и попробуй ещё раз.");
    } finally {
      setSubmitting(false);
    }
  }

  if (authLoading || !user) return null;

  return (
    <Shell>
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">Свободная практика</h1>
          <p className="mt-1 text-sm text-muted">Задания без плана. XP и журнал ошибок работают, в ритм недели не засчитывается.</p>
        </div>
        {HAS_SUBJECT_CHOICE && (
        <div className="flex gap-1 rounded-lg border border-hairline bg-card p-1">
          {ENABLED_SUBJECTS.map((s) => (
            <button
              key={s}
              onClick={() => setSubject(s)}
              className={`focus-ring rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                subject === s ? "bg-indigo text-onprimary" : "text-muted hover:text-ink"
              }`}
            >
              {SUBJECT_LABELS[s]}
            </button>
          ))}
        </div>
        )}
      </div>

      <div className="mt-6 max-w-xl">
        {loading && <p className="text-sm text-muted">Загрузка задания…</p>}

        {!loading && error && !task && <p className="text-sm text-brick">{error}</p>}

        {!loading && task && (
          <div className="rounded-card border border-hairline bg-card p-6">
            <p className="text-xs font-medium text-sigtext uppercase tracking-wide">
              {task.topic}
            </p>
            <p className="mt-3 text-base text-ink leading-relaxed"><MathText text={task.question} /></p>

            {!result ? (
              <div className="mt-5">
                {task.options ? (
                  <div className="flex flex-col gap-2">
                    {task.options.map((opt) => (
                      <button
                        key={opt}
                        onClick={() => handleSubmit(opt)}
                        disabled={submitting}
                        className="focus-ring text-left rounded-lg border border-hairline px-4 py-2.5 text-sm text-ink hover:bg-paper disabled:opacity-50"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex gap-2">
                    <input
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
                      placeholder="Твой ответ"
                      className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
                    />
                    <Button onClick={() => handleSubmit()} disabled={submitting}>
                      {submitting ? "Проверяем…" : "Проверить"}
                    </Button>
                  </div>
                )}
                {error && <p className="mt-2 text-sm text-brick">{error}</p>}
              </div>
            ) : (
              <div className="mt-5">
                {result.is_correct ? (
                  <div className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-teal-soft px-4 py-3 text-sm">
                    <span className="font-medium text-teal">Верно</span>
                    {result.xp_awarded > 0 && <span className="font-mono text-teal">+{result.xp_awarded} XP</span>}
                  </div>
                ) : (
                  <div className="rounded-lg bg-paper px-4 py-3 text-sm text-ink">
                    Не сошлось. Ошибка записана в журнал — к ней можно вернуться.
                  </div>
                )}
                {result.is_correct && result.mistakes_fixed > 0 && (
                  <p className="mt-3 text-sm text-ink">Старая ошибка по этой теме исправлена.</p>
                )}
                {!result.is_correct && <ErrorHint title={result.error_title} hint={result.error_hint} className="mt-3" />}
                {(result.is_correct || showSolution) && (
                  <div className="mt-3 space-y-1 text-sm">
                    {!result.is_correct && (
                      <p className="text-ink">
                        Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span>
                      </p>
                    )}
                    <p className="text-ink leading-relaxed"><MathText text={result.explanation} /></p>
                  </div>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  {!result.is_correct && !showSolution && (
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setShowSolution(true);
                        if (result.mistake_id) {
                          track("mistake_review_opened", { task_id: task.id, topic: task.topic, source: "trainer" });
                          apiFetch(`/api/v1/mistakes/${result.mistake_id}/review`, { method: "POST" }).catch(() => {});
                        }
                      }}
                    >
                      Показать решение
                    </Button>
                  )}
                  <Button onClick={loadNext}>Следующее задание</Button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </Shell>
  );
}
