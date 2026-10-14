"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { BLOCK_LABEL, FUNNEL_LABEL, STATE_LABEL, pct, type PilotMetrics } from "@/lib/metrics";

/**
 * Метрики пилота для оператора: дошли ли ученики до практики, возвращаются ли, растёт ли точность в теме,
 * закрываются ли ошибки. Только агрегаты; доступ — почтам из ADMIN_EMAILS (остальным API отвечает 404).
 * Определения — docs/product/pilot-metrics.md.
 */
export default function MetricsPage() {
  const { user, loading } = useRequireAuth();
  const [since, setSince] = useState("");
  const [data, setData] = useState<PilotMetrics | null>(null);
  const [denied, setDenied] = useState(false);

  useEffect(() => {
    if (!user) return;
    setData(null);
    apiFetch<PilotMetrics>(`/api/v1/admin/metrics${since ? `?since=${since}` : ""}`)
      .then(setData)
      .catch((e) => { if (e instanceof ApiError && e.status === 404) setDenied(true); });
  }, [user, since]);

  if (loading || !user) return null;
  if (denied) {
    return (
      <Shell>
        <h1 className="font-display text-2xl font-semibold text-ink">Страница не найдена</h1>
      </Shell>
    );
  }

  const funnelTop = data?.funnel[0]?.count || 0;
  return (
    <Shell>
      <div className="min-w-0 max-w-4xl">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Метрики пилота</h1>
        <p className="mt-1 text-sm text-muted">
          Только реальные ученики: тестовые аккаунты и администраторы не считаются. Без почт и имён.{" "}
          <Link href="/admin/feedback" className="underline">Сообщения об ошибках</Link>
        </p>
        <label className="mt-3 flex items-center gap-2 text-sm text-ink">
          Ученики, зарегистрированные с
          <input type="date" value={since} onChange={(e) => setSince(e.target.value)}
                 className="rounded-md border border-hairline bg-card px-2 py-1 focus-ring" />
          {since && <button type="button" onClick={() => setSince("")} className="text-indigo underline">все</button>}
        </label>

        {!data && <div className="mt-6"><Skeleton lines={6} /></div>}
        {data && (
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            <Card title="Воронка" wide>
              <p className="mb-2 text-xs text-muted">
                Учеников: {data.students}; не учтено тестовых и служебных аккаунтов: {data.excluded_accounts}
              </p>
              {data.funnel.map((f) => (
                <Bar key={f.step} label={FUNNEL_LABEL[f.step] ?? f.step} value={f.count}
                     share={funnelTop ? f.count / funnelTop : 0} />
              ))}
            </Card>

            <Card title="Возвращаются ли">
              <Row label="На следующий день" value={pct(data.retention.day_1.rate)}
                   hint={`${data.retention.day_1.returned} из ${data.retention.day_1.eligible}`} />
              <Row label="На второй неделе (дни 7–13)" value={pct(data.retention.week_2.rate)}
                   hint={`${data.retention.week_2.returned} из ${data.retention.week_2.eligible}`} />
              <p className="mt-2 text-xs text-muted">Считаются только те, у кого окно уже закончилось.</p>
            </Card>

            <Card title="Последние 7 дней">
              <Row label="Занимались" value={String(data.activity.active_7d)} />
              <Row label="Ответов" value={String(data.activity.attempts_7d)} />
              <Row label="Ответов на ученика" value={data.activity.attempts_per_active_7d?.toString() ?? "—"} />
              <Row label="Доля верных" value={pct(data.activity.accuracy_7d)} />
            </Card>

            <Card title="Растёт ли точность в теме">
              <p className="mb-2 text-xs text-muted">Доля верных по номеру попытки ученика в одной теме.</p>
              {data.learning_curve.map((c) => (
                <Row key={c.attempt_from}
                     label={c.attempt_to ? `Попытки ${c.attempt_from}–${c.attempt_to}` : `Попытки ${c.attempt_from}+`}
                     value={pct(c.accuracy)} hint={`${c.attempts} отв.`} />
              ))}
            </Card>

            <Card title="Закрываются ли ошибки">
              <Row label="Ошибок в журнале" value={String(data.mistakes.created)} />
              <Row label="Исправлено" value={pct(data.mistakes.fixed_rate)} hint={`${data.mistakes.fixed}`} />
              <Row label="Медиана до исправления"
                   value={data.mistakes.median_days_to_fix === null ? "—" : `${data.mistakes.median_days_to_fix} дн.`} />
            </Card>

            <Card title="Темы по состоянию">
              {Object.entries(data.mastery.topics_by_state).map(([state, n]) => (
                <Row key={state} label={STATE_LABEL[state] ?? state} value={String(n)} />
              ))}
              <Row label="Учеников хотя бы с одной темой «Уверенно»+"
                   value={String(data.mastery.students_with_confident_topic)} />
            </Card>

            <Card title="Где занимаются (все ответы)">
              {Object.entries(data.activity.by_block).length === 0 && <p className="text-sm text-muted">Ответов пока нет.</p>}
              {Object.entries(data.activity.by_block).map(([block, n]) => (
                <Row key={block} label={BLOCK_LABEL[block] ?? block} value={String(n)} />
              ))}
            </Card>

            <Card title="По неделям" wide>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-muted">
                    <tr><th className="py-1 pr-3">Неделя с</th><th className="pr-3">Новых</th><th className="pr-3">Активных</th>
                      <th className="pr-3">Ответов</th><th>Верных</th></tr>
                  </thead>
                  <tbody className="font-mono">
                    {data.weekly.map((w) => (
                      <tr key={w.week_start} className="border-t border-hairline">
                        <td className="py-1 pr-3">{w.week_start}</td><td className="pr-3">{w.new_students}</td>
                        <td className="pr-3">{w.active_students}</td><td className="pr-3">{w.attempts}</td>
                        <td>{pct(w.accuracy)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}
      </div>
    </Shell>
  );
}

function Card({ title, wide, children }: { title: string; wide?: boolean; children: ReactNode }) {
  return (
    <section className={`rounded-card border border-hairline bg-card p-4 ${wide ? "md:col-span-2" : ""}`}>
      <h2 className="mb-2 font-semibold text-ink">{title}</h2>
      {children}
    </section>
  );
}

function Row({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-t border-hairline py-1.5 text-sm first:border-t-0">
      <span className="text-ink">{label}</span>
      <span className="font-mono text-ink">
        {value}{hint && <span className="ml-2 text-xs text-muted">{hint}</span>}
      </span>
    </div>
  );
}

function Bar({ label, value, share }: { label: string; value: number; share: number }) {
  return (
    <div className="py-1 text-sm">
      <div className="flex justify-between"><span className="text-ink">{label}</span><span className="font-mono">{value}</span></div>
      <div className="mt-1 h-2 rounded bg-hairline">
        <div className="h-2 rounded bg-indigo" style={{ width: `${Math.round(share * 100)}%` }} />
      </div>
    </div>
  );
}
