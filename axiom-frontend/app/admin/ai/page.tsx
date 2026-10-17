"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { Button, Notice } from "@/components/ui";
import { ApiError, apiDownload, apiFetch } from "@/lib/api";

type Setting = {
  key: string; label: string; kind: "bool" | "int"; group: string; value: boolean | number; default: boolean | number;
  overridden: boolean; minimum: number; maximum: number;
};
type AiPage = {
  usage: ({ day: string; all: number } & Record<string, number | string>)[];
  limits: Record<string, number>;
  settings: Setting[];
  model: { where: string; note: string };
};

const KINDS: [string, string][] = [
  ["chat", "Ассистент"], ["oge_grade", "Часть 2"], ["hint", "Подсказки"], ["together", "Вместе"],
  ["skill_check", "Навыки"], ["theory", "Теория"],
];

/**
 * ИИ (команда, docs/architecture/admin-panel.md §6.7): расход модели, проверка части 2 и лимиты — кнопкой, без SSH;
 * сообщения учеников об ответах ассистента и их выгрузка. Модель выбирается в сервисе ИИ.
 */
export default function AiPage() {
  return (
    <AdminShell title="ИИ" permission="ai.settings">
      <Ai />
    </AdminShell>
  );
}

function Ai() {
  const [data, setData] = useState<AiPage | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => setData(await apiFetch<AiPage>("/api/v1/admin/ai")), []);
  useEffect(() => { void load(); }, [load]);

  async function save(key: string, value: boolean | number | null, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      await apiFetch("/api/v1/admin/ai/settings", { method: "PATCH", body: JSON.stringify({ key, value }) });
      setMessage({ ok: true, text: done });
      await load();
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось" });
    } finally {
      setBusy(false);
    }
  }

  if (!data) return <Skeleton lines={6} />;
  const features = data.settings.filter((s) => s.kind === "bool");
  const limits = data.settings.filter((s) => s.kind === "int");
  return (
    <div className="max-w-4xl space-y-6">
      {message && <p role="status" className={`text-sm ${message.ok ? "text-teal" : "text-brick"}`}>{message.text}</p>}

      <section className="rounded-card border border-hairline bg-card p-4">
        <h2 className="font-semibold text-ink">Функции</h2>
        {features.map((s) => (
          <div key={s.key} className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-ink">{s.label}{s.overridden ? <span className="ml-2 text-xs text-muted">изменено в админке</span> : null}</span>
            <Button variant={s.value ? "secondary" : "primary"} disabled={busy}
                    onClick={() => save(s.key, !s.value, s.value ? `${s.label}: выключено.` : `${s.label}: включено.`)}>
              {s.value ? "Выключить" : "Включить"}
            </Button>
          </div>
        ))}
        <p className="mt-3 text-xs text-muted">Без проверки моделью ученик сам сверяет решение части 2 с образцом. Это бесплатно.</p>
      </section>

      <section className="rounded-card border border-hairline bg-card p-4">
        <h2 className="font-semibold text-ink">Лимиты в сутки</h2>
        <p className="mt-1 text-xs text-muted">Сверх лимита ученик получает ответ без модели (шаблоны, самопроверка). Сутки считаются по Москве.</p>
        {limits.map((s) => <LimitRow key={s.key} s={s} busy={busy} onSave={save} />)}
      </section>

      <section className="rounded-card border border-hairline bg-card p-4">
        <h2 className="font-semibold text-ink">Расход за 14 дней</h2>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr><th className="py-1 pr-3">День</th><th className="pr-3">Всего</th>{KINDS.map(([k, l]) => <th key={k} className="pr-3">{l}</th>)}</tr>
            </thead>
            <tbody className="font-mono">
              {data.usage.map((d) => (
                <tr key={d.day} className="border-t border-hairline">
                  <td className="py-1 pr-3">{d.day}</td>
                  <td className={`pr-3 ${d.all > data.limits.global * 0.8 ? "text-brick" : ""}`}>{d.all}</td>
                  {KINDS.map(([k]) => <td key={k} className="pr-3">{d[k] as number}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-card border border-hairline bg-card p-4 text-sm">
        <h2 className="font-semibold text-ink">Сообщения учеников об ответах ассистента</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href="/admin/feedback?type=ai" className="focus-ring rounded-md border border-hairline px-3 py-1.5 text-sigtext hover:bg-paper">Открыть</Link>
          <Button variant="secondary" disabled={busy}
                  onClick={() => apiDownload("/api/v1/admin/feedback/export.csv?type=ai", "axiom-feedback-ai.csv").catch(() =>
                    setMessage({ ok: false, text: "Не удалось скачать" }))}>
            Скачать CSV
          </Button>
        </div>
      </section>

      <Notice>Модель: {data.model.where}. {data.model.note}.</Notice>
    </div>
  );
}

function LimitRow({ s, busy, onSave }: { s: Setting; busy: boolean; onSave: (k: string, v: number | null, done: string) => void }) {
  const [value, setValue] = useState(String(s.value));
  useEffect(() => { setValue(String(s.value)); }, [s.value]);
  const n = Number(value);
  const valid = Number.isInteger(n) && n >= s.minimum && n <= s.maximum;
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
      <span className="min-w-0 flex-1 text-ink">
        {s.label}
        <span className="ml-2 text-xs text-muted">{s.overridden ? `изменено · в .env ${s.default}` : "как в .env"}</span>
      </span>
      <span className="flex items-center gap-2">
        <input aria-label={s.label} type="number" min={s.minimum} max={s.maximum} value={value} onChange={(e) => setValue(e.target.value)}
               className="w-24 rounded-md border border-hairline bg-card px-2 py-1 font-mono text-sm focus-ring" />
        <Button variant="secondary" disabled={busy || !valid || n === s.value} onClick={() => onSave(s.key, n, `${s.label}: ${n}.`)}>Сохранить</Button>
        {s.overridden && (
          <button type="button" disabled={busy} onClick={() => onSave(s.key, null, `${s.label}: как в .env.`)}
                  className="focus-ring text-xs text-muted hover:text-ink">по умолчанию</button>
        )}
      </span>
    </div>
  );
}
