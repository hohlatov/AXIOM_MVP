"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "./ui";

type Kind = "task" | "assistant";

const CATEGORIES: Record<Kind, { id: string; label: string }[]> = {
  task: [
    { id: "wrong_check", label: "Мой ответ верный, а засчитан как неверный (или наоборот)" },
    { id: "unclear", label: "Непонятное или ошибочное условие" },
    { id: "broken_image", label: "Не видно рисунка, таблицы или формулы" },
    { id: "other", label: "Другое" },
  ],
  assistant: [
    { id: "ai_wrong", label: "Ошибка в математике или неверный ответ" },
    { id: "ai_unclear", label: "Непонятно объяснил или ответил не на тот вопрос" },
    { id: "other", label: "Другое" },
  ],
};

/**
 * «Сообщить об ошибке» у задания или ответа ассистента. В отличие от общей формы (FeedbackButton), сообщение
 * привязано к заданию (task_id) и несёт короткий контекст — оператор видит, о чём речь, на /admin/feedback.
 * Достаточно выбрать категорию: писать текст необязательно.
 */
export function ReportProblem({ kind, taskId, context }: {
  kind: Kind;
  taskId?: string;
  context?: Record<string, string>;
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "sent" | "error">("idle");

  async function submit() {
    if (!category || state === "busy") return;
    setState("busy");
    try {
      // Длинные ответы ассистента обрезаем: оператору хватит начала, а серверу — не больше 3000 символов.
      const ctx = context && Object.fromEntries(Object.entries(context).map(([k, v]) => [k, v.slice(0, 600)]));
      await apiFetch("/api/v1/feedback", {
        method: "POST",
        body: JSON.stringify({ category, message: message.trim(), page: pathname ?? undefined, task_id: taskId, context: ctx }),
      });
      track("problem_reported", { kind, category });
      setState("sent");
    } catch {
      setState("error");
    }
  }

  if (state === "sent") {
    return <p className="mt-3 text-xs text-sigtext">Спасибо! Сообщение получено — разберёмся.</p>;
  }
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
              className="focus-ring mt-3 text-xs text-muted underline-offset-2 hover:text-ink hover:underline">
        {kind === "task" ? "Сообщить об ошибке в задании" : "Сообщить об ошибке в ответе"}
      </button>
    );
  }
  return (
    <fieldset className="mt-3 rounded-card border border-hairline bg-paper p-3 text-sm">
      <legend className="px-1 text-xs font-medium text-ink">Что не так?</legend>
      <div className="space-y-1.5">
        {CATEGORIES[kind].map((c) => (
          <label key={c.id} className="flex cursor-pointer items-start gap-2 text-ink">
            <input type="radio" name={`report-${taskId ?? kind}`} checked={category === c.id}
                   onChange={() => setCategory(c.id)} className="mt-0.5 focus-ring" />
            {c.label}
          </label>
        ))}
      </div>
      <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={2} maxLength={1000}
                placeholder="Подробности — по желанию"
                className="mt-2 w-full rounded-md border border-hairline bg-card px-2 py-1.5 text-sm text-ink focus-ring" />
      {state === "error" && <p className="mt-1 text-xs text-brick">Не удалось отправить — попробуй ещё раз.</p>}
      <div className="mt-2 flex gap-2">
        <Button onClick={submit} disabled={!category || state === "busy"}>
          {state === "busy" ? "Отправляем…" : "Отправить"}
        </Button>
        <Button variant="secondary" onClick={() => setOpen(false)}>Отмена</Button>
      </div>
    </fieldset>
  );
}
