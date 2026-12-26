"use client";

import dynamic from "next/dynamic";
import { useId, useRef, useState } from "react";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { OgeConditionText } from "@/components/oge/OgeContextBlock";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import { ApiError } from "@/lib/api";
import { insertAtCursor, SYMBOLS } from "@/lib/answerKeys";
import { clarification } from "@/lib/answerNotation";
import { useHelpEnabled } from "@/lib/auth";
import type { PracticeHint, PracticeLesson, PracticeTask } from "@/lib/practice";
import { LessonRule } from "./LessonRule";

const SkillEditors = dynamic(() => import("@/components/oge/editors/SkillEditors"), {
  ssr: false, loading: () => <p role="status">Загружаем редактор…</p>,
});

const PLACEHOLDER: Record<string, string> = { number_set: "Например: -2; 3", interval: "Например: (-∞; 5]", ordered_pair: "Например: 3; 4" };
const LEVELS = ["лёгкая", "средняя", "как на ОГЭ"];

export type Work = { answer: string; solution: string };
export type Turn = { question: string; reply: string };
export type TaskResult = { correct: boolean; verdict: string; hint?: string; lesson?: PracticeLesson | null; first_try?: boolean };
export type TaskApi = {
  check: (work: Work) => Promise<TaskResult>;
  hint: (work: Work) => Promise<PracticeHint>;
  ask: (question: string, work: Work, dialogue: Turn[]) => Promise<{ reply: string }>;
};

/**
 * Одно задание тренажёра или урока — карточка Валентины (NumberPractice.jsx и LessonTask): условие, ответ, «Подсказка»,
 * «Спросить ИИ». Отличие двух видов: в уроке после проверки поле закрывается до «Попробовать ещё раз», а подсказку
 * ученик открывает сам; в тренажёре подсказка появляется сразу после ошибки.
 */
