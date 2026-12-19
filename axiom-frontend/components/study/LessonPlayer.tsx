"use client";

import { useMemo, useState } from "react";
import { MathText } from "@/components/MathText";
import { ApiError, apiFetch } from "@/lib/api";
import { answerKey } from "@/lib/answerKey";
import { track } from "@/lib/analytics";
import { refreshGame } from "@/lib/game";
import type { PracticeHint, PracticeTask } from "@/lib/practice";
import { afterTask, lessonSteps, type Position, type TopicLesson } from "@/lib/topicLessons";
import { LessonRule, WorkedCondition, WorkedExample } from "./LessonRule";
import { StudyTask, type TaskApi } from "./StudyTask";

type Check = { correct: boolean; assessment: string; verdict: string; first_try: boolean };

/** Урок (её Player в LessonsPage.jsx). Место в уроке и результаты хранит сервер: продолжить можно с другого устройства. */
export function LessonPlayer({ lesson, onPause, onLeave }: { lesson: TopicLesson; onPause: () => void; onLeave: () => void }) {
  const steps = useMemo(() => lessonSteps(lesson), [lesson]);
  const [at, setAt] = useState<Position>({ ...lesson.position, step: Math.min(lesson.position.step, steps.length - 1) });
  const [finished, setFinished] = useState<{ correct: number; total: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const url = `/api/v1/topic-lessons/${lesson.id}`;
  const step = steps[at.step];
  const stage = "stage" in step && step.stage !== undefined ? lesson.stages[step.stage] : null;

  function move(next: Position) {
    setAt(next);
    setError(null);
    window.scrollTo(0, 0);
    // место не сохранилось (обрыв) — не страшно: урок продолжится на шаг раньше
    apiFetch(`${url}/position`, { method: "PUT", body: JSON.stringify(next) }).catch(() => {});
  }
  const go = () => move({ step: at.step + 1, index: 0, results: [] });

  async function finish() {
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<{ correct: number; total: number }>(`${url}/finish`, { method: "POST" });
      track("lesson_finished", { source: "topic_lesson", topic: lesson.lesson_id, number: lesson.number, correct: r.correct });
      setFinished(r);
      refreshGame();
      window.scrollTo(0, 0);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? e.message : "Не получилось сохранить итог. Проверь соединение и нажми ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  async function abandon() {
    setBusy(true);
    await apiFetch(`${url}/abandon`, { method: "POST" }).catch(() => {});
    onLeave();
  }

  const api = (task: PracticeTask): TaskApi => ({
    check: async (work) => {
      const r = await apiFetch<Check>(`${url}/check`, {
        method: "POST", body: JSON.stringify({ task_id: task.id, ...work }),
        headers: { "Idempotency-Key": answerKey(`lesson:${lesson.id}`, task.id, work.answer, work.solution) },
      });
      track(r.correct ? "task_completed" : "task_failed", { task_id: task.id, source: "topic_lesson", number: lesson.number });
      return r;
    },
    hint: (work) => apiFetch<PracticeHint>(`${url}/hint`, { method: "POST", body: JSON.stringify({ task_id: task.id, ...work }) }),
    ask: (question, work, dialogue) => apiFetch<{ reply: string }>(`${url}/ask`, {
      method: "POST", body: JSON.stringify({ task_id: task.id, question, ...work, dialogue }),
    }),
  });

  if (finished) {
    const { correct, total } = finished;
    return (
      <section className="studyPage lessonPage">
        <div className="lessonComplete">
          <span>Урок пройден</span>
          <h1>{lesson.title}</h1>
          <p>{total ? `Итоговая проверка: с первой попытки решено ${correct} из ${total}.` : "Все шаги урока пройдены."}{" "}
            {total > 0 && correct === total ? "Тема усвоена." : "Через несколько дней предложу её повторить."}</p>
          <button type="button" className="sb primary" onClick={onLeave}>К следующему уроку</button>
        </div>
      </section>
    );
  }

  const percent = (100 * (at.step + 1)) / steps.length;
  return (
    <section className="studyPage lessonPage lessonPlayer">
      <header className="lessonHeader">
        <div>
          <span>№{lesson.number} · урок · примерно {lesson.minutes} мин</span>
          <h1>{lesson.title}</h1>
          <div className="lessonProgress" role="progressbar" aria-label="Пройдено шагов урока" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={at.step + 1}><i style={{ width: `${percent}%` }} /></div>
        </div>
        <div className="placementActions">
          <button type="button" className="sb" onClick={onPause}>Прервать, продолжу позже</button>
          <button type="button" className="sb" disabled={busy} onClick={() => void abandon()}>Выбрать другой урок</button>
        </div>
      </header>
      {stage && "stage" in step && <p className="lessonStageLabel">Тема {step.stage! + 1} из {lesson.stages.length}: {stage.title}</p>}
      <article className="lessonTheory" key={at.step}>
        {step.type === "opening" && <><Opening opening={lesson.opening} /><button type="button" className="sb primary" onClick={go}>Дальше</button></>}
        {step.type === "intro" && (
          <>
            <h2>О чём урок</h2>
            <p className="lessonGoal"><MathText text={lesson.goal} /></p>
            {lesson.intro.map((s, i) => <section key={i} className="fractionLesson"><h3><MathText text={s.title} /></h3><p><MathText text={s.text} /></p></section>)}
            <h3>План урока</h3>
            <ol>{lesson.stages.map((s) => <li key={s.skill_id}>{s.title}</li>)}</ol>
            <button type="button" className="sb primary" onClick={go}>Начать</button>
          </>
        )}
        {step.type === "sample" && lesson.sample && (
          <>
            <h2>Образец решения на 2 балла</h2>
            <p className="lessonBlockHint">Так решение записывают в бланке ответов: каждый шаг с пояснением, в конце ответ.</p>
            <div className="lessonTheoryTask"><MathText text={lesson.sample.statement} /></div>
            <section className="fractionLesson lessonModel">
              <h3>Решение</h3>
              {lesson.sample.solution.map((x, i) => <p key={i}><MathText text={x} /></p>)}
              <p><strong><MathText text={lesson.sample.answer} /></strong></p>
            </section>
            <button type="button" className="sb primary" onClick={go}>Понятно, дальше</button>
          </>
        )}
        {step.type === "rule" && stage?.rule && (
          <>
            <h2>{stage.rule_task ? "Разбор простой задачи" : "Правило и разбор простой задачи"}</h2>
            {stage.rule_task && <div className="lessonTheoryTask"><WorkedCondition task={stage.rule_task} /></div>}
            <LessonRule lesson={stage.rule} />
            <button type="button" className="sb primary" onClick={go}>К тренировке</button>
          </>
        )}
        {step.type === "worked" && stage?.worked && (
          <>
            <h2>{lesson.part2 ? "Разбор идеи решения" : "Разбор задачи посложнее"}</h2>
            <WorkedExample task={stage.worked} />
            <button type="button" className="sb primary" onClick={go}>К задачам посложнее</button>
          </>
        )}
        {step.type === "tasks" && (() => {
          const index = Math.min(at.index, step.tasks.length - 1), task = step.tasks[index];
          return (
            <section className="lessonBlock">
              <h2>{step.title}</h2>
              <p className="lessonBlockHint">
                Задача {index + 1} из {step.tasks.length}
                {step.advance !== null && step.tasks.length > step.advance
                  ? `. Реши ${step.advance === 1 ? "одну" : `${step.advance} подряд`} с первой попытки, и пойдём дальше` : ""}
              </p>
              <StudyTask key={task.id} task={task} number={lesson.number} kind="lesson" api={api(task)}
                         nextLabel={index + 1 < step.tasks.length ? "Следующая задача" : "Дальше"}
                         onNext={(r) => move(afterTask(step, { ...at, index }, !!r?.first_try))} onStale={onLeave} />
            </section>
          );
        })()}
        {step.type === "summary" && (
          <>
            <h2>Итог урока</h2>
            <ul className="lessonSummary">{lesson.summary.map((x, i) => <li key={i}><MathText text={x} /></li>)}</ul>
            {lesson.mistake && <p className="lessonMistake"><strong>Частая ошибка.</strong> <MathText text={lesson.mistake} /></p>}
            <button type="button" className="sb primary" disabled={busy} onClick={() => void finish()}>Завершить урок</button>
          </>
        )}
        {error && <p role="alert" className="badFeedback">{error}</p>}
      </article>
    </section>
  );
}

function Opening({ opening }: { opening: TopicLesson["opening"] }) {
  const [shown, setShown] = useState(false);
  return (
    <section className="lessonOpening">
      <h2>Зачем это нужно</h2>
      <p><MathText text={opening.situation} /></p>
      <p className="lessonOpeningQuestion"><MathText text={opening.question} /></p>
      {shown ? (
        <>
          <div className="lessonOpeningAnswer"><MathText text={opening.answer} /></div>
          <p className="lessonOpeningBridge"><MathText text={opening.bridge} /></p>
        </>
      ) : <button type="button" className="sb" onClick={() => { setShown(true); track("lesson_opening_revealed", { source: "topic_lesson" }); }}>Подумать и посмотреть решение</button>}
    </section>
  );
}
