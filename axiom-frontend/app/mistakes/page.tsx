"use client";

import { MathText } from "@/components/MathText";
import { ErrorHint } from "@/components/ErrorHint";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { Mistake, MistakeReview, SubmitResult, SUBJECT_LABELS } from "@/lib/progress";

/**
 * Журнал ошибок (M07, S04 — docs/product/user-scenarios). Ошибка — ресурс, а не
 * штраф: разобранная ошибка закрывается, когда ученик через день верно решает
 * похожее задание. Родителю ошибки не передаются.
 */
const STATUS_TEXT: Record<Mistake["status"], string> = {
  open: "Ждёт разбора",
  reviewed: "Разобрана — осталось решить похожее",
  fixed: "Исправлена",
};

export default function MistakesPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const [tab, setTab] = useState<"active" | "fixed">("active");
  const [items, setItems] = useState<Mistake[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (status: "active" | "fixed") => {
    setItems(null);
    try {
      setItems(await apiFetch<Mistake[]>(`/api/v1/mistakes?status=${status}`));
      setError(null);
    } catch {
      setError("Не получилось загрузить журнал");
    }
  }, []);

  useEffect(() => {
    if (user) load(tab);
  }, [user, tab, load]);

  if (authLoading || !user) return null;

  return (
    <Shell>
      <div className="max-w-2xl">
        <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">Журнал ошибок</h1>
        <p className="mt-1 text-sm text-muted">
          Каждая ошибка — подсказка, что подтянуть. Разбери её, а через день реши похожее задание — и она закроется.
          За исправленную ошибку XP больше, чем за лёгкий верный ответ.
        </p>

        <div className="mt-5 flex gap-1 rounded-lg border border-hairline bg-card p-1 w-fit" role="tablist">
          {(["active", "fixed"] as const).map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={`focus-ring rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === t ? "bg-indigo text-onprimary" : "text-muted hover:text-ink"
              }`}
            >
              {t === "active" ? "В работе" : "Исправленные"}
            </button>
          ))}
        </div>

        {error && <p className="mt-6 text-sm text-brick">{error}</p>}
        {!items && !error && <p className="mt-6 text-sm text-muted">Загрузка…</p>}
        {items && items.length === 0 && (
          <p className="mt-6 text-sm text-muted">
            {tab === "active" ? "Сейчас ничего не ждёт разбора." : "Исправленных пока нет — всё впереди."}
          </p>
        )}

        <ul className="mt-6 space-y-3">
          {items?.map((m) => (
            <MistakeItem key={m.id} mistake={m} onChanged={() => load(tab)} />
          ))}
        </ul>
      </div>
    </Shell>
  );
}

function MistakeItem({ mistake, onChanged }: { mistake: Mistake; onChanged: () => void }) {
  const [review, setReview] = useState<MistakeReview | null>(null);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [busy, setBusy] = useState(false);

  async function openReview() {
    setBusy(true);
    try {
      setReview(await apiFetch<MistakeReview>(`/api/v1/mistakes/${mistake.id}/review`, { method: "POST" }));
      track("mistake_review_opened", { task_id: mistake.task_id, topic: mistake.topic, source: "journal" });
    } finally {
      setBusy(false);
    }
  }

  async function submitAnalog(value: string) {
    if (!review?.analog_task || !value.trim()) return;
    setBusy(true);
    try {
      const r = await apiFetch<SubmitResult>("/api/v1/trainer/submit", {
        method: "POST",
        body: JSON.stringify({ task_id: review.analog_task.id, answer: value }),
      });
      track(r.is_correct ? "task_completed" : "task_failed", {
        task_id: review.analog_task.id,
        topic: review.analog_task.topic,
        source: "mistake_journal",
      });
      setResult(r);
    } finally {
      setBusy(false);
    }
  }

  const created = new Date(mistake.created_at).toLocaleDateString("ru-RU", { day: "numeric", month: "long" });
  const analog = review?.analog_task;

  return (
    <li className="rounded-card border border-hairline bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium uppercase tracking-wide text-sigtext">
          {SUBJECT_LABELS[mistake.subject] ?? mistake.subject} · {mistake.topic}
        </span>
        <span className="text-muted">
          {created} · {STATUS_TEXT[mistake.status]}
        </span>
      </div>
      <p className="mt-2 text-sm text-ink leading-relaxed"><MathText text={mistake.question} /></p>
      <p className="mt-1 text-sm text-muted">
        Твой ответ: <span className="font-mono">{mistake.submitted_answer}</span>
      </p>

      {mistake.status !== "fixed" && !review && (
        <Button variant="secondary" className="mt-3" onClick={openReview} disabled={busy}>
          Разобрать
        </Button>
      )}

      {review && (
        <div className="mt-4 space-y-3 border-t border-hairline pt-4 text-sm">
          <ErrorHint title={review.mistake.error_title} hint={review.mistake.error_hint} />
          <p className="text-ink">
            Ответ: <span className="font-semibold"><MathText text={review.correct_answer} /></span>
          </p>
          <p className="text-ink leading-relaxed"><MathText text={review.explanation} /></p>

          {analog ? (
            <div className="rounded-lg bg-paper p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Похожее задание</p>
              <p className="mt-2 text-ink leading-relaxed"><MathText text={analog.question} /></p>
              {!result ? (
                analog.options ? (
                  <div className="mt-3 flex flex-col gap-2">
                    {analog.options.map((opt) => (
                      <button
                        key={opt}
                        onClick={() => submitAnalog(opt)}
                        disabled={busy}
                        className="focus-ring text-left rounded-lg border border-hairline bg-card px-4 py-2 text-sm text-ink hover:bg-paper disabled:opacity-50"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                ) : (
                  <form
                    className="mt-3 flex gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      submitAnalog(answer);
                    }}
                  >
                    <input
                      id={`analog-${mistake.id}`}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      placeholder="Твой ответ"
                      autoComplete="off"
                      className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3 py-2 text-sm"
                    />
                    <Button type="submit" disabled={busy}>
                      Проверить
                    </Button>
                  </form>
                )
              ) : (
                <div className="mt-3 space-y-2">
                  <p className={result.is_correct ? "font-medium text-teal" : "text-ink"}>
                    {result.is_correct ? (
                      `Верно${result.xp_awarded ? ` · +${result.xp_awarded} XP` : ""}`
                    ) : (
                      <>
                        Не сошлось. Ответ: <MathText text={result.correct_answer} />
                      </>
                    )}
                  </p>
                  {result.mistakes_fixed > 0 ? (
                    <p className="text-ink">Ошибка исправлена.</p>
                  ) : result.is_correct ? (
                    <p className="text-muted">
                      Ошибка закроется, когда похожее задание будет решено хотя бы через день после неё — так проверяется, что
                      понимание держится.
                    </p>
                  ) : (
                    <p className="text-muted"><MathText text={result.explanation} /></p>
                  )}
                  <button onClick={onChanged} className="focus-ring text-sm font-medium text-sigtext hover:underline">
                    Обновить журнал
                  </button>
                </div>
              )}
            </div>
          ) : (
            <p className="text-muted">Других заданий по этой теме в банке пока нет.</p>
          )}
        </div>
      )}
    </li>
  );
}