export function StudyTask({ task, number, kind, api, nextLabel, nextBusy = false, onNext, onStale }: {
  task: PracticeTask; number: number; kind: "practice" | "lesson"; api: TaskApi; nextLabel: string; nextBusy?: boolean;
  onNext: (last: TaskResult | null) => void;
  /** задание на сервере уже другое (открыто второе окно) */
  onStale: () => void;
}) {
  const help = useHelpEnabled();   // контрольной группе эксперимента подсказок и вопросов нет
  const [answer, setAnswer] = useState("");
  const [solution, setSolution] = useState("");
  const [result, setResult] = useState<TaskResult | null>(null);
  const [hint, setHint] = useState<PracticeHint | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  const inLesson = kind === "lesson";
  const editor = task.workspace_type !== "short";      // №22 — график, в базе есть и чертежи: её редактор
  const proof = task.answer_type === "proof";
  const choices = task.options?.length ? task.options : null;
  const pictures = task.option_graphs?.length ? task.option_graphs : null;
  const closed = result?.correct === true || (inLesson && result !== null);
  const work = { answer, solution };
  const wait = busy || nextBusy;

  async function run(action: () => Promise<void>, fallback: string) {
    if (wait) return;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      if (e instanceof ApiError && (e.status === 409 || e.status === 404)) { onStale(); return; }
      setError(clarification(e, inLesson ? "topic_lesson" : "practice")
        ?? (e instanceof ApiError && [422, 429, 503].includes(e.status) ? e.message : fallback));
    } finally {
      setBusy(false);
    }
  }

  function check() {
    if (proof ? !solution.trim() : !answer.trim() && !(solution.trim() && (task.requires_solution || editor))) {
      setError(proof ? "Сначала запиши доказательство" : choices || pictures ? "Сначала выбери вариант" : "Сначала впиши ответ");
      return;
    }
    void run(async () => {
      const r = await api.check(work);
      setResult(r);
      if (!r.correct && (r.hint || r.lesson)) setHint({ hint: r.hint ?? "", lesson: r.lesson ?? null });
    }, "Не получилось проверить. Проверь соединение и попробуй ещё раз.");
  }

  const split = task.statement.search(/\sОтвет (?:запиши|сократи)/);
  const statement = split < 0 ? task.statement : task.statement.slice(0, split);
  const howTo = split < 0 ? "" : task.statement.slice(split).trim();

  return (
    <article aria-label="Задание" className={inLesson ? "lessonTask" : "numberPracticeCard"}>
      {!inLesson && <span className="numberPracticeLabel">Подготовка №{number}</span>}
      <p className="practiceSkill">{task.skill}{inLesson ? ` · ${LEVELS[task.difficulty - 1] ?? LEVELS[0]}` : ""}</p>
      {!inLesson && task.reason && <p className="practiceReason">{task.reason}</p>}
      {task.practice_context && (
        <details className="practiceContext" open>
          <summary>Данные к заданию</summary>
          <OgeConditionText context={task.practice_context} />
        </details>
      )}
      <div className="condition"><MathText text={statement} /></div>
      {[task.unit_help, howTo].filter(Boolean).map((x) => <p key={x} className="practiceAnswerInstruction"><MathText text={x!} /></p>)}
      {task.diagram && <PracticeVisual spec={task.diagram} />}
      {task.graph_spec && !editor && <PracticeVisual spec={task.graph_spec} />}

      {!closed && (
        <form onSubmit={(e) => { e.preventDefault(); check(); }}>
          {editor && (
            <SkillEditors task={{ ...task, workspace_type: task.workspace_type as "graph", oge_number: number }} onChange={setSolution} />
          )}
          {(choices || pictures) ? (
            <fieldset className={pictures ? "studyChoices pictures" : "studyChoices"}>
              <legend>Выбери ответ</legend>
              {(pictures ?? choices)!.map((o, i) => (
                <label key={i} className={answer === String(i + 1) ? "picked" : ""}>
                  <input type="radio" name={`choice-${id}`} checked={answer === String(i + 1)} disabled={wait} onChange={() => setAnswer(String(i + 1))} />
                  <b>{i + 1}</b>{typeof o === "string" ? <MathText text={o} /> : <PracticeVisual spec={o} />}
                </label>
              ))}
            </fieldset>
          ) : !proof && number !== 1 && task.answer_type !== "text" && (
            <Symbols inputId={`answer-${id}`} value={answer} onChange={setAnswer} disabled={wait} />
          )}
          {!proof && (
            <div className="answerRow">
              {!choices && !pictures && (
                <input id={`answer-${id}`} aria-label="Ответ" value={answer} maxLength={500} autoComplete="off" disabled={busy}
                       placeholder={PLACEHOLDER[task.answer_type] ?? "Твой ответ"} onChange={(e) => setAnswer(e.target.value)} />
              )}
              <button type="submit" className="sb primary" disabled={wait}>{busy ? "Подожди…" : "Проверить"}</button>
            </div>
          )}
          {!editor && (
            <label className="studentField">
              {proof ? "Доказательство" : task.requires_solution ? "Решение" : "Ход решения (по желанию)"}
              <textarea value={solution} rows={proof || task.requires_solution ? 5 : 2} maxLength={20000} disabled={busy}
                        placeholder={task.requires_solution ? "Запиши шаги решения, как на экзамене" : "Можно записать шаги, тогда подсказка будет точнее"}
                        onChange={(e) => setSolution(e.target.value)} />
            </label>
          )}
          {proof && <button type="submit" className="sb primary" disabled={wait}>{busy ? "Проверяю…" : "Проверить доказательство"}</button>}
        </form>
      )}

      {result && <p role="status" className={result.correct ? "okFeedback" : "badFeedback answerMiss"}><MathText text={result.verdict || (result.correct ? "Верно!" : "Пока неверно")} /></p>}
      {hint && !result?.correct && (
        <div className="practiceHint" role="note" aria-label="Подсказка">
          {hint.hint && !hint.lesson && <MathText text={hint.hint} />}
          {hint.lesson && <LessonRule lesson={hint.lesson} />}
        </div>
      )}
      {error && <p role="alert" className="badFeedback">{error}</p>}

      <div className="practiceTaskActions">
        {inLesson && result && !result.correct && <button type="button" className="sb" disabled={wait} onClick={() => setResult(null)}>Попробовать ещё раз</button>}
        {help && !closed && (
          <button type="button" className="sb" disabled={wait}
                  onClick={() => void run(async () => {
                    const h = await api.hint(work);
                    if (h.hint || h.lesson) setHint(h); else setError("Для этого задания подсказки пока нет");
                  }, "Подсказка сейчас недоступна")}>
            {hint ? "Обновить подсказку" : "Подсказка"}
          </button>
        )}
        {(!inLesson || result) && (
          <button type="button" className={closed || !inLesson ? "sb primary" : "sb"} disabled={wait} onClick={() => onNext(result)}>
            {nextLabel}
          </button>
        )}
      </div>

      {help && !result?.correct && <AskAI disabled={wait} ask={(q, log) => api.ask(q, work, log)} />}
      {/* id карточки её банка не UUID нашего задания — передаём его в контексте сообщения */}
      <ReportProblem kind="task" context={{ practice_task: task.id, statement: task.statement, ...(result ? { student_answer: answer } : {}) }} />
    </article>
  );
}

