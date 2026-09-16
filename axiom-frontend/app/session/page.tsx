"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { StateBadge, WeekDots } from "@/components/progress";
import {
  Block,
  BLOCK_LABELS,
  MistakeReview,
  NextTask,
  pluralSessions,
  pluralWeeks,
  Session,
  SessionProgress,
  SessionSummary,
  SkillMapTopic,
  SubmitResult,
  Task,
} from "@/lib/progress";

/**
 * Сессия «План AXIOM» (S03, S04, N01 — docs/product/user-scenarios). Порядок
 * блоков и выбор заданий ведёт сервер; страница показывает задание, принимает
 * ответ и в конце — итог «что выросло».
 */
type Phase = "loading" | "choose_focus" | "task" | "summary" | "error";

const STRUGGLE_STREAK = 3;

export default function SessionPage() {
  const { user, loading: authLoading } = useRequireAuth();
  const [phase, setPhase] = useState<Phase>("loading");
  const [session, setSession] = useState<Session | null>(null);
  const [step, setStep] = useState<NextTask | null>(null);
  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [wrongStreak, setWrongStreak] = useState(0);
  const [levelUp, setLevelUp] = useState<number | null>(null);
  const started = useRef(false);

  const finish = useCallback(async (sessionId: string, reason: "plan_done" | "user_finished") => {
    setPhase("loading");
    try {
      const s = await apiFetch<SessionSummary>(`/api/v1/sessions/${sessionId}/finish`, { method: "POST" });
      track("session_completed", {
        reason,
        counted: s.counted,
        not_counted_reason: s.not_counted_reason,
        active_minutes: s.active_minutes,
        tasks_answered: s.tasks_answered,
        xp_earned: s.xp_earned,
      });
      setSummary(s);
      setPhase("summary");
    } catch {
      setError("Не получилось завершить сессию. Ответы сохранены — попробуй ещё раз.");
      setPhase("error");
    }
  }, []);

  const loadNext = useCallback(
    async (sessionId: string) => {
      try {
        const next = await apiFetch<NextTask>(`/api/v1/sessions/${sessionId}/next-task`);
        setStep(next);
        if (next.switched_focus_from) {
          track("content_exhausted", { topic: next.switched_focus_from });
        }
        if (next.block === "done") {
          await finish(sessionId, "plan_done");
        } else if (next.block === "choose_focus") {
          setPhase("choose_focus");
        } else {
          setPhase("task");
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Не получилось загрузить задание");
        setPhase("error");
      }
    },
    [finish]
  );

  useEffect(() => {
    if (!user || started.current) return;
    started.current = true;
    apiFetch<Session>("/api/v1/sessions", { method: "POST", body: JSON.stringify({ subject: "math" }) })
      .then((s) => {
        setSession(s);
        track("session_started", { resumed: s.resumed, warmup_topics: s.warmup_topics.length });
        return loadNext(s.id);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Не получилось начать сессию");
        setPhase("error");
      });
  }, [user, loadNext]);

  async function chooseFocus(topic: string) {
    if (!session) return;
    setPhase("loading");
    try {
      const s = await apiFetch<Session>(`/api/v1/sessions/${session.id}/focus`, {
        method: "POST",
        body: JSON.stringify({ topic }),
      });
      track("session_focus_changed", { topic, from_options: s.focus_options.some((o) => o.topic === topic) });
      setSession(s);
      setWrongStreak(0);
      await loadNext(s.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось выбрать тему");
      setPhase("error");
    }
  }

  if (authLoading || !user) return null;

  return (
    <Shell>
      <div className="max-w-2xl">
        {phase !== "summary" && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="font-display font-extrabold text-2xl text-ink">Сессия</h1>
            {session && step && phase !== "error" && (
              <button
                onClick={() => finish(session.id, "user_finished")}
                className="focus-ring text-sm font-medium text-muted hover:text-ink"
              >
                Завершить сейчас
              </button>
            )}
          </div>
        )}

        {step && phase !== "summary" && phase !== "error" && <BlockPills progress={step.progress} current={step.block} />}

        {levelUp !== null && phase === "task" && (
          <div className="mt-4 rounded-lg border border-indigo/30 bg-indigo-soft px-4 py-3 text-sm text-ink">
            Уровень {levelUp}. Продолжаем.
          </div>
        )}

        {phase === "loading" && <p className="mt-8 text-sm text-muted">Загрузка…</p>}

        {phase === "error" && (
          <div className="mt-8 space-y-3">
            <p className="text-sm text-brick">{error}</p>
            <Link href="/dashboard" className="focus-ring text-sm font-medium text-indigo hover:underline">
              На главную
            </Link>
          </div>
        )}

        {phase === "choose_focus" && session && <FocusChooser session={session} onChoose={chooseFocus} />}

        {phase === "task" && session && step?.task && (
          <TaskCard
            key={step.task.id}
            sessionId={session.id}
            task={step.task}
            block={step.block}
            switchedFrom={step.switched_focus_from}
            wrongStreak={wrongStreak}
            onAnswered={(r) => {
              setWrongStreak((n) => (r.is_correct ? 0 : n + 1));
              if (r.level_up) {
                setLevelUp(r.level);
                track("level_up", { level: r.level });
              }
            }}
            onNext={() => {
              setLevelUp(null);
              loadNext(session.id);
            }}
            onChangeTopic={() => setPhase("choose_focus")}
          />
        )}

        {phase === "summary" && summary && <Summary summary={summary} />}
      </div>
    </Shell>
  );
}

function BlockPills({ progress, current }: { progress: SessionProgress; current: Block }) {
  const blocks = (["warmup", "focus", "fix"] as const).filter((b) => progress[b].target > 0 || b === current);
  return (
    <ol className="mt-4 flex flex-wrap gap-2" aria-label="Блоки сессии">
      {blocks.map((b) => {
        const active = b === current || (current === "choose_focus" && b === "focus");
        return (
          <li
            key={b}
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              active ? "bg-indigo text-white" : "border border-hairline text-muted"
            }`}
            aria-current={active ? "step" : undefined}
          >
            {BLOCK_LABELS[b]}{" "}
            <span className="font-mono">
              {progress[b].done}/{Math.max(progress[b].target, progress[b].done)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function FocusChooser({ session, onChoose }: { session: Session; onChoose: (topic: string) => void }) {
  const [topics, setTopics] = useState<SkillMapTopic[]>([]);
  const [other, setOther] = useState("");

  useEffect(() => {
    apiFetch<SkillMapTopic[]>("/api/v1/trainer/skill-map?subject=math").then(setTopics).catch(() => setTopics([]));
  }, []);

  return (
    <div className="mt-6">
      <p className="font-display font-bold text-lg text-ink">На чём сфокусируемся?</p>
      <p className="mt-1 text-sm text-muted">Около 20 минут на одной теме. Выбирай сам — вот что предлагаем.</p>
      <div className="mt-4 grid gap-3">
        {session.focus_options.map((o) => (
          <button
            key={o.topic}
            onClick={() => onChoose(o.topic)}
            className="focus-ring flex items-center justify-between gap-4 rounded-card border border-hairline bg-card p-4 text-left hover:border-indigo"
          >
            <span>
              <span className="block font-medium text-ink">{o.topic}</span>
              <span className="mt-0.5 block text-sm text-muted">{o.reason}</span>
            </span>
            <StateBadge state={o.state} />
          </button>
        ))}
      </div>
      {topics.length > session.focus_options.length && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <label htmlFor="other-topic" className="text-sm text-muted">
            Другая тема:
          </label>
          <select
            id="other-topic"
            value={other}
            onChange={(e) => setOther(e.target.value)}
            className="focus-ring rounded-lg border border-hairline bg-white px-3 py-2 text-sm"
          >
            <option value="">выбрать…</option>
            {topics.map((t) => (
              <option key={t.topic} value={t.topic}>
                {t.topic}
              </option>
            ))}
          </select>
          <Button variant="secondary" disabled={!other} onClick={() => onChoose(other)}>
            Выбрать
          </Button>
        </div>
      )}
    </div>
  );
}

function TaskCard({
  sessionId,
  task,
  block,
  switchedFrom,
  wrongStreak,
  onAnswered,
  onNext,
  onChangeTopic,
}: {
  sessionId: string;
  task: Task;
  block: Block;
  switchedFrom: string | null;
  wrongStreak: number;
  onAnswered: (r: SubmitResult) => void;
  onNext: () => void;
  onChangeTopic: () => void;
}) {
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [retried, setRetried] = useState(false);
  const [review, setReview] = useState<MistakeReview | null>(null);
  const [showSolution, setShowSolution] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const startedAt = useRef<number>(0);
  const struggleTracked = useRef(false);

  useEffect(() => {
    startedAt.current = Date.now();
    track("task_started", { subject: task.subject, topic: task.topic, task_id: task.id, block, session_id: sessionId });
  }, [task, block, sessionId]);

  async function submit(value: string) {
    if (!value.trim()) {
      setError("Введи ответ перед проверкой");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const r = await apiFetch<SubmitResult>("/api/v1/trainer/submit", {
        method: "POST",
        body: JSON.stringify({ task_id: task.id, answer: value, session_id: sessionId }),
      });
      track(r.is_correct ? "task_completed" : "task_failed", {
        task_id: task.id,
        subject: task.subject,
        topic: task.topic,
        difficulty: task.difficulty,
        block,
        session_id: sessionId,
        retry: retried,
        time_to_answer_seconds: Math.round((Date.now() - startedAt.current) / 1000),
      });
      setResult(r);
      onAnswered(r);
    } catch {
      setError("Не получилось проверить ответ. Проверь соединение и попробуй ещё раз.");
    } finally {
      setSubmitting(false);
    }
  }

  function retry() {
    track("mistake_retry", { task_id: task.id, topic: task.topic });
    setRetried(true);
    setResult(null);
    setAnswer("");
    startedAt.current = Date.now();
  }

  async function openReview() {
    setShowSolution(true);
    if (!result?.mistake_id || review) return;
    track("mistake_review_opened", { task_id: task.id, topic: task.topic, source: "session" });
    try {
      setReview(await apiFetch<MistakeReview>(`/api/v1/mistakes/${result.mistake_id}/review`, { method: "POST" }));
    } catch {
      // разбор всё равно показываем — текст решения уже пришёл в ответе на проверку
    }
  }

  const struggling = !!result && !result.is_correct && wrongStreak >= STRUGGLE_STREAK;
  useEffect(() => {
    if (struggling && !struggleTracked.current) {
      struggleTracked.current = true;
      track("struggle_detected", { topic: task.topic, streak: wrongStreak });
    }
  }, [struggling, task.topic, wrongStreak]);

  return (
    <div className="mt-6">
      {switchedFrom && (
        <p className="mb-3 text-sm text-muted">
          Задания по теме «{switchedFrom}» в банке закончились — переходим к соседней. Мы уже знаем, что их нужно добавить.
        </p>
      )}
      <div className="rounded-card border border-hairline bg-card p-6">
        <p className="text-xs font-medium uppercase tracking-wide text-indigo">
          {block !== "done" && block !== "choose_focus" ? BLOCK_LABELS[block] : ""} · {task.topic}
        </p>
        <p className="mt-3 text-base text-ink leading-relaxed">{task.question}</p>

        {!result ? (
          <div className="mt-5">
            {task.options ? (
              <div className="flex flex-col gap-2">
                {task.options.map((opt) => (
                  <button
                    key={opt}
                    onClick={() => submit(opt)}
                    disabled={submitting}
                    className="focus-ring text-left rounded-lg border border-hairline px-4 py-2.5 text-sm text-ink hover:bg-paper disabled:opacity-50"
                  >
                    {opt}
                  </button>
                ))}
              </div>
            ) : (
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  submit(answer);
                }}
              >
                <input
                  id="session-answer"
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  placeholder="Твой ответ"
                  autoComplete="off"
                  className="focus-ring flex-1 rounded-lg border border-hairline bg-white px-3.5 py-2.5 text-sm text-ink"
                />
                <Button type="submit" disabled={submitting}>
                  {submitting ? "Проверяем…" : "Проверить"}
                </Button>
              </form>
            )}
            {error && <p className="mt-2 text-sm text-brick">{error}</p>}
          </div>
        ) : result.is_correct ? (
          <div className="mt-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-teal-soft px-4 py-3 text-sm">
              <span className="font-medium text-teal">Верно</span>
              {result.xp_awarded > 0 && <span className="font-mono text-teal">+{result.xp_awarded} XP</span>}
            </div>
            {result.mistakes_fixed > 0 && (
              <p className="mt-3 text-sm text-ink">
                Старая ошибка по этой теме исправлена — это самое ценное, что можно сделать за задание.
              </p>
            )}
            {retried && <p className="mt-3 text-sm text-muted">Со второй попытки — засчитано, но без бонуса первой.</p>}
            <Button onClick={onNext} className="mt-4">
              Дальше
            </Button>
          </div>
        ) : (
          <div className="mt-5">
            <div className="rounded-lg bg-paper px-4 py-3 text-sm text-ink">
              {struggling
                ? "Три подряд не сошлись. Скорее всего, не хватает одного шага — давай найдём какого."
                : "Не сошлось. Разберём, где расхождение?"}
            </div>

            {showSolution ? (
              <div className="mt-4 space-y-2 text-sm">
                <p className="text-ink">
                  Ответ: <span className="font-mono font-semibold">{result.correct_answer}</span>
                  <span className="text-muted"> · твой: </span>
                  <span className="font-mono">{review?.mistake.submitted_answer ?? answer}</span>
                </p>
                <p className="text-ink leading-relaxed">{result.explanation}</p>
                <p className="text-muted">
                  Ошибка записана в журнал. Похожее задание попадётся в работе над ошибками или в разминке через день —
                  решишь его, и ошибка закроется.
                </p>
              </div>
            ) : null}

            <div className="mt-4 flex flex-wrap gap-2">
              {!retried && !showSolution && (
                <Button variant="secondary" onClick={retry}>
                  Ещё раз
                </Button>
              )}
              {!showSolution && (
                <Button
                  variant="secondary"
                  onClick={() => {
                    if (struggling) track("struggle_option_selected", { option: "review" });
                    openReview();
                  }}
                >
                  Разобрать
                </Button>
              )}
              {struggling && block === "focus" && (
                <Button
                  variant="secondary"
                  onClick={() => {
                    track("struggle_option_selected", { option: "change_topic" });
                    onChangeTopic();
                  }}
                >
                  Сменить тему
                </Button>
              )}
              <Button onClick={onNext}>Дальше</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const NOT_COUNTED_TEXT: Record<string, string> = {
  too_short:
    "В ритм сессия не попала: засчитываются 20 минут активной работы или весь план целиком, но не быстрее 8 минут. Ответы и XP при этом сохранены.",
  already_counted_today: "Сегодня сессия уже засчитана — в ритм идёт одна в день. XP и навыки за эту тоже сохранены.",
  empty: "В этой сессии не было ответов.",
};

function Summary({ summary }: { summary: SessionSummary }) {
  useEffect(() => {
    track("session_summary_viewed", { counted: summary.counted, xp_earned: summary.xp_earned });
  }, [summary]);

  const grown = summary.topics.filter(
    (t) => t.state_before !== t.state_after || (t.ability_after ?? 0) > (t.ability_before ?? 0)
  );
  const left = Math.max(0, summary.rhythm.goal - summary.rhythm.done_this_week);

  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-indigo">Итог сессии</p>
      <h1 className="mt-1 font-display font-extrabold text-2xl text-ink">
        {summary.counted ? "Сессия засчитана" : "Сессия завершена"}
      </h1>
      {summary.level_up && (
        <p className="mt-3 rounded-lg border border-indigo/30 bg-indigo-soft px-4 py-3 text-sm text-ink">
          Новый уровень: <span className="font-mono font-semibold">{summary.level}</span>
        </p>
      )}

      <dl className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["Минут", summary.active_minutes],
          ["Заданий", summary.tasks_answered],
          ["Верно", summary.correct_answers],
          ["XP", `+${summary.xp_earned}`],
        ].map(([label, value]) => (
          <div key={label} className="rounded-card border border-hairline bg-card p-4">
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="mt-1 font-mono text-2xl font-semibold text-ink">{value}</dd>
          </div>
        ))}
      </dl>

      <section className="mt-6 rounded-card border border-hairline bg-card p-5">
        <h2 className="font-medium text-ink">Что изменилось</h2>
        {summary.topics.length === 0 ? (
          <p className="mt-2 text-sm text-muted">Ответов не было — карта навыков не изменилась.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {summary.topics.map((t) => (
              <li key={t.topic} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="text-ink">{t.topic}</span>
                <span className="flex items-center gap-2">
                  {t.state_before !== t.state_after && (
                    <>
                      <StateBadge state={t.state_before} />
                      <span className="text-muted" aria-label="стало">→</span>
                    </>
                  )}
                  <StateBadge state={t.state_after} />
                  <span className="w-20 text-right font-mono text-xs text-muted">
                    {t.ability_before === null ? "—" : `${Math.round(t.ability_before * 100)}%`} →{" "}
                    {t.ability_after === null ? "—" : `${Math.round(t.ability_after * 100)}%`}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
        {grown.length === 0 && summary.topics.length > 0 && (
          <p className="mt-3 text-sm text-muted">
            Сегодня без видимого роста — так бывает: ошибки записаны, и следующая сессия начнётся с них.
          </p>
        )}
        {(summary.mistakes_opened > 0 || summary.mistakes_fixed > 0) && (
          <p className="mt-4 text-sm text-ink">
            {summary.mistakes_fixed > 0 && `Исправлено старых ошибок: ${summary.mistakes_fixed}. `}
            {summary.mistakes_opened > 0 && `Новых в журнале: ${summary.mistakes_opened} — вернёмся к ним.`}
          </p>
        )}
      </section>

      <section className="mt-4 rounded-card border border-hairline bg-card p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-medium text-ink">Ритм недели</h2>
          <p className="text-sm text-muted">
            Серия: <span className="font-mono text-ink">{pluralWeeks(summary.rhythm.current_streak)}</span>
          </p>
        </div>
        <div className="mt-4 max-w-sm">
          <WeekDots rhythm={summary.rhythm} />
        </div>
        <p className="mt-4 text-sm text-ink">
          {summary.counted
            ? left > 0
              ? `Ещё ${pluralSessions(left)} — и неделя в ритме.`
              : "Неделя в ритме."
            : NOT_COUNTED_TEXT[summary.not_counted_reason ?? "too_short"]}
        </p>
      </section>

      <div className="mt-6 flex flex-wrap gap-3">
        <Link
          href="/dashboard"
          className="focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-hover"
        >
          На главную
        </Link>
        {summary.mistakes_opened > 0 && (
          <Link
            href="/mistakes"
            className="focus-ring rounded-lg border border-hairline bg-card px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper"
          >
            Журнал ошибок
          </Link>
        )}
      </div>
    </div>
  );
}
