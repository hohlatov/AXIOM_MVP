"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { MathText } from "@/components/MathText";
import { Skeleton } from "@/components/Skeleton";
import { Button, Notice } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { EDIT_STATUS, FIELD_LABEL, SOURCE_LABEL, showValue, type EditableField, type TaskDetail } from "@/lib/content";
import { pct } from "@/lib/metrics";

const FIELDS: EditableField[] = ["question", "options", "correct_answer", "explanation"];

/**
 * Карточка задания (команда): как видит ученик, ответ и разбор; исправить поле (с причиной), снять с выдачи,
 * откатить правку, решить конфликт с новой версией банка. Каждое действие — в журнал (видит владелец).
 */
export default function TaskPage() {
  return (
    <AdminShell title="Задание" permission="content.edit">
      <Task />
    </AdminShell>
  );
}

function Task() {
  const { id } = useParams<{ id: string }>();
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setTask(await apiFetch<TaskDetail>(`/api/v1/admin/content/tasks/${id}`));
    } catch {
      setMissing(true);
    }
  }, [id]);
  useEffect(() => { void load(); }, [load]);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage({ ok: true, text: done });
      await load();
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось" });
    } finally {
      setBusy(false);
    }
  }

  if (missing) return <p className="text-sm text-muted">Задание не найдено. <Link href="/admin/content" className="underline">К списку</Link></p>;
  if (!task) return <Skeleton lines={6} />;
  const base = `/api/v1/admin/content/tasks/${task.id}`;
  return (
    <div className="max-w-3xl space-y-5">
      <p className="text-sm"><Link href="/admin/content" className="text-sigtext underline-offset-2 hover:underline">← Все задания</Link></p>
      <section className="rounded-card border border-hairline bg-card p-4">
        <p className="text-xs text-muted">
          {SOURCE_LABEL[task.source] ?? task.source}{task.oge_number ? ` · №${task.oge_number}` : ""} · {task.topic}
          {task.subtopic_title ? ` · ${task.subtopic_title}` : ""}
        </p>
        <p className="mt-1 font-mono text-xs text-muted">
          {task.external_id ?? task.id} · ответов {task.attempts} · верно {pct(task.accuracy)}
          {task.has_visual ? " · есть рисунок" : ""}
        </p>
        {task.disabled && <Notice className="mt-3">Снято с выдачи: {task.disabled_reason}</Notice>}
        {task.conflict && <Notice className="mt-3">Банк обновился, а по заданию есть правка: проверьте её ниже в истории.</Notice>}
        {task.context_text && (
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-ink">Общее условие блока 1–5</summary>
            <p className="mt-2 whitespace-pre-line text-ink"><MathText text={task.context_text} /></p>
          </details>
        )}
      </section>

      {message && <p role="status" className={`text-sm ${message.ok ? "text-teal" : "text-brick"}`}>{message.text}</p>}

      {FIELDS.map((field) => (
        <FieldEditor key={field} field={field} value={field === "options" ? task.options : task[field]} busy={busy}
                     onSave={(value, reason) => run(() => apiFetch(base, { method: "PATCH", body: JSON.stringify({ field, value, reason }) }),
                                                    `${FIELD_LABEL[field]}: исправлено.`)} />
      ))}

      <section className="rounded-card border border-hairline bg-card p-4">
        <h2 className="font-semibold text-ink">Выдача ученикам</h2>
        {task.disabled ? (
          <Button className="mt-3" disabled={busy} onClick={() => run(() => apiFetch(`${base}/enable`, { method: "POST" }), "Задание снова выдаётся.")}>
            Вернуть в выдачу
          </Button>
        ) : (
          <DisableForm busy={busy} onDisable={(reason) => run(() => apiFetch(`${base}/disable`, { method: "POST", body: JSON.stringify({ reason }) }),
                                                                 "Снято с выдачи: ученики его больше не получат.")} />
        )}
      </section>

      <section>
        <h2 className="font-semibold text-ink">История правок</h2>
        {task.edits.length === 0 && <p className="mt-2 text-sm text-muted">Правок не было — задание как в банке.</p>}
        <ul className="mt-2 space-y-2">
          {task.edits.map((e) => (
            <li key={e.id} className="rounded-card border border-hairline bg-card p-3 text-sm">
              <div className="flex flex-wrap justify-between gap-2 text-xs text-muted">
                <span>{FIELD_LABEL[e.field]} · {EDIT_STATUS[e.status]}</span>
                <span className="font-mono">{e.author_email} · {new Date(e.created_at).toLocaleString("ru-RU")}</span>
              </div>
              <p className="mt-1 text-ink"><span className="text-muted">Было в банке: </span><MathText text={showValue(e.bank_value)} /></p>
              <p className="text-ink"><span className="text-muted">Стало: </span><MathText text={showValue(e.new_value)} /></p>
              {e.reason && <p className="text-muted">Причина: {e.reason}</p>}
              <div className="mt-2 flex gap-2">
                {e.status === "active" && (
                  <Button variant="secondary" disabled={busy}
                          onClick={() => run(() => apiFetch(`/api/v1/admin/content/edits/${e.id}/revert`, { method: "POST" }), "Правка откачена: снова как в банке.")}>
                    Откатить
                  </Button>
                )}
                {e.status === "conflict" && (
                  <>
                    <Button disabled={busy} onClick={() => run(() => apiFetch(`/api/v1/admin/content/edits/${e.id}/reapply`, { method: "POST" }), "Правка снова действует.")}>
                      Вернуть правку
                    </Button>
                    <Button variant="secondary" disabled={busy}
                            onClick={() => run(() => apiFetch(`/api/v1/admin/content/edits/${e.id}/revert`, { method: "POST" }), "Оставлена новая версия банка.")}>
                      Оставить версию банка
                    </Button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2 className="font-semibold text-ink">Сообщения учеников</h2>
        {task.reports.length === 0 && <p className="mt-2 text-sm text-muted">Сообщений нет.</p>}
        <ul className="mt-2 space-y-2">
          {task.reports.map((r) => (
            <li key={r.id} className="rounded-card border border-hairline bg-card p-3 text-sm text-ink">
              <span className="text-xs text-muted">{new Date(r.created_at).toLocaleString("ru-RU")} · {r.status === "new" ? "новое" : "разобрано"}</span>
              <p>{r.category ?? "отзыв"}{r.message ? ` — ${r.message}` : ""}</p>
              {r.context?.student_answer && <p className="text-muted">Ответ ученика: <MathText text={r.context.student_answer} /></p>}
            </li>
          ))}
        </ul>
        {task.reports.some((r) => r.status === "new") && (
          <p className="mt-2 text-xs text-muted">Отметить сообщения разобранными — в разделе <Link href="/admin/feedback" className="underline">Сообщения</Link>.</p>
        )}
      </section>
    </div>
  );
}

function FieldEditor({ field, value, busy, onSave }: {
  field: EditableField;
  value: string | string[] | null;
  busy: boolean;
  onSave: (value: string | string[] | null, reason: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [reason, setReason] = useState("");

  function start() {
    setDraft(Array.isArray(value) ? value.join("\n") : value ?? "");
    setReason("");
    setEditing(true);
  }

  function save() {
    const next = field === "options" ? (draft.trim() ? draft.split("\n").map((s) => s.trim()).filter(Boolean) : null) : draft;
    onSave(next, reason);
    setEditing(false);
  }

  return (
    <section className="rounded-card border border-hairline bg-card p-4">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="font-semibold text-ink">{FIELD_LABEL[field]}</h2>
        {!editing && <button type="button" onClick={start} className="focus-ring text-sm text-sigtext hover:underline">Исправить</button>}
      </div>
      {!editing ? (
        field === "options" && Array.isArray(value)
          ? <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-ink">{value.map((o, i) => <li key={i}><MathText text={o} /></li>)}</ol>
          : <p className="mt-2 whitespace-pre-line text-sm text-ink">{value ? <MathText text={showValue(value)} /> : <span className="text-muted">нет</span>}</p>
      ) : (
        <div className="mt-2 space-y-2">
          <textarea aria-label={FIELD_LABEL[field]} value={draft} onChange={(e) => setDraft(e.target.value)}
                    rows={field === "correct_answer" ? 1 : field === "options" ? 5 : 6}
                    className="w-full rounded-md border border-hairline bg-paper px-2 py-1.5 font-mono text-sm text-ink focus-ring" />
          {field === "options" && <p className="text-xs text-muted">Каждый вариант — с новой строки. Пусто — задание без вариантов.</p>}
          {field === "correct_answer" && <p className="text-xs text-muted">В задании с вариантами ответ — номер варианта (как в бланке ОГЭ).</p>}
          {draft && (field === "question" || field === "explanation") && (
            <div className="rounded-md border border-hairline p-2 text-sm text-ink"><span className="text-xs text-muted">Как увидит ученик: </span><MathText text={draft} /></div>
          )}
          <input aria-label="Причина правки" placeholder="Причина правки (видна в истории)" value={reason} onChange={(e) => setReason(e.target.value)}
                 className="w-full rounded-md border border-hairline bg-card px-2 py-1.5 text-sm focus-ring" />
          <div className="flex gap-2">
            <Button disabled={busy || reason.trim().length < 3} onClick={save}>Сохранить</Button>
            <Button variant="secondary" onClick={() => setEditing(false)}>Отмена</Button>
          </div>
        </div>
      )}
    </section>
  );
}

function DisableForm({ busy, onDisable }: { busy: boolean; onDisable: (reason: string) => void }) {
  const [reason, setReason] = useState("");
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <input aria-label="Причина снятия" placeholder="Почему снимаем (например, «неверный рисунок»)" value={reason}
             onChange={(e) => setReason(e.target.value)}
             className="min-w-0 flex-1 rounded-md border border-hairline bg-card px-2 py-1.5 text-sm focus-ring" />
      <Button variant="secondary" disabled={busy || reason.trim().length < 3} onClick={() => onDisable(reason)}>Снять с выдачи</Button>
    </div>
  );
}
