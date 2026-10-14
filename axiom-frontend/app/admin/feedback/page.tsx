"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { AdminShell } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui";
import { apiDownload, apiFetch } from "@/lib/api";

type Item = {
  task_id: string | null;
  id: string;
  created_at: string;
  page: string | null;
  category: string | null;
  message: string;
  context: Record<string, string> | null;
  status: "new" | "done";
  task: { source: string; topic: string; oge_number: number | null; question: string; correct_answer: string } | null;
};

type Kind = "all" | "tasks" | "ai" | "general";
const KIND_LABEL: Record<Kind, string> = { all: "Все", tasks: "Задания", ai: "Ассистент", general: "Общие" };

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
 * Разбор сообщений об ошибках (право feedback.read; «Разобрано» — feedback.triage, пишется в журнал). У сообщения из
 * задания сервер подставляет условие и правильный ответ; почту автора не показываем — для разбора она не нужна.
 */
export default function FeedbackAdminPage() {
  return (
    <AdminShell title="Сообщения об ошибках" permission="feedback.read">
      <Reports />
    </AdminShell>
  );
}

function Reports() {
  const [status, setStatus] = useState<"new" | "done" | "all">("new");
  const [kind, setKind] = useState<Kind>("all");
  const [items, setItems] = useState<Item[] | null>(null);

  useEffect(() => {   // ссылка «Открыть» из раздела ИИ ведёт сюда с ?type=ai
    const fromUrl = new URLSearchParams(window.location.search).get("type");
    if (fromUrl && fromUrl in KIND_LABEL) setKind(fromUrl as Kind);
  }, []);

  const load = useCallback(async () => {
    setItems(null);
    setItems(await apiFetch<Item[]>(`/api/v1/admin/feedback?status=${status}&type=${kind}`).catch(() => []));
  }, [status, kind]);

  useEffect(() => { void load(); }, [load]);

  async function mark(item: Item, next: "new" | "done") {
    await apiFetch(`/api/v1/admin/feedback/${item.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
    setItems((list) => (status === "all" ? list?.map((i) => (i.id === item.id ? { ...i, status: next } : i)) : list?.filter((i) => i.id !== item.id)) ?? null);
  }

  return (
      <div className="min-w-0 max-w-3xl">
        <p className="text-sm text-muted">Последние 100: ошибки в заданиях и в ответах ассистента.</p>
        <div className="mt-3 flex gap-2 text-sm" role="tablist">
          {(["new", "done", "all"] as const).map((s) => (
            <button key={s} type="button" role="tab" aria-selected={status === s} onClick={() => setStatus(s)}
                    className={`focus-ring rounded-md border px-3 py-1 ${status === s ? "border-indigo text-indigo" : "border-hairline text-muted"}`}>
              {{ new: "Новые", done: "Разобранные", all: "Все" }[s]}
            </button>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
            <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}
                    className={`focus-ring rounded-md px-2 py-0.5 ${kind === k ? "bg-indigo-soft text-sigtext" : "text-muted hover:text-ink"}`}>
              {KIND_LABEL[k]}
            </button>
          ))}
          <button type="button" onClick={() => void apiDownload(`/api/v1/admin/feedback/export.csv?status=${status}&type=${kind}`, `axiom-feedback-${kind}.csv`)}
                  className="focus-ring ml-auto text-xs text-sigtext hover:underline">Скачать CSV</button>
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
                  {item.task_id && (
                    <Link href={`/admin/content/${item.task_id}`} className="mt-2 inline-block text-sm text-sigtext underline-offset-2 hover:underline">
                      Открыть задание — исправить или снять с выдачи
                    </Link>
                  )}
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
  );
}
