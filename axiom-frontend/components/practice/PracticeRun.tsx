"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { StudyTask, type TaskApi } from "@/components/study/StudyTask";
import { ApiError, apiFetch } from "@/lib/api";
import { answerKey } from "@/lib/answerKey";
import { track } from "@/lib/analytics";
import type { PracticeCheck, PracticeHint, PracticeProgress, PracticeTask } from "@/lib/practice";

/** Тренажёр: «Твой путь» и задание под ним (её NumberPractice.jsx). Путь и выбор заданий ведёт её движок, хранит — наш сервер. */
export function PracticeRun({ number, branch }: { number: number; branch: string }) {
  const [progress, setProgress] = useState<PracticeProgress | null>(null);
  const [task, setTask] = useState<PracticeTask | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const level = useRef(1);       // сложность ведёт её движок: следующее задание просим не легче текущего

  const next = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const t = await apiFetch<PracticeTask>(`/api/v1/practice/${number}/next`, {
        method: "POST", body: JSON.stringify({ branch, difficulty: level.current }),
      });
      level.current = t.difficulty;
      setTask(t);
      track("task_started", { task_id: t.id, source: "practice", number });
    } catch (e) {
      setError(e instanceof ApiError && e.status !== 500 ? e.message : "Не получилось загрузить задание. Проверь соединение.");
    } finally {
      setBusy(false);
    }
  }, [number, branch]);

  const load = useCallback(async () => {
    setError(null);
    try {
      const p = await apiFetch<PracticeProgress>(`/api/v1/practice/${number}/progress?branch=${encodeURIComponent(branch)}`);
      setProgress(p);
      setTask(p.task);
      if (p.task) level.current = p.task.difficulty; else await next();
    } catch {
      setError("Практика сейчас недоступна. Попробуй чуть позже.");
    }
  }, [number, branch, next]);

  useEffect(() => { void load(); }, [load]);

  const api: TaskApi | null = task && {
    check: async (work) => {
      // повтор того же ответа после обрыва уходит с тем же ключом — сервер не засчитает его второй раз (E3)
      const r = await apiFetch<PracticeCheck>(`/api/v1/practice/${number}/check`, {
        method: "POST", body: JSON.stringify({ branch, task_id: task.id, ...work }),
        headers: { "Idempotency-Key": answerKey(`practice:${number}:${branch}`, task.id, work.answer, work.solution) },
      });
      track(r.correct ? "task_completed" : "task_failed", { task_id: task.id, source: "practice", number });
      setProgress(r.progress);
      return r;
    },
    hint: (work) => apiFetch<PracticeHint>(`/api/v1/practice/${number}/hint`, {
      method: "POST", body: JSON.stringify({ branch, task_id: task.id, answer: work.answer }),
    }),
    ask: (question, work, dialogue) => apiFetch<{ reply: string }>(`/api/v1/practice/${number}/ask`, {
      method: "POST", body: JSON.stringify({ branch, task_id: task.id, question, ...work, dialogue }),
    }),
  };

  return (
    <>
      <Journey progress={progress} />
      {error && (
        <section className="numberPracticeCard">
          <p role="alert">{error}</p>
          <button type="button" className="sb" disabled={busy} onClick={() => void (progress ? next() : load())}>Попробовать ещё</button>
        </section>
      )}
      {!task && !error && <section className="numberPracticeCard"><p role="status">Подбираю задание…</p></section>}
      {task && api && !error && (
        <StudyTask key={task.id} task={task} number={number} kind="practice" api={api} nextLabel="Следующее задание" nextBusy={busy}
                   onNext={() => void next()} onStale={() => void load()} />
      )}
    </>
  );
}

/** «Твой путь»: этапы номера на одной линии, текущий — по центру. На телефоне линия листается вбок. */
function Journey({ progress }: { progress: PracticeProgress | null }) {
  const scroller = useRef<HTMLDivElement>(null);
  const active = useRef<HTMLLIElement>(null);
  const current = progress?.current_stage, branch = progress?.branch;
  useEffect(() => {
    const box = scroller.current, node = active.current;
    if (!box || !node) return;
    const left = node.getBoundingClientRect().left - box.getBoundingClientRect().left + box.scrollLeft - (box.clientWidth - node.clientWidth) / 2;
    box.scrollTo({ left: Math.max(0, left), behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [current, branch]);

  if (!progress) return <section className="equationJourney equationJourneyLoading" aria-label="Твой путь">Загружаю твой путь…</section>;
  const { stages, percent } = progress;
  const stage = stages[progress.current_stage - 1];
  return (
    <section className="equationJourney" aria-label={`Твой путь: ${progress.title}`}>
      <div className="equationJourneyHeading">
        <strong>Твой путь</strong><span>{progress.completed_stages} из {stages.length} блоков пройдено</span><b>{percent}%</b>
      </div>
      <div className="equationJourneyScroller" ref={scroller} tabIndex={0} role="region" aria-label="Этапы подготовки, можно прокручивать">
        <ol className="equationJourneyStages" style={{ "--stage-count": stages.length } as React.CSSProperties}>
          {stages.map((s, i) => (
            <li key={s.id} ref={s.current ? active : undefined} aria-current={s.current ? "step" : undefined}
                className={`${s.completed ? "isComplete" : ""} ${s.current ? "isCurrent" : ""}`}>
              <div className="equationJourneyTrack"><span style={{ width: `${s.fraction * 100}%` }} /></div>
              <span className="equationJourneyNode" aria-hidden="true">{s.completed ? "✓" : i + 1}</span>
              <span className="equationJourneyName">{s.title}</span>
              <span className="equationJourneyStatus">{s.completed ? "Пройдено" : s.current ? "Ты здесь" : s.fraction > 0 ? "Начато" : ""}</span>
            </li>
          ))}
        </ol>
      </div>
      <p className="equationJourneyCaption" aria-live="polite">
        {percent === 100 ? "Все блоки пройдены, можно закрепить изученное."
          : progress.remedial ? `Закрепляем нужный навык, затем вернёмся к блоку «${stage?.title}».`
          : `Этап ${progress.current_stage} из ${stages.length}: ${stage?.title ?? ""}`}
      </p>
    </section>
  );
}
