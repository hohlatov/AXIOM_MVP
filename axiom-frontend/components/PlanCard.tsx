"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { QUIZ_KEY, REF_KEY } from "@/lib/quiz";

type Plan = {
  exam_date: string;
  days_left: number;
  weeks_left: number;
  target_grade: number | null;
  target_points: number | null;
  scale_note: string;
  forecast: number | null;
  points_gap: number | null;
  mastered_numbers: number;
  week_start: string;
  focus: { number: number; title: string; points: number; state: string; accuracy: number | null; done: boolean }[];
};

const STATE: Record<string, string> = { new: "ещё не решал", learning: "в процессе", mastered: "освоен" };

/**
 * План недели «где лежат баллы» (growth-features R1): до ОГЭ — N недель, цель в баллах, три номера на эту неделю,
 * где баллы прибавятся быстрее. План фиксирован с понедельника, освоенные номера отмечаются сразу.
 */
export function PlanCard() {
  const [plan, setPlan] = useState<Plan | null>(null);
  useEffect(() => {
    (async () => {
      // после регистрации: ответы теста «прогноз за 10 минут» (до входа) — в аккаунт, и план считается уже по ним
      let quizId: string | null = null;
      try { quizId = localStorage.getItem(QUIZ_KEY); } catch { /* без хранилища — переносить нечего */ }
      if (quizId) {
        try {
          const r = await apiFetch<{ claimed: number }>(`/api/v1/quiz/${quizId}/claim`, { method: "POST" });
          if (r.claimed) track("quiz_claimed", { answers: r.claimed });
        } catch { /* тест устарел — ничего страшного */ }
        try { localStorage.removeItem(QUIZ_KEY); } catch { /* — */ }
      }
      // пришёл по ссылке друга (/r/<код>) — привязать приглашение (один раз, в первую неделю после регистрации)
      let ref: string | null = null;
      try { ref = localStorage.getItem(REF_KEY); } catch { /* — */ }
      if (ref) {
        try {
          const r = await apiFetch<{ linked: boolean }>("/api/v1/referral/claim", { method: "POST", body: JSON.stringify({ code: ref }) });
          if (r.linked) track("referral_linked", {});
        } catch { /* неверный код — не страшно */ }
        try { localStorage.removeItem(REF_KEY); } catch { /* — */ }
      }
      setPlan(await apiFetch<Plan>("/api/v1/progress/plan").catch(() => null));
    })();
  }, []);
  if (!plan) return null;
  const done = plan.focus.filter((f) => f.done).length;
  return (
    <section aria-label="План на неделю" className="mt-3 rounded-card border border-hairline bg-card px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm font-semibold text-ink">План на неделю · {done} из {plan.focus.length}</p>
        <p className="font-mono text-xs text-muted">до ОГЭ {plan.days_left} дн.</p>
      </div>
      <p className="mt-1 text-sm text-muted">
        {plan.target_points !== null ? (
          <>
            Цель «{plan.target_grade}» — от <span className="font-mono text-ink">{plan.target_points}</span> баллов
            {plan.forecast !== null && <>, прогноз сейчас <span className="font-mono text-ink">{plan.forecast}</span>
              {plan.points_gap ? <> — не хватает <span className="font-mono text-ink">{plan.points_gap}</span></> : " — цель достигнута, держим"}</>}
            <span className="text-xs"> ({plan.scale_note})</span>.
          </>
        ) : (
          <><Link href="/goal" className="text-sigtext underline-offset-2 hover:underline">Задай цель</Link> — и план покажет, сколько баллов не хватает.</>
        )}
      </p>
      <ul className="mt-3 grid gap-2 sm:grid-cols-3">
        {plan.focus.map((f) => (
          <li key={f.number}>
            <Link href={`/oge?number=${f.number}`} onClick={() => track("plan_number_opened", { number: f.number })}
                  className={`focus-ring block rounded-lg border px-3 py-2 text-sm hover:bg-paper ${f.done ? "border-teal/50 bg-teal-soft" : "border-hairline"}`}>
              <span className="flex items-baseline justify-between gap-2">
                <span className="font-mono font-semibold text-ink">№{f.number}</span>
                <span className="text-xs text-muted">+{f.points} {f.points === 1 ? "балл" : "балла"}</span>
              </span>
              <span className="mt-0.5 block truncate text-xs text-ink">{f.title}</span>
              <span className={`mt-0.5 block text-xs ${f.done ? "text-teal" : "text-muted"}`}>
                {f.done ? "освоен ✓" : STATE[f.state] ?? f.state}{!f.done && f.accuracy !== null ? ` · ${Math.round(f.accuracy * 100)} % верных` : ""}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">Номера выбраны там, где баллы прибавятся быстрее всего. План обновляется по понедельникам.</p>
    </section>
  );
}
