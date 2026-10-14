"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";

type Item = {
  id: string;
  created_at: string;
  page: string | null;
  category: string | null;
  message: string;
  context: Record<string, string> | null;
  status: "new" | "done";
  task: { source: string; topic: string; oge_number: number | null; question: string; correct_answer: string } | null;
};

const CATEGORY: Record<string, string> = {
  wrong_check: "Неверная проверка ответа",
  unclear: "Непонятное условие",
  broken_image: "Не видно рисунка / формулы",
  ai_wrong: "Ошибка ассистента",
  ai_unclear: "Ассистент непонятно объяснил",
  other: "Другое",
};

const CONTEXT: Record<string, string> = {
  student_answer: "Ответ ученика",
  score: "Оценка",
  question: "Вопрос ученика",
  answer: "Ответ ассистента",
};

/**
 * Разбор сообщений об ошибках (оператор пилота, доступ — ADMIN_EMAILS). У сообщения из задания сервер подставляет
 * условие и правильный ответ; почту автора не показываем — для разбора она не нужна.
 */
export default function FeedbackAdminPage() {
  const { user, loading } = useRequireAuth();
  const [status, setStatus] = useState<"new" | "done" | "all">("new");
  const [items, setItems] = useState<Item[] | null>(null);
  const [denied, setDenied] = useState(false);

  const load = useCallback(async () => {
    setItems(null);
    try {
      setItems(await apiFetch<Item[]>(`/api/v1/admin/feedback?status=${status}`));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setDenied(true);
    }
  }, [status]);

  useEffect(() => { if (user) void load(); }, [user, load]);

  async function mark(item: Item, next: "new" | "done") {
    await apiFetch(`/api/v1/admin/feedback/${item.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
    setItems((list) => (status === "all" ? list?.map((i) => (i.id === item.id ? { ...i, status: next } : i)) : list?.filter((i) => i.id !== item.id)) ?? null);
  }

  if (loading || !user) return null;
  if (denied) {
    return <Shell><h1 className="font-display text-2xl font-semibold text-ink">Страница не найдена</h1></Shell>;
  }
  return (
    <Shell>
      <div className="min-w-0 max-w-3xl">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Сообщения об ошибках</h1>
        <p className="mt-1 text-sm text-muted">
          Последние 100. Ошибки в заданиях — в банк, ответы ассистента — Валентине.{" "}
          <Link href="/admin/metrics" className="underline">Метрики пилота</Link>
        </p>
        <div className="mt-3 flex gap-2 text-sm" role="tablist">
          {(["new", "done", "all"] as const).map((s) => (
            <button key={s} type="button" role="tab" aria-selected={status === s} onClick={() => setStatus(s)}
                    className={`focus-ring rounded-md border px-3 py-1 ${status === s ? "border-indigo text-indigo" : "border-hairline text-muted"}`}>
              {{ new: "Новые", done: "Разобранные", all: "Все" }[s]}
            </button>
          ))}
        </div>

        {!items && <div className="mt-6"><Skeleton lines={4} /></div>}
        {items?.length === 0 && <p className="mt-6 text-sm text-muted">Сообщений нет.</p>}
        <ul className="mt-4 space-y-3">
          {items?.map((item) => (
            <li key={item.id} className="rounded-card border border-hairline bg-card p-4 text-sm">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-medium text-ink">{item.category ? CATEGORY[item.category] ?? item.category : "Общий отзыв"}</span>
                <span className="font-mono text-xs text-muted">
                  {new Date(item.created_at).toLocaleString("ru-RU")}{item.page ? ` · ${item.page}` : ""}
                </span>
              </div>
              {item.message && <p className="mt-2 whitespace-pre-line text-ink">{item.message}</p>}
              {item.task && (
                <div className="mt-2 rounded-md bg-paper p-3">
                  <p className="text-xs text-muted">
                    {item.task.source}{item.task.oge_number ? ` · №${item.task.oge_number}` : ""} · {item.task.topic}
                  </p>
                  <p className="mt-1 text-ink"><MathText text={item.task.question} /></p>
                  <p className="mt-1 text-ink">Ответ в банке: <b><MathText text={item.task.correct_answer} /></b></p>
                </div>
              )}
              {item.context && Object.entries(item.context).map(([k, v]) => (
                <p key={k} className="mt-2 text-ink">
                  <span className="text-muted">{CONTEXT[k] ?? k}: </span><MathText text={v} />
                </p>
              ))}
              <div className="mt-3">
                {item.status === "new"
                  ? <Button variant="secondary" onClick={() => mark(item, "done")}>Разобрано</Button>
                  : <Button variant="secondary" onClick={() => mark(item, "new")}>Вернуть в новые</Button>}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Shell>
  );
}
