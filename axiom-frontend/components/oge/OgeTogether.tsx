"use client";

import { useEffect, useRef, useState } from "react";
import { MathText } from "@/components/MathText";
import { Button } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";

type Msg = { role: "tutor" | "student"; text: string; ok?: boolean | null };
type Turn = { reply: string; step_ok: boolean | null; done: boolean; ai_used: boolean };

/**
 * «Решаем вместе» — пошаговый разбор задания ОГЭ 1–19: ИИ задаёт наводящий вопрос, ученик пишет шаг, ИИ проверяет
 * шаг и задаёт следующий. Итоговый ответ ИИ не называет — ученик доходит сам и вписывает его в поле ответа.
 * Диалог живёт в карточке (сервер без состояния); на шаг — один вызов модели в рамках дневного бюджета.
 */
export function OgeTogether({ taskId, number }: { taskId: string; number: number }) {
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => { bottom.current?.scrollIntoView({ block: "nearest" }); }, [dialog]);

  async function step(next: Msg[]) {
    setBusy(true);
    setError(false);
    try {
      const r = await apiFetch<Turn>("/api/v1/oge/together", {
        method: "POST",
        body: JSON.stringify({ task_id: taskId, dialog: next.map(({ role, text }) => ({ role, text })) }),
      });
      const withOk = next.map((m, i) => (i === next.length - 1 && m.role === "student" ? { ...m, ok: r.step_ok } : m));
      setDialog([...withOk, { role: "tutor", text: r.reply }]);
      if (r.done) setDone(true);
      const students = next.filter((m) => m.role === "student").length;
      track(students === 0 ? "together_started" : r.done ? "together_done" : "together_step",
        { task_id: taskId, oge_number: number, step: students, step_ok: r.step_ok, ai_used: r.ai_used });
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  function start() {
    setOpen(true);
    if (!dialog.length) void step([]);
  }

  function send() {
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    void step([...dialog, { role: "student", text: t }]);
  }

  if (!open) {
    return (
      <Button variant="secondary" onClick={start}>
        Решаем вместе
      </Button>
    );
  }
  return (
    <section aria-label="Решаем вместе" className="mt-3 w-full rounded-lg border border-ai/40 bg-paper p-3 text-sm">
      <p className="font-mono text-xs text-muted">решаем вместе · ответ не скажем, дойдёшь сам</p>
      <ol className="mt-2 max-h-80 space-y-2 overflow-y-auto" aria-live="polite">
        {dialog.map((m, i) => (
          <li key={i} className={m.role === "tutor" ? "border-l-2 border-ai pl-3 text-ink" : "flex justify-end"}>
            {m.role === "tutor" ? (
              <MathText text={m.text} />
            ) : (
              <span className="max-w-[85%] rounded-lg bg-raised px-3 py-1.5 font-mono text-ink">
                {m.text}
                {m.ok === true && <span className="ml-2 text-teal" aria-label="шаг верный">✓</span>}
                {m.ok === false && <span className="missText ml-2 text-brick" aria-label="в шаге ошибка">✗</span>}
              </span>
            )}
          </li>
        ))}
        {busy && <li className="font-mono text-xs text-muted" role="status">думаю…</li>}
        <div ref={bottom} />
      </ol>
      {done ? (
        <p className="mt-2 font-medium text-teal">Получилось! Впиши ответ в поле выше.</p>
      ) : (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} placeholder="Твой шаг или вопрос"
            aria-label="Твой шаг" disabled={busy}
            className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink" />
          <Button type="submit" disabled={busy || !text.trim()}>Дальше</Button>
        </form>
      )}
      {error && <p className="mt-2 text-brick">Не получилось ответить. Попробуй ещё раз.</p>}
    </section>
  );
}
