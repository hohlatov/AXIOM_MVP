"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { Button, Notice } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

type Group = "full" | "control";
type Experiment = {
  enabled: boolean;
  changed_at: string | null;
  changed_by: string | null;
  groups: Record<Group, { total: number; assigned: number }>;
};
type Participant = { id: string; email: string | null; vk: boolean; group: Group; assigned_at: string | null; created_at: string };

const GROUP_LABEL: Record<Group, string> = { full: "Полный функционал", control: "Контрольная (без помощи)" };
const date = (s: string | null) => (s ? new Date(s).toLocaleString("ru-RU") : "—");

/**
 * Эксперимент на двух группах (только владелец, docs/product/experiment-groups.md): тумблер старта, численность
 * групп, ученики с группами и смена группы. Каждое действие — в журнал сотрудников.
 */
export default function ExperimentPage() {
  return (
    <AdminShell title="Эксперимент" permission="experiment.manage">
      <ExperimentPanel />
    </AdminShell>
  );
}

function ExperimentPanel() {
  const [state, setState] = useState<Experiment | null>(null);
  const [people, setPeople] = useState<Participant[] | null>(null);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => {
    const [s, p] = await Promise.all([
      apiFetch<Experiment>("/api/v1/admin/experiment"),
      apiFetch<Participant[]>(`/api/v1/admin/experiment/participants?only_assigned=${all ? "false" : "true"}`),
    ]);
    setState(s);
    setPeople(p);
  }, [all]);

  useEffect(() => { load().catch(() => setMessage({ ok: false, text: "Не удалось загрузить" })); }, [load]);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await load();
      setMessage({ ok: true, text: done });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось" });
    } finally {
      setBusy(false);
    }
  }

  function toggle() {
    if (!state) return;
    const enabled = !state.enabled;
    const question = enabled
      ? "Запустить эксперимент? С этого момента новые ученики будут распределяться по группам поровну."
      : "Остановить эксперимент? Новые ученики будут попадать в полную группу. Группы уже распределённых не изменятся.";
    if (!confirm(question)) return;
    void run(() => apiFetch("/api/v1/admin/experiment", { method: "POST", body: JSON.stringify({ enabled }) }),
             enabled ? "Эксперимент запущен." : "Эксперимент остановлен.");
  }

  function switchGroup(p: Participant) {
    const to: Group = p.group === "control" ? "full" : "control";
    if (!confirm(`Перевести ${p.email ?? "ученика (VK ID)"} в группу «${GROUP_LABEL[to]}»? Смена попадёт в журнал.`)) return;
    void run(() => apiFetch(`/api/v1/admin/users/${p.id}/group`, { method: "POST", body: JSON.stringify({ group: to }) }),
             "Группа изменена.");
  }

  if (!state) return <Skeleton lines={4} />;

  return (
    <div className="max-w-3xl space-y-5">
      <section className="space-y-3 rounded-card border border-hairline bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-display text-lg font-semibold text-ink">
              {state.enabled ? "Эксперимент идёт" : "Эксперимент остановлен"}
            </p>
            <p className="text-sm text-muted">
              {state.changed_at ? `${state.enabled ? "Запущен" : "Остановлен"} ${date(state.changed_at)}${state.changed_by ? ` · ${state.changed_by}` : ""}` : "Ещё не запускался"}
            </p>
          </div>
          <button type="button" role="switch" aria-checked={state.enabled} aria-label="Эксперимент" disabled={busy} onClick={toggle}
                  className={`focus-ring relative h-8 w-14 shrink-0 rounded-full transition-colors disabled:opacity-50 ${state.enabled ? "bg-teal" : "bg-hairline"}`}>
            <span className={`absolute top-1 h-6 w-6 rounded-full bg-card shadow transition-all ${state.enabled ? "left-7" : "left-1"}`} />
          </button>
        </div>
        <p className="text-sm text-ink">
          {state.enabled
            ? "Новые ученики при регистрации попадают в группу, где сейчас меньше участников; при равенстве — случайно."
            : "Новые ученики попадают в полную группу. Включите, когда начнётся эксперимент."}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          {(Object.keys(GROUP_LABEL) as Group[]).map((g) => (
            <div key={g} className="rounded-lg border border-hairline p-3">
              <p className="text-sm text-muted">{GROUP_LABEL[g]}</p>
              <p className="font-mono text-2xl text-ink">{state.groups[g].assigned}</p>
              <p className="text-xs text-muted">участников эксперимента · всего в группе {state.groups[g].total}</p>
            </div>
          ))}
        </div>
      </section>

      {message && <p role="status" className={`text-sm ${message.ok ? "text-teal" : "text-brick"}`}>{message.text}</p>}

      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-base font-semibold text-ink">Ученики</h2>
          <label className="flex items-center gap-2 text-sm text-muted">
            <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
            показать и зарегистрированных до эксперимента
          </label>
        </div>
        <Notice>Смена группы посреди эксперимента портит сравнение — меняйте только чтобы исправить ошибку.</Notice>
        {!people ? <Skeleton lines={4} /> : people.length === 0 ? (
          <p className="text-sm text-muted">{all ? "Учеников нет." : "Участников пока нет: они появятся после запуска эксперимента."}</p>
        ) : (
          <div className="overflow-x-auto rounded-card border border-hairline bg-card">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted">
                <tr><th className="px-3 py-2">Ученик</th><th className="px-3">Группа</th><th className="px-3">В эксперименте с</th><th className="px-3" /></tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr key={p.id} className="border-t border-hairline align-middle">
                    <td className="px-3 py-2 font-mono text-xs">
                      <Link href={`/admin/actions?user=${p.id}`} className="focus-ring text-teal underline">{p.email ?? "вход через VK ID"}</Link>
                    </td>
                    <td className="px-3 py-2">{GROUP_LABEL[p.group]}</td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-xs">{p.assigned_at ? date(p.assigned_at) : "до эксперимента"}</td>
                    <td className="px-3 py-2 text-right">
                      <Button variant="secondary" disabled={busy} onClick={() => switchGroup(p)}>
                        {p.group === "control" ? "В полную" : "В контрольную"}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
