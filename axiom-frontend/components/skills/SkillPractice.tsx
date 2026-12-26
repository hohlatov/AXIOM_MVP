"use client";

import dynamic from "next/dynamic";
import { AnswerKeys } from "@/components/AnswerKeys";
import { useCallback, useEffect, useState } from "react";
import { ErrorHint } from "@/components/ErrorHint";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { VisualSpec } from "@/components/VisualSpec";
import { Button } from "@/components/ui";
import { WithRail } from "@/components/WithRail";
import { Skeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { useHelpEnabled } from "@/lib/auth";
import { scopeQuery, type NextTask, type Scope, type SkillAnswer, type SkillTask, type Theory } from "@/lib/skills";

const SkillEditors = dynamic(() => import("@/components/oge/editors/SkillEditors"), {
  ssr: false,
  loading: () => <p className="mt-5 text-sm text-muted">Загружаем редактор…</p>,
});

const LEVELS = [
  [1, "диагностика"],
  [2, "закрепление"],
  [3, "усложнение"],
] as const;

/**
 * Тренировка в выбранном объёме (вся тема или подтема): задание из банка Валентины, проверка, разбор, теория по навыку.
 * Сложность подбирает сервер по трём последним ответам ученика в этом объёме.
 */
export function SkillPractice({ scope }: { scope: Scope }) {
  const helpEnabled = useHelpEnabled();   // контрольной группе эксперимента теории нет
  const [task, setTask] = useState<SkillTask | null>(null);
  const [level, setLevel] = useState(1);
  const [state, setState] = useState<"loading" | "ready" | "empty" | "error">("loading");

  const load = useCallback(async (exclude?: string) => {
    setState("loading");
    try {
      const next = await apiFetch<NextTask>(`/api/v1/skills/next?${scopeQuery(scope)}${exclude ? `&exclude=${exclude}` : ""}`);
      setLevel(next.level);
      setTask(next.task);
      setState(next.task ? "ready" : "empty");
    } catch {
      setState("error");
    }
  }, [scope]);

  useEffect(() => { void load(); }, [load]);

  // На очень широком экране (от 1536 px) уровень и теория — справа от задания, иначе — под ним.
  const rail = (
    <>
      <div className="rounded-card border border-hairline bg-card p-4">
        <p className="text-xs text-muted">Верные ответы повышают сложность, после ошибки задание будет попроще</p>
        <ol className="mt-2 flex flex-wrap items-center gap-2 text-sm" aria-label="Уровень сложности">
          {LEVELS.map(([n, name], i) => (
            <li key={n} className="flex items-center gap-2">
              {i > 0 && <span aria-hidden className="text-muted">→</span>}
              <span aria-current={n === level ? "step" : undefined}
                className={`rounded-md px-2 py-0.5 font-mono ${n === level ? "bg-indigo text-onprimary" : "bg-paper text-muted"}`}>
                {n}
              </span>
              <span className={n === level ? "text-ink" : "text-muted"}>{name}</span>
            </li>
          ))}
        </ol>
      </div>
      {state === "ready" && task && helpEnabled && <TheoryPanel key={task.skill_id} skillId={task.skill_id} skill={task.skill} />}
    </>
  );
  return (
    <section aria-label="Тренировка">
      <WithRail rail={rail} label="Уровень и теория" from="2xl" mainClassName="space-y-4">
      {state === "loading" && <Skeleton lines={4} label="Подбираем задание" />}
      {state === "error" && <p className="text-sm text-brick">Не получилось загрузить задание. Проверь соединение.</p>}
      {state === "empty" && <p className="text-sm text-muted">В этой теме пока нет заданий.</p>}
      {state === "ready" && task && <SkillTaskCard key={task.id} task={task} onNext={() => load(task.id)} />}
      </WithRail>
    </section>
  );
}

function SkillTaskCard({ task, onNext }: { task: SkillTask; onNext: () => void }) {
  const [answer, setAnswer] = useState("");
  const [solution, setSolution] = useState("");
  const [result, setResult] = useState<SkillAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const extended = task.workspace_type !== "short";

  async function check() {
    if (!answer.trim() && !solution.trim()) {
      setError(task.checked_by === "auto" ? "Введи ответ" : "Запиши ответ или решение");
      return;
    }
    if (task.checked_by === "auto" && !answer.trim()) {
      setError("Введи ответ");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<SkillAnswer>("/api/v1/skills/answer", {
        method: "POST",
        body: JSON.stringify({ task_id: task.id, answer, solution }),
      });
      track(r.assessment === "correct" ? "task_completed" : "task_failed", {
        task_id: task.id, topic: task.topic, skill_id: task.skill_id, source: "skills", ai_used: r.ai_used,
      });
      setResult(r);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      setError(clarification(e, "skills") ?? (status === 422 ? (e as ApiError).message
        : status === 503 ? "Проверка сейчас недоступна. Попробуй через минуту."
        : "Не получилось проверить. Проверь соединение и попробуй ещё раз."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article aria-label="Задание навыка" data-checked-by={task.checked_by} className="rounded-card border border-hairline bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wide text-sigtext">
          {task.skill}
        </p>
        <span className="font-mono text-xs text-muted">уровень {task.difficulty}{task.oge_number ? ` · №${task.oge_number} ОГЭ` : ""}</span>
      </div>
      <p className="mt-3 whitespace-pre-line text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
      {task.workspace_type !== "graph" && task.graph_spec && <VisualSpec spec={task.graph_spec} />}

      {!result && (
        <div className="mt-5 space-y-3">
          {extended ? (
            <SkillEditors task={task} onChange={setSolution} />
          ) : (
            <>
              {!task.requires_solution && (
                <AnswerKeys question={task.question} ogeNumber={task.oge_number} inputId={`skill-answer-${task.id}`} value={answer} onChange={setAnswer} />
              )}
              {!task.requires_solution && (
                <label className="block text-sm text-ink">
                  Ответ
                  <input id={`skill-answer-${task.id}`} value={answer} onChange={(e) => setAnswer(e.target.value)} autoComplete="off" placeholder="Твой ответ"
                    onKeyDown={(e) => { if (e.key === "Enter" && task.checked_by === "auto") { e.preventDefault(); void check(); } }}
                    className="focus-ring mt-1 block w-full rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
                </label>
              )}
              {task.checked_by === "model" && (
                <label className="block text-sm text-ink">
                  {task.requires_solution ? "Решение" : "Ход решения (необязательно)"}
                  <textarea value={solution} onChange={(e) => setSolution(e.target.value)} rows={5}
                    placeholder={task.requires_solution ? "Запиши ответ и обоснование" : "Запиши рассуждения по шагам"}
                    className="focus-ring mt-1 block w-full rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
                </label>
              )}
            </>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={check} disabled={busy}>{busy ? "Проверяем…" : "Проверить"}</Button>
            <Button variant="secondary" onClick={onNext} disabled={busy}>Другое задание</Button>
            {busy && task.checked_by === "model" && <span className="text-xs text-muted">ИИ проверяет решение, обычно 5–15 секунд</span>}
            {error && <p role="status" className="text-sm text-brick">{error}</p>}
          </div>
        </div>
      )}

      {result && <AnswerResult result={result} />}
      {result && <div className="mt-4"><Button onClick={onNext}>Следующее задание →</Button></div>}
      <ReportProblem kind="task" taskId={task.id}
                     context={result ? { student_answer: answer || solution.slice(0, 300) } : undefined} />
    </article>
  );
}

function AnswerResult({ result }: { result: SkillAnswer }) {
  const tone = result.assessment === "correct" ? "bg-teal-soft text-teal" : result.assessment === null ? "bg-paper text-ink" : "answerMiss bg-paper text-ink";
  const title = result.assessment === "correct" ? "Верно" : result.assessment === "partial" ? "Частично верно"
    : result.assessment === "incorrect" ? "Пока неверно" : "Самопроверка";
  return (
    <section aria-label="Результат проверки" className="mt-5 space-y-3 text-sm">
      <div className={`flex flex-wrap items-baseline justify-between gap-2 rounded-lg px-4 py-3 ${tone} ${result.assessment === "correct" ? "success-pop" : ""}`}>
        <span className="font-medium">{title}</span>
        {result.xp_awarded > 0 && <span className="delta-pop font-mono">+{result.xp_awarded} XP</span>}
      </div>
      {/* при нашей проверке вердикт («Верно.», «Пока неверно.») повторяет заголовок — показываем только от модели или самопроверки */}
      {result.verdict && (result.ai_used || result.assessment === null) && <p className="leading-relaxed text-ink"><MathText text={result.verdict} /></p>}
      {result.assessment !== "correct" && <ErrorHint title={result.error_title} hint={result.error_hint} />}
      {result.errors.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-ink">{result.errors.map((x, i) => <li key={i}><MathText text={x} /></li>)}</ul>
      )}
      {result.explanation && <p className="leading-relaxed text-ink"><MathText text={result.explanation} /></p>}
      {result.next_step && <p className="text-ink"><span className="font-medium">Следующий шаг: </span><MathText text={result.next_step} /></p>}
      {(result.correct_answer || result.solution) && (
        <details className="rounded-lg border border-hairline px-4 py-3" open={result.assessment !== "correct"}>
          <summary className="cursor-pointer font-medium text-ink">Ответ и решение</summary>
          {result.correct_answer && <p className="mt-2 text-ink">Ответ: <span className="font-semibold"><MathText text={result.correct_answer} /></span></p>}
          {result.solution && <div className="mt-2 whitespace-pre-line leading-relaxed text-ink"><MathText text={result.solution} /></div>}
          {result.solution_visual && <VisualSpec spec={result.solution_visual} />}
        </details>
      )}
      {result.ai_used && <p className="text-xs text-muted">Проверяла модель по эталону, она может ошибаться.</p>}
      {result.ai_checks_left != null && (
        <p className="text-xs text-muted">Автопроверок на сегодня осталось: <span className="font-mono">{result.ai_checks_left}</span></p>
      )}
    </section>
  );
}

function TheoryPanel({ skillId, skill }: { skillId: string; skill: string }) {
  const [theory, setTheory] = useState<Theory | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");
  const [message, setMessage] = useState("");

  async function open() {
    setState("loading");
    try {
      setTheory(await apiFetch<Theory>(`/api/v1/skills/theory/${encodeURIComponent(skillId)}`));
      setState("idle");
      track("skill_theory_opened", { skill_id: skillId });
    } catch (e) {
      setMessage(e instanceof ApiError && (e.status === 503 || e.status === 429) ? e.message : "Не получилось загрузить теорию.");
      setState("error");
    }
  }

  if (!theory) {
    return (
      <div className="rounded-card border border-hairline bg-card p-4">
        <Button variant="secondary" onClick={open} disabled={state === "loading"}>
          {state === "loading" ? "Готовим теорию… (в первый раз до 30 секунд)" : `Теория: ${skill}`}
        </Button>
        {state === "error" && <p className="mt-2 text-sm text-muted">{message}</p>}
      </div>
    );
  }
  return (
    <section aria-label="Теория" className="space-y-3 rounded-card border border-hairline bg-card p-4 text-sm leading-relaxed text-ink">
      <p className="font-display text-base font-semibold">{theory.title}</p>
      <p><MathText text={theory.meaning} /></p>
      <TheoryList title="Определения" items={theory.definitions} />
      <TheoryList title="Правила" items={theory.rules} />
      <TheoryList title="Как решать" items={theory.algorithm} ordered />
      <TheoryList title="Частые ошибки" items={theory.common_mistakes} />
      <div className="rounded-lg bg-paper px-4 py-3">
        <p className="font-medium">Пример</p>
        <p className="mt-1"><MathText text={theory.example.problem} /></p>
        <ol className="mt-2 list-decimal space-y-1 pl-5">{theory.example.steps.map((s, i) => <li key={i}><MathText text={s} /></li>)}</ol>
        <p className="mt-2"><MathText text={theory.example.answer} /></p>
      </div>
      <p className="text-xs text-muted">Теорию написал ИИ по базе знаний AXIOM.</p>
    </section>
  );
}

function TheoryList({ title, items, ordered = false }: { title: string; items: string[]; ordered?: boolean }) {
  if (!items.length) return null;
  const List = ordered ? "ol" : "ul";
  return (
    <div>
      <p className="font-medium">{title}</p>
      <List className={`mt-1 space-y-1 pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>
        {items.map((x, i) => <li key={i}><MathText text={x} /></li>)}
      </List>
    </div>
  );
}
