"use client";

import { useEffect, useState } from "react";
import { RailCard } from "@/components/WithRail";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";

type Reminders = { enabled: boolean; hour: number; channel: string; has_email: boolean; mail_ready: boolean };
const HOURS = Array.from({ length: 15 }, (_, i) => i + 7);   // 7:00–21:00 — ночью не пишем

/** Напоминание о пятиминутке на почту: по согласию, в выбранный час, в дни занятий из цели. */
export function RemindersCard() {
  const [r, setR] = useState<Reminders | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<Reminders>("/api/v1/reminders").then(setR).catch(() => setR(null));
  }, []);

  async function save(patch: Partial<Pick<Reminders, "enabled" | "hour">>) {
    const before = r;
    setR((cur) => (cur ? { ...cur, ...patch } : cur));   // сразу отражаем выбор, при ошибке — откатываем
    setBusy(true);
    try {
      const next = await apiFetch<Reminders>("/api/v1/reminders", { method: "PATCH", body: JSON.stringify(patch) });
      setR(next);
      track("reminders_changed", { enabled: next.enabled, hour: next.hour, channel: next.channel });
    } catch {
      setR(before);
    } finally {
      setBusy(false);
    }
  }

  if (!r) return null;
  return (
    <RailCard title="Напоминания">
      {!r.has_email ? (
        <p className="text-sm text-muted">Напоминания приходят на почту, а в аккаунте её нет (вход через VK).</p>
      ) : (
        <>
          <label className="flex items-center justify-between gap-3 text-sm text-ink">
            Напоминать о пятиминутке на почту
            <input type="checkbox" role="switch" checked={r.enabled} disabled={busy}
              onChange={(e) => save({ enabled: e.target.checked })} className="h-5 w-5 accent-[rgb(var(--signal))]" />
          </label>
          {r.enabled && (
            <label className="mt-2 flex items-center justify-between gap-3 text-sm text-muted">
              Во сколько
              <select value={r.hour} disabled={busy} onChange={(e) => save({ hour: Number(e.target.value) })}
                className="focus-ring rounded-lg border border-hairline bg-card px-2 py-1 font-mono text-ink">
                {HOURS.map((h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}
              </select>
            </label>
          )}
          <p className="mt-2 text-xs text-muted">
            В дни занятий из твоей цели и только если пятиминутка ещё не решена. Отключить можно здесь или по ссылке в письме.
            {r.enabled && !r.mail_ready && " Письма начнут приходить, как только подключим почту сервиса."}
          </p>
        </>
      )}
    </RailCard>
  );
}
