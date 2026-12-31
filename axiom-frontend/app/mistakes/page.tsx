"use client";

import { MathText } from "@/components/MathText";
import { AnswerKeys } from "@/components/AnswerKeys";
import { ErrorHint } from "@/components/ErrorHint";
import { CardAnswer, CardExplanation, CardStatement, chosenAnswer, ChosenPicture, Theory } from "@/components/lesson/CardParts";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Info } from "@/components/Info";
import { useRequireAuth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import type { PracticeTask } from "@/lib/practice";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { Skeleton } from "@/components/Skeleton";
import Link from "next/link";
import { RailCard, WithRail } from "@/components/WithRail";
import { CardAnswerResult, Mistake, mistakeLabel, MistakeReview, SubmitResult, SUBJECT_LABELS } from "@/lib/progress";

/**
 * Журнал ошибок (M07, S04 — docs/product/user-scenarios). Ошибка — ресурс, а не
 * штраф: разобранная ошибка закрывается, когда ученик со следующего дня верно решает
 * похожее задание. Ошибки по карточкам занятий «Пути» — CardReview. Родителю ошибки не передаются.
 */
const STATUS_TEXT: Record<Mistake["status"], string> = {
  open: "Ждёт разбора",
  reviewed: "Разобрана, осталось решить похожее",
  fixed: "Исправлена",
};

export default function MistakesPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const [tab, setTab] = useState<"active" | "fixed">("active");
  const [items, setItems] = useState<Mistake[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Все ошибки — для панели статистики справа (список слева показывает только выбранную вкладку)
  const [all, setAll] = useState<Mistake[] | null>(null);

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

  useEffect(() => {
    if (user) apiFetch<Mistake[]>("/api/v1/mistakes?status=all").then(setAll).catch(() => setAll(null));
  }, [user, items]);

  if (authLoading || !user) return null;

  return (
    <Shell>
      <WithRail rail={all && <MistakesRail all={all} />} label="Сводка по ошибкам" mainClassName="max-w-2xl xl:max-w-3xl">
        <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">Журнал ошибок</h1>
        <p className="mt-1 flex items-center gap-2 text-base text-muted">
          Разбери ошибку, на следующий день реши похожее.
          <Info label="Как закрывается ошибка">
            Нажми «Разобрать»: увидишь ответ и решение. Со следующего дня реши похожее задание верно, и ошибка
            закроется. За это дают больше XP, чем за обычный ответ.
          </Info>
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
        {!items && !error && <div className="mt-6 space-y-3"><Skeleton lines={2} /><Skeleton lines={2} /></div>}
        {items && items.length === 0 && (
          <EmptyState
            title={tab === "active" ? "Ошибок в работе нет" : "Исправленных пока нет"}
            text={tab === "active"
              ? "Здесь появятся задания, где ответ не сошёлся."
              : "Ошибка считается исправленной, когда на следующий день ты верно решаешь похожее задание."}
            href={tab === "active" ? "/oge" : "/mistakes"}
            action={tab === "active" ? "Решить вариант ОГЭ" : undefined}
          />
        )}

        <ul className="mt-6 space-y-3">
          {items?.map((m) => (
            <MistakeItem key={m.id} mistake={m} onChanged={() => load(tab)} />
          ))}
        </ul>
      </WithRail>
    </Shell>
  );
}

function EmptyState({ title, text, href, action }: { title: string; text: string; href: string; action?: string }) {
  return (
    <div className="mt-6 rounded-card border border-dashed border-hairline px-6 py-10 text-center">
      <p aria-hidden="true" className="font-mono text-3xl text-sigtext">✓</p>
      <p className="mt-2 font-display text-lg font-semibold text-ink">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-muted">{text}</p>
      {action && (
        <Link href={href} className="ui-button ui-button-primary focus-ring mt-4 inline-flex rounded-lg bg-indigo px-4 py-2 text-sm font-semibold text-onprimary hover:bg-indigo-hover">
          {action}
        </Link>
      )}
    </div>
  );
}

const WEEK = 7 * 24 * 3600 * 1000;

/** Сводка справа: статусы, исправлено за неделю, темы и типовые ошибки, где ошибок больше всего. */
function MistakesRail({ all }: { all: Mistake[] }) {
  const open = all.filter((m) => m.status === "open").length;
  const reviewed = all.filter((m) => m.status === "reviewed").length;
  const fixed = all.filter((m) => m.status === "fixed");
  const fixedWeek = fixed.filter((m) => m.fixed_at && Date.now() - new Date(m.fixed_at).getTime() < WEEK).length;
  const active = all.filter((m) => m.status !== "fixed");
  const top = (key: (m: Mistake) => string | null) => {
    const counts = new Map<string, number>();
    for (const m of active) {
      const k = key(m);
      if (k) counts.set(k, (counts.get(k) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3);
  };
  const topics = top(mistakeLabel);
  const kinds = top((m) => m.error_title ?? null);
  return (
    <>
      <RailCard title="Сводка">
        <dl className="grid grid-cols-3 gap-2 text-center">
          {([["ждут разбора", open], ["разобраны", reviewed], ["за неделю исправлено", fixedWeek]] as const).map(([label, n]) => (
            <div key={label} className="rounded-lg bg-paper px-2 py-2">
              <dd className="font-mono text-xl text-ink">{n}</dd>
              <dt className="text-[11px] leading-tight text-muted">{label}</dt>
            </div>
          ))}
        </dl>
        <p className="mt-2 text-xs text-muted">Всего исправлено: <span className="font-mono text-ink">{fixed.length}</span></p>
      </RailCard>
      {topics.length > 0 && (
        <RailCard title="Где больше всего ошибок">
          <ul className="space-y-1.5 text-sm">
            {topics.map(([t, n]) => (
              <li key={t} className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 break-words text-ink">{t}</span><span className="font-mono text-xs text-muted">{n}</span>
              </li>
            ))}
          </ul>
        </RailCard>
      )}
      {kinds.length > 0 && (
        <RailCard title="Частые типовые ошибки">
          <ul className="space-y-1.5 text-sm text-ink">
            {kinds.map(([k, n]) => <li key={k} className="flex justify-between gap-2"><span>{k}</span><span className="font-mono text-xs text-muted">{n}</span></li>)}
          </ul>
        </RailCard>
      )}
    </>
  );
}

function MistakeItem({ mistake, onChanged }: { mistake: Mistake; onChanged: () => void }) {
  const [review, setReview] = useState<MistakeReview | null>(null);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function openReview() {
    setBusy(true);
    setFailed(false);
    try {
      setReview(await apiFetch<MistakeReview>(`/api/v1/mistakes/${mistake.id}/review`, { method: "POST" }));
      track("mistake_review_opened", { task_id: mistake.task_id ?? mistake.card?.id, topic: mistake.topic, source: "journal" });
    } catch {
      setFailed(true);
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
          {SUBJECT_LABELS[mistake.subject] ?? mistake.subject} · {mistakeLabel(mistake)}
        </span>
        <span className="text-muted">
          {created} · {STATUS_TEXT[mistake.status]}
        </span>
      </div>
      {mistake.card ? <CardStatement card={mistake.card} className="mt-2" />
        : <p className="mt-2 text-sm text-ink leading-relaxed"><MathText text={mistake.question} /></p>}
      <p className="mt-1 text-sm text-muted">
        Твой ответ:{" "}
        {mistake.card ? <span className="font-medium text-ink"><MathText text={chosenAnswer(mistake.card, mistake.submitted_answer)} /></span>
          : <span className="font-mono">{mistake.submitted_answer}</span>}
      </p>
      {mistake.card && <ChosenPicture card={mistake.card} answer={mistake.submitted_answer} />}

      {mistake.status !== "fixed" && !review && (
        <Button variant="secondary" className="mt-3" onClick={openReview} disabled={busy}>
          Разобрать
        </Button>
      )}

      {failed && <p role="alert" className="mt-2 text-sm text-brick">Не получилось открыть разбор. Попробуй ещё раз.</p>}

      {review && (
        <div className="mt-4 space-y-3 border-t border-hairline pt-4 text-sm">
          <ErrorHint title={review.mistake.error_title} hint={review.mistake.error_hint} />
          {review.correct_answer && (
            <p className="text-ink">
              Ответ: <span className="font-semibold"><MathText text={review.correct_answer} /></span>
            </p>
          )}
          {review.explanation && <p className="text-ink leading-relaxed"><MathText text={review.explanation} /></p>}

          {mistake.card ? (
            <CardReview review={review} mistake={mistake} busy={busy} onReview={openReview} onChanged={onChanged} />
          ) : analog ? (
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
                        <MathText text={opt} />
                      </button>
                    ))}
                  </div>
                ) : (
                  <>
                  <div className="mt-3">
                    <AnswerKeys question={analog.question} inputId={`analog-${mistake.id}`} value={answer} onChange={setAnswer} />
                  </div>
                  <form
                    className="mt-1 flex gap-2"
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
                  </>
                )
              ) : (
                <div className="mt-3 space-y-2">
                  <p className={result.is_correct ? "font-medium text-teal" : "text-ink"}>
                    {result.is_correct ? (
                      `Верно${result.xp_awarded ? ` · +${result.xp_awarded} XP` : ""}`
                    ) : (
                      <>
                        Не сошлось.{result.correct_answer && <> Ответ: <MathText text={result.correct_answer} /></>}
                      </>
                    )}
                  </p>
                  {result.mistakes_fixed > 0 ? (
                    <p className="success-pop rounded-lg bg-teal-soft px-3 py-2 font-medium text-teal">Ошибка исправлена!</p>
                  ) : result.is_correct ? (
                    <p className="text-muted">
                      Верно! Ошибка закроется, когда решишь похожее задание завтра или позже.
                    </p>
                  ) : result.explanation ? (
                    <p className="text-muted"><MathText text={result.explanation} /></p>
                  ) : null}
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

/** Разбор ошибки по карточке занятия: правило, пример и похожая карточка. */
function CardReview({ review, mistake, busy, onReview, onChanged }: {
  review: MistakeReview; mistake: Mistake; busy: boolean; onReview: () => void; onChanged: () => void;
}) {
  const { theory, example, analog_card: card } = review;
  return (
    <>
      {theory && <Theory theory={theory} />}
      {example && (
        <div className="rounded-lg bg-paper p-4 text-ink">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Пример</p>
          <p className="mt-2 leading-relaxed"><MathText text={example.question} /></p>
          {example.explanation && <p className="mt-2 whitespace-pre-line leading-relaxed"><MathText text={example.explanation} /></p>}
          {example.answer && <p className="mt-2">Ответ: <span className="font-semibold"><MathText text={example.answer} /></span></p>}
        </div>
      )}
      {review.unavailable && (
        <div role="alert">
          <p className="text-ink">Разбор сейчас не загрузился. Ошибка сохранена, попробуй через пару минут.</p>
          <Button variant="secondary" className="mt-3" onClick={onReview} disabled={busy}>Загрузить ещё раз</Button>
        </div>
      )}
      {card && <SimilarCard key={card.id} card={card} mistakeId={mistake.id} topic={mistake.topic} onReview={onReview} onChanged={onChanged} />}
      {!card && !review.unavailable && mistake.status !== "fixed" && (review.mistake.status === "fixed" ? (
        <div role="status" className="space-y-2">
          <p className="rounded-lg bg-teal-soft px-3 py-2 font-medium text-teal">Эта ошибка уже исправлена.</p>
          <button onClick={onChanged} className="focus-ring text-sm font-medium text-sigtext hover:underline">Обновить журнал</button>
        </div>
      ) : (
        <p className="text-muted">Других заданий на этот навык пока нет.</p>
      ))}
    </>
  );
}

function SimilarCard({ card, mistakeId, topic, onReview, onChanged }: {
  card: PracticeTask; mistakeId: string; topic: string; onReview: () => void; onChanged: () => void;
}) {
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<CardAnswerResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!answer.trim()) { setError("Введи ответ"); return; }
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<CardAnswerResult>(`/api/v1/mistakes/${mistakeId}/answer`, {
        method: "POST", body: JSON.stringify({ card_id: card.id, answer }),
      });
      track(r.is_correct ? "task_completed" : "task_failed", { task_id: card.id, topic, source: "mistake_journal" });
      setResult(r);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) onReview();     // карточка сменилась — берём свежую
      else setError(clarification(e, "mistake_journal") ?? "Не получилось проверить. Попробуй через пару минут.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg bg-paper p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">Похожее задание</p>
      <CardStatement card={card} className="mt-2" />
      {!result ? (
        <div className="mt-3">
          <CardAnswer card={card} inputId={`similar-${mistakeId}`} value={answer} onChange={setAnswer} busy={busy}
                      onSubmit={() => void submit()} submitLabel="Проверить" />
          {error && <p role="alert" className="mt-2 text-sm text-brick">{error}</p>}
        </div>
      ) : (
        <div role="status" className="mt-3 space-y-2">
          <p className={result.is_correct ? "font-medium text-teal" : "text-ink"}>
            {result.is_correct ? `Верно${result.xp_awarded ? ` · +${result.xp_awarded} XP` : ""}`
              : <MathText text={result.verdict || "Не сошлось."} />}
          </p>
          {result.mistakes_fixed > 0 ? (
            <p className="success-pop rounded-lg bg-teal-soft px-3 py-2 font-medium text-teal">Ошибка исправлена!</p>
          ) : result.is_correct ? (
            <p className="text-muted">Ошибка закроется, когда решишь похожее задание завтра или позже.</p>
          ) : (
            <CardExplanation hint={result.hint} lesson={result.lesson} />
          )}
          <button onClick={onChanged} className="focus-ring text-sm font-medium text-sigtext hover:underline">Обновить журнал</button>
        </div>
      )}
    </div>
  );
}
