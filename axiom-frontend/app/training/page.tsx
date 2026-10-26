"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";

type Forecast = {
  forecast: number | null; max_points: number; mastered_numbers: number;
  numbers: { number: number; state: "mastered" | "learning" | "new" }[];
};
type Plan = { focus: { number: number }[] };
type PracticeCatalogue = { numbers: { number: number }[] };

const NUMBERS = Array.from({ length: 25 }, (_, i) => i + 1);
const STATE_LABEL = { mastered: "освоено", learning: "в процессе", new: "ещё не решал" } as const;

/**
 * «Тренировка» (макет «новая главная», 16.10.2026): всё, что раньше было в «Вариантах ОГЭ» и «Навыках», с одного экрана.
 * Полный вариант — раз в месяц; задания по номерам — сетка 1–25 с состоянием номера и отметкой плана недели.
 * Номера с практикой по шагам (сейчас 6–8) ведут в /practice, остальные — в «Варианты ОГЭ».
 */
export default function TrainingPage() {
  const { user, loading } = useRequireAuth();
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [focus, setFocus] = useState<Set<number>>(new Set());
  const [practice, setPractice] = useState<Set<number>>(new Set());
  useEffect(() => {
    if (!user) return;
    apiFetch<Forecast>("/api/v1/progress/oge-forecast").then(setForecast).catch(() => setForecast(null));
    apiFetch<Plan>("/api/v1/progress/plan").then((p) => setFocus(new Set(p.focus.map((f) => f.number)))).catch(() => {});
    apiFetch<PracticeCatalogue>("/api/v1/practice/catalogue")
      .then((c) => setPractice(new Set(c.numbers.map((x) => x.number)))).catch(() => {});   // 404 без сервиса — по-старому
  }, [user]);
  if (loading || !user) return null;

  const state = new Map(forecast?.numbers.map((n) => [n.number, n.state]) ?? []);
  return (
    <Shell>
      <div className="mx-auto max-w-2xl">
        <h1 className="font-display text-[28px] font-bold leading-tight text-ink">Тренировка</h1>
        {forecast && (
          <p className="mt-1 text-base text-muted">
            {forecast.forecast !== null ? <>Прогноз ОГЭ: <span className="font-mono text-ink">{forecast.forecast}</span> из {forecast.max_points} · </> : null}
            освоено заданий: <span className="font-mono text-ink">{forecast.mastered_numbers}</span> из 25
          </p>
        )}

        <Link href="/oge" onClick={() => track("recommendation_clicked", { action: "variant", from: "training" })}
              className="focus-ring mt-5 block rounded-[20px] border border-hairline bg-card p-5 hover:bg-paper">
          <span className="block text-[19px] font-bold text-ink">Полный вариант ОГЭ</span>
          <span className="mt-1.5 block text-base leading-relaxed text-muted">
            25 заданий, как на экзамене. Решай раз в месяц и смотри, как растёт результат.
          </span>
          <span className="mt-2 block text-base font-semibold text-sigtext">Начать вариант →</span>
        </Link>

        <section aria-labelledby="numbers-h" className="mt-7">
          <h2 id="numbers-h" className="text-[19px] font-bold text-ink">Задания по номерам</h2>
          <p className="mt-1 text-base text-muted">Выбери номер, и потренируешь только его</p>
          <ul aria-label="Номера заданий ОГЭ" className="mt-4 grid grid-cols-5 gap-2">
            {NUMBERS.map((n) => {
              const st = state.get(n) ?? "new";
              const inPlan = focus.has(n);
              return (
                <li key={n}>
                  <Link href={practice.has(n) ? `/practice?number=${n}` : `/oge?number=${n}`}
                        onClick={() => track("plan_number_opened", { number: n, from: "training" })}
                        aria-label={`Задание ${n}: ${STATE_LABEL[st]}${inPlan ? ", в плане недели" : ""}${practice.has(n) ? ", по шагам" : ""}`}
                        className={`focus-ring grid h-[52px] place-items-center rounded-xl font-mono text-[17px] font-semibold ${
                          st === "mastered" ? "bg-indigo text-onprimary" : st === "learning" ? "bg-indigo-soft text-sigtext" : "bg-raised text-ink"
                        } ${inPlan ? "ring-2 ring-inset ring-amber" : ""}`}>
                    {n}
                  </Link>
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-sm text-muted">Задания 20–25 с развёрнутым решением, до 2 баллов.</p>
          <ul aria-hidden="true" className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-[13px] text-muted">
            <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-indigo" />освоено</li>
            <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-indigo-soft ring-1 ring-indigo" />в процессе</li>
            <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded ring-2 ring-amber" />в плане недели</li>
          </ul>
        </section>

        <Link href="/skills" className="focus-ring mt-7 flex min-h-[60px] items-center gap-3 rounded-card border border-hairline bg-card px-4 hover:bg-paper">
          <span className="flex-1">
            <span className="block text-base font-medium text-ink">Темы и теория</span>
            <span className="block text-sm text-muted">разбор каждого номера: правило, пример, задания по подтемам</span>
          </span>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
               aria-hidden="true" className="text-muted"><path d="M9 6l6 6-6 6" /></svg>
        </Link>
      </div>
    </Shell>
  );
}
