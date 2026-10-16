import type { Challenge } from "@/lib/classes";

/** Общий прогресс классного челленджа (growth-features R7): только счёт класса, без списка «кто сколько». */
export function ChallengeBar({ ch }: { ch: Challenge }) {
  const pct = Math.min(100, Math.round((100 * ch.done) / ch.goal));
  const reached = ch.done >= ch.goal;
  const left = Math.max(0, Math.ceil((new Date(ch.ends_at).getTime() - Date.now()) / 86400000));
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="text-ink">
          <span className="font-mono">{ch.done}</span> из <span className="font-mono">{ch.goal}</span> верных ответов
          {reached && <span className="ml-1 text-sigtext">— цель взята!</span>}
        </span>
        <span className="text-xs text-muted">
          {ch.active ? `осталось ${left} дн.` : `завершён ${new Date(ch.ends_at).toLocaleDateString("ru-RU")}`}
        </span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-paper" role="progressbar" aria-label="Прогресс класса"
           aria-valuemin={0} aria-valuemax={ch.goal} aria-valuenow={Math.min(ch.done, ch.goal)}>
        <div className="h-full rounded-full bg-indigo" style={{ width: `${pct}%` }} />
      </div>
      {ch.mine !== null && ch.mine !== undefined && (
        <p className="mt-1 text-xs text-muted">Твой вклад: <span className="font-mono text-ink">{ch.mine}</span></p>
      )}
    </div>
  );
}
