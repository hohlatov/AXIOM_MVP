"use client";

import { useEffect, useRef, useState } from "react";
import { ErrorHint } from "@/components/ErrorHint";
import { MathText } from "@/components/MathText";
import { OgeContextBlock, OgeTableView } from "@/components/oge/OgeContextBlock";
import { OgeTaskWithSimilar } from "@/components/oge/OgeTaskWithSimilar";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { Skeleton } from "@/components/Skeleton";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { isPart2, retryItems, taskTable, type OgeReview, type OgeReviewItem, type OgeReviewStatus } from "@/lib/oge";

const STATUS: Record<OgeReviewStatus, { label: string; tone: string }> = {
  correct: { label: "верно", tone: "text-teal" },
  wrong: { label: "неверно", tone: "text-brick" },
  skipped: { label: "не решал", tone: "text-muted" },
  partial: { label: "частично", tone: "text-sigtext" },
  ungraded: { label: "без оценки", tone: "text-muted" },
};

/**
 * Разбор завершённого варианта: по каждому номеру — статус, свой ответ, правильный и решение; несданные раскрыты.
 * «Перерешать ошибки»: по одному, для 6–19 — похожее задание (ответ исходного ученик только что видел), 1–5 — то же;
 * решение идёт как тренировка.
 */
export function OgeVariantReview({ variantId, source }: { variantId: string; source: "finish" | "start_button" }) {
  const [review, setReview] = useState<OgeReview | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState<number | null>(null);   // номер шага в перерешивании; null — список разбора
  const retryTop = useRef<HTMLElement>(null);
  // над разбором стоит карточка с баллом: прокручиваем к самому заданию, а не к началу страницы
  useEffect(() => { if (retry !== null) retryTop.current?.scrollIntoView({ block: "start" }); }, [retry]);

  useEffect(() => {
    let alive = true;
    apiFetch<OgeReview>(`/api/v1/oge/variants/${variantId}/review`)
      .then((r) => {
        if (!alive) return;
        setReview(r);
        track("oge_review_opened", { source, to_retry: retryItems(r.items).length });
      })
      .catch(() => alive && setFailed(true));
    return () => { alive = false; };
  }, [variantId, source]);

  if (failed) return <p role="alert" className="mt-4 text-sm text-brick">Не получилось загрузить разбор. Обнови страницу через минуту.</p>;
  if (!review) return <Skeleton lines={4} label="Загружаем разбор" />;

  const todo = retryItems(review.items);

  if (retry !== null && todo[retry]) {
    const { task, status } = todo[retry];
    return (
      <section ref={retryTop} aria-label="Перерешивание ошибок" className="scroll-mt-20 mt-6 grid grid-cols-1 gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted">Перерешиваем: {retry + 1} из {todo.length}</p>
          <button type="button" className="sb" onClick={() => setRetry(null)}>← К разбору</button>
        </div>
        {task.number <= 5 && <OgeContextBlock context={review.context} />}
        <OgeTaskWithSimilar key={task.id} task={task} review={status === "skipped" ? "skipped" : "wrong"} />
        {retry < todo.length - 1 && (
          <button type="button" className="sb primary justify-self-start" onClick={() => setRetry(retry + 1)}>
            Следующее задание →
          </button>
        )}
      </section>
    );
  }

  return (
    <section aria-label="Разбор варианта" className="mt-6 grid grid-cols-1 gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-xl font-bold text-ink">Разбор варианта</h2>
        {todo.length > 0 && (
          <button
            type="button" className="sb primary"
            onClick={() => { track("oge_review_retry_started", { count: todo.length }); setRetry(0); }}
          >
            Перерешать ошибки ({todo.length})
          </button>
        )}
      </div>
      <OgeContextBlock context={review.context} />
      {review.items.map((item) => <ReviewRow key={item.task.id} item={item} />)}
    </section>
  );
}

function ReviewRow({ item }: { item: OgeReviewItem }) {
  const { task } = item;
  const table = taskTable(task);
  const status = STATUS[item.status];
  return (
    <details open={item.status !== "correct"} className="min-w-0 overflow-x-auto rounded-card border border-hairline bg-card p-4">
      <summary className="focus-ring flex cursor-pointer flex-wrap items-baseline justify-between gap-2">
        <span className="font-display text-lg font-semibold text-ink">Задание {task.number}</span>
        <span data-status={item.status} className={`reviewStatus text-sm font-medium ${status.tone}`}>
          {status.label}{item.score !== null && <span className="ml-2 font-mono">{item.score} из {item.max_score}</span>}
        </span>
      </summary>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
      {table && <OgeTableView table={table} />}
      <TaskVisual number={task.number} visual={task.visual} taskId={task.id} />
      {task.options && (
        <ol className="mt-3 list-decimal pl-6 text-sm text-ink">
          {task.options.map((o, i) => <li key={i}><MathText text={o} /></li>)}
        </ol>
      )}
      <div className="mt-3 space-y-2 text-sm text-ink">
        {item.your_answer === null && item.no_point === "solution" && !isPart2(task.number) && <p>Решение было открыто до твоего ответа.</p>}
        {item.your_answer !== null && <p>Твой ответ: <span className="font-mono">{item.your_answer}</span></p>}
        <ErrorHint title={item.error_title} hint={item.error_hint} />
        <p>Правильный ответ: <span className="font-semibold"><MathText text={item.correct_answer} /></span></p>
        {item.explanation && <p className="leading-relaxed"><MathText text={item.explanation} /></p>}
      </div>
    </details>
  );
}