/** Знаки, которых нет на клавиатуре телефона, — строкой над полем, как у неё. */
function Symbols({ inputId, value, onChange, disabled }: { inputId: string; value: string; onChange: (v: string) => void; disabled: boolean }) {
  function insert(token: string) {
    const el = document.getElementById(inputId) as HTMLInputElement | null;
    const start = el?.selectionStart ?? value.length;
    const next = insertAtCursor(value, start, el?.selectionEnd ?? start, token);
    onChange(next.value);
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(next.caret, next.caret); });
  }
  return (
    <div className="mathTextToolbar" role="group" aria-label="Знаки для ответа">
      {SYMBOLS.map((s) => (
        <button key={s.insert} type="button" className="sb" aria-label={s.label} title={s.label} disabled={disabled}
                onMouseDown={(e) => e.preventDefault()} onClick={() => insert(s.insert)}>{s.show}</button>
      ))}
    </div>
  );
}

function AskAI({ ask, disabled }: { ask: (question: string, log: Turn[]) => Promise<{ reply: string }>; disabled: boolean }) {
  const [question, setQuestion] = useState("");
  const [log, setLog] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const id = useId();

  async function send() {
    const text = question.trim();
    if (!text || busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await ask(text, log);
      setLog((l) => [...l, { question: text, reply: r.reply }].slice(-6));
      setQuestion("");
      field.current?.focus();
    } catch (e) {
      setError(e instanceof ApiError && [422, 429, 503].includes(e.status) ? e.message : "Не получилось спросить. Попробуй ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="practiceAsk" onSubmit={(e) => { e.preventDefault(); void send(); }}>
      <label htmlFor={id}>Спросить ИИ</label>
      <p>ИИ объяснит непонятный шаг и поможет продолжить решение.</p>
      {log.length > 0 && (
        <div className="practiceAskHistory" role="log" aria-label="Вопросы по заданию">
          {log.map((t, i) => <div key={i}><p><b>Ты:</b> {t.question}</p><p><b>ИИ:</b> <MathText text={t.reply} /></p></div>)}
        </div>
      )}
      <textarea id={id} ref={field} rows={2} maxLength={700} value={question} disabled={busy}
                placeholder="Например: почему здесь нужно делить пополам?" onChange={(e) => setQuestion(e.target.value)} />
      {error && <p role="alert" className="badFeedback">{error}</p>}
      <button type="submit" className="sb" disabled={disabled || busy || !question.trim()}>{busy ? "Думаю…" : "Отправить вопрос"}</button>
    </form>
  );
}
