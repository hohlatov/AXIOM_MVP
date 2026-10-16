"use client";

import { useEffect, useState } from "react";
import { ShareButtons } from "@/components/ShareButtons";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { sharePath } from "@/lib/share";

type Achievement = { number: number; title: string; earned_at: string; new: boolean };
type Achievements = { total: number; earned: Achievement[] };

/**
 * Достижения «№N ОГЭ освоен» (growth-features R6 + A6). Номер, освоенный хоть раз, остаётся достижением (сервер:
 * app/api/v1/achievements.py); текущее состояние номеров — в прогнозе. Новое — с поздравлением и «поделиться».
 * Пока нет ни одного — карточку не показываем. На главной (onlyNew) — только когда есть новое; весь список — в профиле.
 */
export function AchievementsCard({ onlyNew = false }: { onlyNew?: boolean }) {
  const [data, setData] = useState<Achievements | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  useEffect(() => {
    apiFetch<Achievements>("/api/v1/progress/achievements").then((d) => {
      setData(d);
      const fresh = d.earned.filter((a) => a.new);
      if (fresh.length) setPicked(fresh[fresh.length - 1].number);
    }).catch(() => setData(null));
  }, []);
  if (!data || !data.earned.length) return null;

  const fresh = data.earned.filter((a) => a.new);
  if (onlyNew && !fresh.length) return null;   // на главной — только поздравление; весь список в профиле
  const current = data.earned.find((a) => a.number === picked) ?? null;

  function seen() {
    if (!fresh.length) return;
    track("achievement_seen", { numbers: fresh.map((a) => a.number) });
    void apiFetch("/api/v1/progress/achievements/seen", { method: "POST" }).catch(() => { /* покажем ещё раз — не страшно */ });
    setData((d) => d && { ...d, earned: d.earned.map((a) => ({ ...a, new: false })) });
  }

  return (
    <section aria-label="Достижения" className="mt-3 rounded-card border border-hairline bg-card px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm font-semibold text-ink">Достижения · {data.earned.length} из {data.total}</p>
        <p className="text-xs text-muted">номер освоен — навсегда в списке</p>
      </div>
      {fresh.length > 0 && (
        <p role="status" className="mt-2 text-sm text-ink">
          {fresh.length === 1 ? `Новое: задание №${fresh[0].number} освоено!` : `Новые: ${fresh.map((a) => `№${a.number}`).join(", ")} освоены!`}{" "}
          <button type="button" onClick={seen} className="focus-ring text-xs text-muted hover:text-ink">Понятно</button>
        </p>
      )}
      <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Освоенные номера ОГЭ">
        {data.earned.map((a) => (
          <li key={a.number}>
            <button type="button" aria-pressed={a.number === picked} title={a.title}
                    onClick={() => setPicked(a.number === picked ? null : a.number)}
                    className={`focus-ring grid h-8 min-w-8 place-items-center rounded px-1.5 font-mono text-xs ${
                      a.number === picked ? "bg-indigo text-onprimary" : a.new ? "bg-indigo-soft text-sigtext ring-1 ring-indigo" : "bg-indigo-soft text-sigtext"}`}>
              №{a.number}
            </button>
          </li>
        ))}
      </ul>
      {current ? (
        <div className="mt-3 rounded-lg bg-paper px-4 py-3">
          <p className="text-sm text-ink">№{current.number} · {current.title}</p>
          <p className="mt-0.5 text-xs text-muted">Поделись карточкой — в ней нет имени и почты, только номер задания.</p>
          <div className="mt-2">
            <ShareButtons path={sharePath.number(current.number)} what="achievement" onShare={seen}
                          text={`Задание №${current.number} ОГЭ по математике освоено`} />
          </div>
        </div>
      ) : (
        <p className="mt-2 text-xs text-muted">Нажми на номер — появится карточка, которой можно поделиться.</p>
      )}
    </section>
  );
}
