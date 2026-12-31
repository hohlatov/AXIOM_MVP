"use client";

import { MathText } from "@/components/MathText";
import { AnswerKeys } from "@/components/AnswerKeys";
import { ErrorHint } from "@/components/ErrorHint";
import { ReportProblem } from "@/components/ReportProblem";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Shell } from "@/components/Shell";
import { useHelpEnabled, useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { SkillMapTopic } from "@/lib/progress";
import { Info } from "@/components/Info";
import { LastError, TutorContext } from "@/components/TutorContext";
import { Theory } from "@/components/lesson/CardParts";
import { LessonCardTask } from "@/components/lesson/LessonCardTask";
import { LessonIntro, LessonMistake, LessonOpening, LessonTakeaways } from "@/components/lesson/TopicLesson";
import {
  lessonHref, LessonAnswer, LessonStep, LessonSummary, PathData, PathStep, STEP_STATUS_LABELS, TopicLesson, WorkedExample,
} from "@/lib/learning";

/**
 * Занятие по теме — шаги 06–11 пути: обложка → короткий чек → развилка →
 * тренировка блоками по 5 → контроль → итог. Порядок ведёт сервер, страница
 * показывает текущий шаг и отправляет ответы и действия.
 */
export default function LessonPage() {
  return (
    <Suspense fallback={null}>
      <Lesson />
    </Suspense>
  );
}

const ACTION_LABELS: Record<string, string> = {
  intro_done: "Понятно, дальше",
  explain_again: "Объясни иначе",
  start_training: "Тренироваться",
  confirm: "Подтвердить за 3 задания",
  train: "Всё равно потренироваться",
};

function Lesson() {
  const { user, loading } = useRequireAuth();
  const params = useSearchParams();
  const topic = params.get("topic") ?? "";
  const mode = params.get("mode") === "review" ? "review" : "lesson";
  const [cover, setCover] = useState<PathStep | null>(null);
  const [step, setStep] = useState<LessonStep | null>(null);
  const [summary, setSummary] = useState<LessonSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [skill, setSkill] = useState<SkillMapTopic | null>(null);
  const [baseAbility, setBaseAbility] = useState<number | null>(null); // null — карта ещё не загружена
  const skillRequested = useRef(false);
  const [tally, setTally] = useState({ correct: 0, wrong: 0 });
  const [lastError, setLastError] = useState<LastError | null>(null);
  const subject = step?.task?.subject ?? "math";

  const loadSkill = useCallback(
    (initial: boolean) =>
      apiFetch<SkillMapTopic[]>(`/api/v1/trainer/skill-map?subject=${subject}`)
        .then((rows) => {
          const row = rows.find((r) => r.topic === topic) ?? null;
          setSkill(row);
          if (initial) setBaseAbility(row?.ability_score ?? 0); // нетронутая тема стартует с нуля
        })
        .catch(() => {}), // панель — справка: без неё занятие работает
    [subject, topic]
  );

  useEffect(() => {
    if (!user || !topic || !step || skillRequested.current) return;
    skillRequested.current = true;
    void loadSkill(true);
  }, [user, topic, step, loadSkill]);

  function onAnswered(r: LessonAnswer, phase: string) {
    if (phase === "check") return; // чек — разведка: панель не должна выдавать результат по каждому заданию
    setTally((t) => (r.is_correct ? { ...t, correct: t.correct + 1 } : { ...t, wrong: t.wrong + 1 }));
    setLastError(r.is_correct ? null : { title: r.error_title ?? null, hint: r.error_hint ?? null });
    void loadSkill(false);
  }

  useEffect(() => {
    if (!user || !topic) return;
    apiFetch<PathData>("/api/v1/path")
      .then((p) => setCover(p.steps.find((s) => s.topic === topic) ?? null))
      .catch(() => setError("Не получилось загрузить тему"));
  }, [user, topic]);

  const finish = useCallback(async (lessonId: string) => {
    setBusy(true);
    try {
      const s = await apiFetch<LessonSummary>(`/api/v1/lessons/${lessonId}/finish`, { method: "POST" });
      track("lesson_finished", { topic: s.topic, mode: s.mode, outcome: s.outcome, counted: s.counted, xp: s.xp_earned });
      setSummary(s);
    } catch {
      setError("Не получилось завершить занятие. Ответы сохранены, попробуй ещё раз");
    } finally {
      setBusy(false);
    }
  }, []);

  const apply = useCallback(
    async (next: LessonStep) => {
      setStep(next);
      if (next.phase === "branch" && next.branch) {
        track("lesson_branch", { topic: next.topic, kind: next.branch.kind, score: next.branch.score });
      }
      if (next.phase === "done") await finish(next.id);
    },
    [finish]
  );

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const s = await apiFetch<LessonStep>("/api/v1/lessons", { method: "POST", body: JSON.stringify({ topic, mode }) });
      track("lesson_started", { topic, mode, phase: s.phase });
      await apply(s);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось начать занятие");
    } finally {
      setBusy(false);
    }
  }

  async function act(action: string) {
    if (!step) return;
    setBusy(true);
    setError(null);
    try {
      track("lesson_action", { topic, action, phase: step.phase });
      await apply(await apiFetch<LessonStep>(`/api/v1/lessons/${step.id}/action`, {
        method: "POST",
        body: JSON.stringify({ action }),
      }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось");
    } finally {
      setBusy(false);
    }
  }

  async function next() {
    if (!step) return;
    setBusy(true);
    try {
      await apply(await apiFetch<LessonStep>(`/api/v1/lessons/${step.id}/next`));
    } catch {
      setError("Не получилось загрузить следующее задание. Проверь соединение");
    } finally {
      setBusy(false);
    }
  }

  if (loading || !user) return null;
  if (!topic) {
    return (
      <Shell>
        <p className="text-sm text-muted">Тема не выбрана. <Link href="/path" className="text-sigtext">На главную</Link></p>
      </Shell>
    );
  }

  return (
    <Shell>
      <div className={step && !summary ? "max-w-4xl" : "max-w-2xl"}>
        {summary ? (
          <Summary summary={summary} />
        ) : !step ? (
          <Cover topic={topic} mode={mode} cover={cover} busy={busy} error={error} onStart={start} />
        ) : (
          <div className="grid gap-6 lg:grid-cols-[1fr_260px]">
            <div className="min-w-0">
            <Header step={step} onFinish={() => finish(step.id)} busy={busy} />
            {error && <p className="mt-4 text-sm text-brick">{error}</p>}
            {step.phase === "branch" && step.branch && (
              <Branch branch={step.branch} lesson={step.topic_lesson ?? null} busy={busy} onAct={act} />
            )}
            {step.phase === "block_break" && step.block_break && (
              <BlockBreak info={step.block_break} busy={busy} onContinue={() => act("continue")} onFinish={() => finish(step.id)} />
            )}
            {step.phase === "stuck" && step.stuck && (
              <Stuck info={step.stuck} mistake={step.topic_lesson?.mistake ?? null} busy={busy} onAct={act} />
            )}
            {step.phase === "check" && step.progress.check.done === 0 && step.topic_lesson && (
              <LessonOpening lesson={step.topic_lesson} />
            )}
            {["check", "training", "control", "review"].includes(step.phase) && step.card && (
              <LessonCardTask key={step.card.id} step={step} onNext={next} onSkipCheck={() => act("skip_check")} onAnswered={onAnswered} />
            )}
            {["check", "training", "control", "review"].includes(step.phase) && step.task && !step.card && (
              <TaskCard key={step.task.id} step={step} onNext={next} onSkipCheck={() => act("skip_check")} onAnswered={onAnswered} />
            )}
            </div>
            <div className="lg:pt-12">
              <TutorContext
                topic={step.topic}
                skill={skill}
                baseAbility={baseAbility}
                phaseLabel={PHASE_LABELS[step.phase] ?? "Занятие"}
                {...stageCounts(step)}
                difficulty={step.task?.difficulty ?? step.card?.difficulty ?? null}
                correct={tally.correct}
                wrong={tally.wrong}
                lastError={lastError}
              />
            </div>
          </div>
        )}
      </div>
    </Shell>
  );
}

const PHASE_LABELS: Record<string, string> = {
  check: "Чек", branch: "Чек", training: "Тренировка", block_break: "Тренировка", stuck: "Тренировка",
  control: "Контроль", review: "Повторение",
};

function stageCounts(step: LessonStep): { done: number; target: number } {
  const p = step.progress;
  if (step.mode === "review") return p.review;
  if (step.phase === "check" || step.phase === "branch") return p.check;
  if (step.phase === "control") return p.control;
  return p.training;
}

function Cover({ topic, mode, cover, busy, error, onStart }: {
  topic: string; mode: string; cover: PathStep | null; busy: boolean; error: string | null; onStart: () => void;
}) {
  const inProgress = cover?.status === "in_progress";
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">
        {mode === "review" ? "Повторение" : "Занятие"}
        {cover && ` · ${STEP_STATUS_LABELS[cover.status]}`}
      </p>
      <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">{topic}</h1>
      {cover && <p className="mt-1 text-sm text-muted">{cover.blurb}</p>}
      <div className="mt-5 rounded-card border border-hairline bg-card p-5 text-sm text-ink">
        {mode === "review" ? (
          <p className="text-base">5 заданий · около 5 минут</p>
        ) : (
          <div className="flex flex-wrap items-center gap-2 text-base">
            <span className="rounded-full bg-paper px-3 py-1">Чек</span><span aria-hidden="true" className="text-muted">→</span>
            <span className="rounded-full bg-paper px-3 py-1">Тренировка</span><span aria-hidden="true" className="text-muted">→</span>
            <span className="rounded-full bg-paper px-3 py-1">Контроль</span>
            <Info label="Как устроено занятие">
              Чек: 4 задания, чтобы понять, с чего начать. Тренировка: 3 блока по 5 заданий. Контроль: 3 задания без
              подсказок, нужно 2 верных.
            </Info>
          </div>
        )}
        {cover && <p className="mt-3 text-muted">~{cover.minutes} мин · можно прерваться</p>}
        {cover?.status === "locked" && (
          <p className="mt-3 text-amber">Сначала лучше пройти прошлую тему.</p>
        )}
      </div>
      {error && <p className="mt-3 text-sm text-brick">{error}</p>}
      <div className="mt-5 flex gap-3">
        <Button onClick={onStart} disabled={busy}>
          {inProgress ? "Продолжить" : "Начать"}
        </Button>
        <Link href="/path" className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper">
          На главную
        </Link>
      </div>
    </div>
  );
}

