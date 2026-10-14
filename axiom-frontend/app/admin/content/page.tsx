"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { MathText } from "@/components/MathText";
import { Skeleton } from "@/components/Skeleton";
import { apiFetch } from "@/lib/api";
import { SOURCE_LABEL, type TaskRow } from "@/lib/content";
import { pct } from "@/lib/metrics";

type View = "suspicious" | "all" | "edited" | "disabled";
const VIEW_LABEL: Record<View, string> = { suspicious: "Подозрительные", all: "Все", edited: "Исправленные", disabled: "Снятые" };

/**
 * Контент (команда): найти задание и открыть карточку. «Подозрительные» — есть новые сообщения учеников или почти никто
 * не решает верно (вероятна ошибка в банке) — с них стоит начинать.
 */
export default function ContentPage() {
  return (
    <AdminShell title="Контент" permission="content.edit">
      <Tasks />
    </AdminShell>
  );
}

function Tasks() {
  const [view, setView] = useState<View>("suspicious");
  const [q, setQ] = useState("");
  const [number, setNumber] = useState("");
  const [source, setSource] = useState("");
  const [rows, setRows] = useState<TaskRow[] | null>(null);

  useEffect(() => {
    setRows(null);
    const params = new URLSearchParams({ view });
    if (q.trim()) params.set("q", q.trim());
    if (number) params.set("number", number);
    if (source) params.set("source", source);
    const timer = setTimeout(() => {
      apiFetch<TaskRow[]>(`/api/v1/admin/content/tasks?${params}`).then(setRows).catch(() => setRows([]));
    }, q ? 300 : 0);
    return () => clearTimeout(timer);
  }, [view, q, number, source]);

  return (
    <div className="max-w-4xl">
      <p className="mb-3 text-sm">
        <Link href="/admin/content/new" className="text-sigtext underline-offset-2 hover:underline">+ Новое задание</Link>
      </p>
      <div className="flex flex-wrap gap-2 text-sm" role="tablist">
        {(Object.keys(VIEW_LABEL) as View[]).map((v) => (
          <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => setView(v)}
                  className={`focus-ring rounded-md border px-3 py-1 ${view === v ? "border-indigo text-indigo" : "border-hairline text-muted"}`}>
            {VIEW_LABEL[v]}
          </button>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        <input aria-label="Поиск" placeholder="Текст условия или id задания" value={q} onChange={(e) => setQ(e.target.value)}
               className="min-w-0 flex-1 rounded-md border border-hairline bg-card px-3 py-1.5 focus-ring" />
        <select aria-label="Номер ОГЭ" value={number} onChange={(e) => setNumber(e.target.value)}
                className="rounded-md border border-hairline bg-card px-2 py-1.5 focus-ring">
          <option value="">Все номера</option>
          {Array.from({ length: 25 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>№{n}</option>)}
        </select>
        <select aria-label="Банк" value={source} onChange={(e) => setSource(e.target.value)}
                className="rounded-md border border-hairline bg-card px-2 py-1.5 focus-ring">
          <option value="">Все банки</option>
          {Object.entries(SOURCE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>

      {!rows && <div className="mt-4"><Skeleton lines={4} /></div>}
      {rows?.length === 0 && (
        <p className="mt-4 text-sm text-muted">
          {view === "suspicious" ? "Подозрительных заданий нет: нет новых сообщений и заданий, которые почти никто не решает." : "Ничего не найдено."}
        </p>
      )}
      <ul className="mt-4 space-y-2">
        {rows?.map((t) => (
          <li key={t.id}>
            <Link href={`/admin/content/${t.id}`} className="focus-ring block rounded-card border border-hairline bg-card p-3 hover:bg-paper">
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-muted">
                <span>{SOURCE_LABEL[t.source] ?? t.source}{t.oge_number ? ` · №${t.oge_number}` : ""} · {t.topic}</span>
                <span className="font-mono">
                  {t.attempts} отв. · верно {pct(t.accuracy)}
                  {t.reports_new > 0 && <span className="ml-2 text-brick">сообщений: {t.reports_new}</span>}
                </span>
              </div>
              <p className="mt-1 line-clamp-2 text-sm text-ink"><MathText text={t.question} /></p>
              <p className="mt-1 flex flex-wrap gap-2 text-xs">
                {t.disabled && <span className="rounded bg-brick/10 px-1.5 text-brick">снято с выдачи</span>}
                {t.edited && <span className="rounded bg-indigo-soft px-1.5 text-sigtext">исправлено</span>}
                {t.conflict && <span className="rounded bg-brick/10 px-1.5 text-brick">банк обновился — проверить</span>}
              </p>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
