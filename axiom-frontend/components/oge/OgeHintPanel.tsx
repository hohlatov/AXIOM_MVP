"use client";

import { useState } from "react";
import { MathText } from "@/components/MathText";
import { Button } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { OgeTogether } from "@/components/oge/OgeTogether";

type Hint = { hint: string; level: number; mistakes: number; ai_used: boolean };

/**
 * Подсказки 1–4 к заданию ОГЭ 1–19 (фаза 4, как у Валентины): чем больше ошибок на задании, тем подробнее —
 * направление мысли → следующий шаг → первый существенный шаг → полный разбор. Можно спросить о своём.
 */
export function OgeHintPanel({ taskId, number, pointAtRisk = false, onFullSolution }: {
  taskId: string;
  number: number;
  pointAtRisk?: boolean;          // вариант: балл за номер ещё можно получить, полный разбор его закроет
  onFullSolution?: () => void;    // показан полный разбор — для варианта это просмотр решения
}) {
  const [hint, setHint] = useState<Hint | null>(null);
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function ask(withQuestion: boolean) {
    const q = withQuestion ? question.trim() : "";
    setBusy(true);
    setError(false);
    try {
      const h = await apiFetch<Hint>("/api/v1/oge/hint", {
        method: "POST",
        body: JSON.stringify({ task_id: taskId, question: q || null, questions: asked.slice(-6) }),
      });
      setHint(h);
      if (h.level >= 4 && h.ai_used) onFullSolution?.();
      if (q) {
        setAsked((prev) => [...prev, q]);
        setQuestion("");
      }
      track("hint_used", { task_id: taskId, oge_number: number, level: h.level, ai_used: h.ai_used, with_question: !!q });
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="Подсказка" className="mt-4 border-t border-hairline pt-4 text-sm">
      {hint && (
        <div className="mb-3 border-l-2 border-ai pl-3.5 leading-relaxed text-ink">
          <p className="font-mono text-xs text-muted">подсказка {hint.level}/4</p>
          <div className="mt-1 whitespace-pre-line"><MathText text={hint.hint} /></div>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => ask(false)} disabled={busy}>
          {busy ? "Думаю…" : hint ? "Ещё подсказка" : "Подсказка"}
        </Button>
        <form className="flex min-w-[15rem] flex-1 gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim()) void ask(true); }}>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000}
            placeholder="Или спроси, что непонятно" aria-label={`Вопрос к заданию ${number}`}
            className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink" />
          <Button type="submit" variant="secondary" disabled={busy || !question.trim()}>Спросить</Button>
        </form>
      </div>
      {pointAtRisk && (
        <p className="mt-2 text-xs text-muted">После четырёх ошибок подсказка – полный разбор, и балл в варианте не засчитается.</p>
      )}
      {error && <p className="mt-2 text-brick">Не получилось получить подсказку. Попробуй ещё раз.</p>}
      <div className="mt-2"><OgeTogether taskId={taskId} number={number} /></div>
    </section>
  );
}
