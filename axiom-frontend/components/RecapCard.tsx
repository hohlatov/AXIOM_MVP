"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type Recap = {
  week_start: string; empty: boolean; active_days: number; goal_days: number | null; answers: number; correct: number;
  forecast: number | null; forecast_before: number | null; new_numbers: number[]; fixed_mistakes: number; mistake_topics: string[];
};

const HIDDEN_KEY = "axiom_recap_hidden";   // неделя, итог которой ученик скрыл

/**
 * Итог прошлой недели (growth-features R5): что выросло, ритм и три темы ошибок на эту неделю. Сервер:
 * app/weekly_recap.py — тот же итог уходит письмом в понедельник тем, кто включил напоминания.
 * Тон — без «ты отстаёшь»; пустую неделю без ошибок не показываем.
 */
export function RecapCard() {
  const [r, setR] = useState<Recap | null>(null);
  const [hidden, setHidden] = useState(true);
  useEffect(() => {
    apiFetch<Recap>("/api/v1/progress/recap").then((d) => {
      setR(d);
      let h: string | null = null;
      try { h = localStorage.getItem(HIDDEN_KEY); } catch { /* — */ }
      setHidden(h === d.week_start);
    }).catch(() => setR(null));
  }, []);
  if (!r || r.empty || hidden) return null;

  const from = new Date(r.week_start);
  const to = new Date(from.getTime() + 6 * 86400000);
  const fmt = (d: Date) => d.toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
  const grew = r.forecast !== null && r.forecast_before !== null && r.forecast > r.forecast_before;
  function hide() {
    try { localStorage.setItem(HIDDEN_KEY, r!.week_start); } catch { /* — */ }
    setHidden(true);
  }
  return (
    <section aria-label="Итог недели" className="mt-3 rounded-card border border-hairline bg-card px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm font-semibold text-ink">Итог недели · {fmt(from)} – {fmt(to)}</p>
        <button type="button" onClick={hide} className="focus-ring text-xs text-muted hover:text-ink">Скрыть</button>
      </div>
      <ul className="mt-2 space-y-1 text-sm text-ink">
        {r.answers > 0 ? (
          <li>
            Занимался {r.active_days} дн.{r.goal_days ? ` из ${r.goal_days} по цели` : ""} · заданий: <span className="font-mono">{r.answers}</span>,
            верно — <span className="font-mono">{Math.round((100 * r.correct) / r.answers)} %</span>
          </li>
        ) : (
          <li>На прошлой неделе занятий не было — начни с пятиминутки, это пять минут.</li>
        )}
        {r.new_numbers.length > 0 && <li>Освоены: <span className="font-mono">{r.new_numbers.map((n) => `№${n}`).join(", ")}</span></li>}
        {grew && <li>Прогноз вырос: <span className="font-mono">{r.forecast_before} → {r.forecast}</span> из 31</li>}
        {r.fixed_mistakes > 0 && <li>Исправлено ошибок: <span className="font-mono">{r.fixed_mistakes}</span></li>}
      </ul>
      {r.mistake_topics.length > 0 && (
        <div className="mt-3 rounded-lg bg-paper px-4 py-3">
          <p className="text-xs text-muted">На эту неделю — разобрать ошибки:</p>
          <ul className="mt-1 list-disc pl-5 text-sm text-ink">
            {r.mistake_topics.map((t) => <li key={t}>{t}</li>)}
          </ul>
          <Link href="/mistakes" className="focus-ring mt-2 inline-block text-sm font-medium text-sigtext hover:underline">Открыть журнал ошибок</Link>
        </div>
      )}
    </section>
  );
}