function Header({ step, onFinish, busy }: { step: LessonStep; onFinish: () => void; busy: boolean }) {
  const p = step.progress;
  const stages =
    step.mode === "review"
      ? [{ key: "review", label: "Повторение", done: p.review.done, target: p.review.target }]
      : [
          { key: "check", label: "Чек", done: p.check.done, target: p.check.target },
          { key: "training", label: `Тренировка`, done: p.training.done, target: p.training.target },
          { key: "control", label: "Контроль", done: p.control.done, target: p.control.target },
        ];
  const current =
    step.phase === "branch" ? "check" : ["block_break", "stuck"].includes(step.phase) ? "training" : step.phase;
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">{step.topic}</h1>
          {step.topic_lesson ? (
            <p className="mt-0.5 text-sm text-muted">
              Урок: {step.topic_lesson.title}{step.skill && ` · навык: ${step.skill}`}
            </p>
          ) : (
            step.skill && <p className="mt-0.5 text-sm text-muted">Навык урока: {step.skill}</p>
          )}
        </div>
        <button onClick={onFinish} disabled={busy} className="focus-ring text-sm font-medium text-muted hover:text-ink">
          Закончить занятие
        </button>
      </div>
      <ol className="mt-3 flex flex-wrap gap-2" aria-label="Этапы занятия">
        {stages.map((s) => (
          <li
            key={s.key}
            aria-current={s.key === current ? "step" : undefined}
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              s.key === current ? "bg-indigo text-onprimary" : "border border-hairline text-muted"
            }`}
          >
            {s.label} <span className="font-mono">{s.done}/{s.target}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Example({ title, example }: { title: string; example: WorkedExample }) {
  return (
    <div className="mt-4 rounded-lg bg-paper p-4 text-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
      <p className="mt-2 text-ink leading-relaxed"><MathText text={example.question} /></p>
      <p className="mt-2 text-ink">
        Ответ: <span className="font-semibold"><MathText text={example.answer} /></span>
      </p>
      <p className="mt-2 text-ink leading-relaxed"><MathText text={example.explanation} /></p>
    </div>
  );
}

function Branch({ branch, lesson, busy, onAct }: {
  branch: NonNullable<LessonStep["branch"]>; lesson: TopicLesson | null; busy: boolean; onAct: (a: string) => void;
}) {
  const title = branch.kind === "zero" ? "Разберём на примере" : "Где не сошлось";
  return (
    <div className="mt-6 rounded-card border border-hairline bg-card p-6">
      <p className="text-sm text-ink leading-relaxed">{branch.comment}</p>
      {lesson && branch.kind !== "strong" && <LessonIntro lesson={lesson} />}
      {branch.theory && <Theory theory={branch.theory} />}
      {branch.example && <Example title={title} example={branch.example} />}
      <div className="mt-5 flex flex-wrap gap-2">
        {branch.actions.map((a, i) => (
          <Button key={a} variant={i === 0 ? "primary" : "secondary"} disabled={busy} onClick={() => onAct(a)}>
            {ACTION_LABELS[a] ?? a}
          </Button>
        ))}
      </div>
    </div>
  );
}

function BlockBreak({ info, busy, onContinue, onFinish }: {
  info: NonNullable<LessonStep["block_break"]>; busy: boolean; onContinue: () => void; onFinish: () => void;
}) {
  return (
    <div className="mt-6 rounded-card border border-hairline bg-card p-6">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Блок {info.block} пройден</p>
      <p className="mt-2 font-display font-bold text-xl text-ink">
        {info.correct} из {info.total}
      </p>
      <p className="mt-1 text-sm text-muted">
        {info.blocks_left > 0 ? `Осталось блоков: ${info.blocks_left}` : "Дальше контроль"}
      </p>
      {info.suggest_finish && (
        <p className="mt-3 text-sm text-ink">Уже полчаса. Можно сделать перерыв.</p>
      )}
      <div className="mt-5 flex flex-wrap gap-2">
        <Button onClick={onContinue} disabled={busy}>Дальше</Button>
        <Button variant="secondary" onClick={onFinish} disabled={busy}>Закончить</Button>
      </div>
    </div>
  );
}

function Stuck({ info, mistake, busy, onAct }: {
  info: NonNullable<LessonStep["stuck"]>; mistake: string | null; busy: boolean; onAct: (a: string) => void;
}) {
  const helpEnabled = useHelpEnabled();   // контрольной группе эксперимента «Объясни иначе» нет
  return (
    <div className="mt-6 rounded-card border border-hairline bg-card p-6">
      <p className="text-sm text-ink leading-relaxed">
        Три подряд не сошлись. Давай иначе.
      </p>
      {mistake && <div className="mt-4 text-sm text-ink"><LessonMistake text={mistake} /></div>}
      {info.theory && <Theory theory={info.theory} />}
      {info.example && <Example title="Посмотри пример" example={info.example} />}
      <div className="mt-5 flex flex-wrap gap-2">
        {info.can_explain_again && !info.example && helpEnabled && (
          <Button disabled={busy} onClick={() => onAct("explain_again")}>Объясни иначе</Button>
        )}
        <Button variant={info.example ? "primary" : "secondary"} disabled={busy} onClick={() => onAct("keep_going")}>
          {info.example ? "Понятно, продолжим" : "Продолжить всё равно"}
        </Button>
        <Button variant="secondary" disabled={busy} onClick={() => onAct("postpone")}>
          Отложим до завтра
        </Button>
      </div>
      {info.prereq && (
        <p className="mt-3 text-sm text-muted">
          Если отложим, сначала пройдём «{info.prereq}».
        </p>
      )}
    </div>
  );
}

function TaskCard({ step, onNext, onSkipCheck, onAnswered }: {
  step: LessonStep; onNext: () => void; onSkipCheck: () => void; onAnswered: (r: LessonAnswer, phase: string) => void;
}) {
  const task = step.task!;
  const phase = step.phase;
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<LessonAnswer | null>(null);
  const [retried, setRetried] = useState(false);
  const [showSolution, setShowSolution] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(value: string | null, retry = false) {
    if (value !== null && !value.trim()) {
      setError("Введи ответ" + (phase === "check" ? " или нажми «Не знаю»" : ""));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<LessonAnswer>(`/api/v1/lessons/${step.id}/answer`, {
        method: "POST",
        body: JSON.stringify({ task_id: task.id, answer: value, retry }),
      });
      track(r.is_correct === false ? "task_failed" : "task_completed", {
        task_id: task.id, topic: task.topic, phase, retry, lesson_id: step.id,
      });
      if (r.level_up) track("level_up", { level: r.level });
      onAnswered(r, phase);
      if (phase === "check") {
        onNext(); // чек — разведка: без обратной связи по каждому заданию
        return;
      }
      setResult(r);
    } catch (e) {
      setError(clarification(e, "lesson") ?? "Не получилось отправить ответ. Проверь соединение");
    } finally {
      setBusy(false);
    }
  }

  // Горячие клавиши: «/» — в поле ответа, 1–9 — выбрать вариант. Не мешают, пока ученик печатает.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey || result || busy) return;
      const target = e.target as HTMLElement | null;
      if (target && /^(input|textarea|select)$/i.test(target.tagName)) return;
      if (e.key === "/" && !task.options) {
        e.preventDefault();
        document.getElementById("lesson-answer")?.focus();
      } else if (task.options && /^[1-9]$/.test(e.key) && task.options[Number(e.key) - 1] !== undefined) {
        e.preventDefault();
        void submit(task.options[Number(e.key) - 1], retried);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function retry() {
    track("mistake_retry", { task_id: task.id, topic: task.topic });
    setRetried(true);
    setResult(null);
    setAnswer("");
  }

  const headline =
    phase === "check"
      ? "Чек · это не оценка"
      : phase === "control"
      ? "Контроль: без подсказок"
      : phase === "review"
      ? "Повторение"
      : `Блок ${step.progress.block} из ${step.progress.blocks}`;

  return (
    <div className="mt-6 rounded-card border border-hairline bg-card p-6">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">{headline}</p>
      <p className="mt-3 text-base text-ink leading-relaxed"><MathText text={task.question} /></p>

      {!result ? (
        <div className="mt-5">
          {task.options ? (
            <div className="flex flex-col gap-2">
              {task.options.map((o, i) => (
                <button
                  key={o}
                  disabled={busy}
                  onClick={() => submit(o, retried)}
                  className="focus-ring flex items-center gap-3 rounded-lg border border-hairline px-4 py-2.5 text-left text-sm text-ink hover:bg-paper"
                >
                  <span className="kbd hidden sm:inline-block" aria-hidden="true">{i + 1}</span>
                  <MathText text={o} />
                </button>
              ))}
            </div>
          ) : (
            <>
            <AnswerKeys question={task.question} inputId="lesson-answer" value={answer} onChange={setAnswer} />
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                submit(answer, retried);
              }}
            >
              <input
                id="lesson-answer"
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                placeholder="Твой ответ (нажми /)"
                autoComplete="off"
                className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
              />
              <Button type="submit" disabled={busy}>
                {busy ? "Проверяем…" : "Ответить"}
              </Button>
            </form>
            </>
          )}
          {phase === "check" && (
            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
              <button onClick={() => submit(null)} disabled={busy} className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Не знаю
              </button>
              <button onClick={onSkipCheck} disabled={busy} className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Я эту тему совсем не знаю
              </button>
            </div>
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
            <p className="mt-3 text-sm text-ink">Старая ошибка по этой теме исправлена.</p>
          )}
          {retried && <p className="mt-3 text-sm text-muted">Со второй попытки: засчитано, но без бонуса.</p>}
          <Button onClick={onNext} className="mt-4">Дальше</Button>
        </div>
      ) : (
        <div className="mt-5">
          <div className="answerMiss rounded-lg bg-paper px-4 py-3 text-sm text-ink">Не сошлось. Разберём, где расхождение?</div>
          <ErrorHint title={result.error_title} hint={result.error_hint} className="mt-3" />
          {showSolution && (
            <div className="mt-4 space-y-2 text-sm">
              {result.correct_answer && (
                <p className="text-ink">
                  Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span>
                </p>
              )}
              {result.explanation && <p className="text-ink leading-relaxed"><MathText text={result.explanation} /></p>}
              {result.mistake_id && (
                <p className="text-muted">Ошибка в журнале. Завтра дадим похожее задание. Решишь, и она закроется.</p>
              )}
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {phase === "training" && !retried && !showSolution && (
              <Button variant="secondary" onClick={retry}>Ещё раз</Button>
            )}
            {!showSolution && (
              <Button
                variant="secondary"
                onClick={() => {
                  setShowSolution(true);
                  if (result.mistake_id) {
                    track("mistake_review_opened", { task_id: task.id, topic: task.topic, source: "lesson" });
                    apiFetch(`/api/v1/mistakes/${result.mistake_id}/review`, { method: "POST" }).catch(() => {});
                  }
                }}
              >
                Разобрать
              </Button>
            )}
            <Button onClick={onNext}>Дальше</Button>
          </div>
        </div>
      )}
      <ReportProblem kind="task" taskId={task.id} context={result ? { student_answer: answer || "не знаю" } : undefined} />
    </div>
  );
}

const OUTCOME_TEXT: Record<LessonSummary["outcome"], { title: string; text: string }> = {
  passed: { title: "Тема освоена!", text: "Через неделю коротко повторим." },
  control_failed: { title: "Почти!", text: "Контроль не пройден. Попробуешь в следующий раз." },
  partial: { title: "Занятие сохранено", text: "Продолжишь с того же места." },
  abandoned: { title: "Занятие сохранено", text: "Продолжишь с того же места." },
  stuck: { title: "Отложим до завтра", text: "Вернёмся к теме позже." },
  review_ok: { title: "Тема держится", text: "Повторение пройдено, следующее нескоро." },
  review_weak: { title: "Стоит освежить", text: "Пройди занятие по теме ещё раз." },
};

const NOT_COUNTED: Record<string, string> = {
  too_short: "В неделю не засчитано: занятие было слишком коротким.",
  already_counted_today: "Сегодня занятие уже засчитано.",
  empty: "В этом занятии не было ответов.",
};

function Summary({ summary }: { summary: LessonSummary }) {
  const o = OUTCOME_TEXT[summary.outcome];
  const left = Math.max(0, summary.rhythm.goal - summary.rhythm.done_this_week);
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Итог · {summary.topic}</p>
      <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">{o.title}</h1>
      <p className="mt-2 text-sm text-ink leading-relaxed">{o.text}</p>
      {summary.level_up && (
        <p className="mt-3 rounded-lg border border-indigo/30 bg-indigo-soft px-4 py-3 text-sm text-ink">
          Новый уровень: <span className="font-mono font-semibold">{summary.level}</span>
        </p>
      )}

      <section data-mastered={summary.status_after === "mastered" && !["mastered", "review_due"].includes(summary.status_before) ? "" : undefined}
               className="topicMove mt-5 rounded-card border border-hairline bg-card p-5">
        <p className="text-sm text-ink">
          «{summary.topic}»: {STEP_STATUS_LABELS[summary.status_before].toLowerCase()} →{" "}
          <span className="font-semibold">{STEP_STATUS_LABELS[summary.status_after].toLowerCase()}</span>
        </p>
        <dl className="mt-4 grid grid-cols-3 gap-3 text-center">
          {[
            ["Заданий", summary.tasks_answered],
            ["Верно", summary.correct_answers],
            ["XP", `+${summary.xp_earned}`],
          ].map(([label, value]) => (
            <div key={label as string} className="rounded-lg bg-paper px-2 py-3">
              <dt className="text-xs text-muted">{label}</dt>
              <dd className="mt-1 font-mono text-xl font-semibold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
        {(summary.mistakes_opened > 0 || summary.mistakes_fixed > 0) && (
          <p className="mt-4 text-sm text-ink">
            {summary.mistakes_fixed > 0 && `Исправлено старых ошибок: ${summary.mistakes_fixed}. `}
            {summary.mistakes_opened > 0 && `Новых в журнале: ${summary.mistakes_opened}.`}
          </p>
        )}
        <p className="mt-4 border-t border-hairline pt-4 text-sm text-ink">
          {summary.counted
            ? left > 0
              ? `Неделя: ${summary.rhythm.done_this_week} из ${summary.rhythm.goal}`
              : "Неделя выполнена!"
            : NOT_COUNTED[summary.not_counted_reason ?? "too_short"] ?? ""}
        </p>
        {summary.postpone_to && (
          <p className="mt-3 text-sm text-ink">Следующая тема: «{summary.postpone_to}».</p>
        )}
      </section>
      {summary.topic_lesson && <LessonTakeaways lesson={summary.topic_lesson} />}

      <div className="mt-6 flex flex-wrap gap-3">
        {summary.next_topic && summary.next_topic !== summary.topic && (
          <Link
            href={lessonHref(summary.postpone_to ?? summary.next_topic)}
            className="ui-button ui-button-primary focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover"
          >
            Дальше: «{summary.postpone_to ?? summary.next_topic}»
          </Link>
        )}
        <Link href="/path" className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline bg-card px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper">
          На главную
        </Link>
        {summary.mistakes_opened > 0 && (
          <Link href="/mistakes" className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline bg-card px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper">
            Разобрать ошибки
          </Link>
        )}
      </div>
    </div>
  );
}
