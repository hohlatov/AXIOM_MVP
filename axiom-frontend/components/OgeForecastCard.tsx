"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";
import { apiFetch } from "@/lib/api";

type Forecast = {
  forecast: number | null;
  max_points: number;
  sample: number;
  min_sample: number;
  numbers_tried: number;
  readiness: number;
  mastered_numbers: number;
  mastered_subtopics: number;
  total_subtopics: number;
  numbers: { number: number; state: "mastered" | "learning" | "new" }[];
};

/**
 * Прогноз баллов ОГЭ и готовность (фаза 4, формулы Валентины, считает сервер: app/api/v1/forecast.py).
 * Прогноз показываем только при достаточной выборке — иначе честно пишем, сколько ещё решить.
 * По умолчанию свёрнут в одну строку с главными цифрами: на телефоне, планшете и ноутбуке полная карточка занимает
 * много места. Развернуть можно всегда; выбор ученика браузер запоминает.
 */
const OPEN_KEY = "axiom_forecast_open";

function savedOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) === "1";
  } catch {
    return false;   // приватный режим или запрет хранилища — просто свёрнут
  }
}
export function OgeForecastCard({ compact = false }: { compact?: boolean }) {
  const [data, setData] = useState<Forecast | null>(null);
  const [open, setOpen] = useState(false);
  const bodyId = useId();

  useEffect(() => {
    setOpen(savedOpen());
    apiFetch<Forecast>("/api/v1/progress/oge-forecast").then(setData).catch(() => setData(null));
  }, []);

  function toggle() {
    setOpen((was) => {
      try { localStorage.setItem(OPEN_KEY, was ? "0" : "1"); } catch { /* не запомним — не страшно */ }
      return !was;
    });
  }

  if (!data) return null;
  const left = Math.max(0, data.min_sample - data.sample);
  const pad = compact ? "p-4" : "p-5";
  return (
    <section aria-label="Прогноз ОГЭ" className={`rounded-card border border-hairline bg-card ${compact ? "" : "mt-5"}`}>
      <button type="button" onClick={toggle} aria-expanded={open} aria-controls={bodyId}
              className={`focus-ring flex w-full items-center justify-between gap-3 rounded-card text-left ${open ? `${pad} pb-0` : pad}`}>
        <span className="min-w-0 text-sm text-ink">
          <span className="font-medium">Прогноз ОГЭ</span>
          {!open && (
            <span className="text-muted">
              {" · "}{data.forecast === null ? "пока нет" : <><span className="font-mono text-ink">{data.forecast}</span> из {data.max_points}</>}
              {" · "}готовность <span className="font-mono text-ink">{data.readiness}%</span>
            </span>
          )}
        </span>
        <span className="shrink-0 text-xs text-sigtext">{open ? "Свернуть ▴" : "Подробнее ▾"}</span>
      </button>
      {open && (
      <div id={bodyId} className={`${pad} pt-3`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-display text-3xl font-semibold text-ink">
            {data.forecast === null ? "—" : <><span className="font-mono">{data.forecast}</span> <span className="text-lg text-muted">из {data.max_points}</span></>}
          </p>
          <p className="mt-1 max-w-sm text-xs text-muted">
            {data.forecast === null
              ? `Реши ещё ${left} ${left === 1 ? "задание" : left < 5 ? "задания" : "заданий"} в «Вариантах ОГЭ» или «Навыках» — и появится прогноз.`
              : `Первичных баллов по ${data.sample} решениям за 30 дней (номеров: ${data.numbers_tried} из 25). Это оценка по тренировке, не результат экзамена.`}
          </p>
        </div>
        <div className={compact ? "" : "text-right"}>
          <p className="text-xs text-muted">Готовность</p>
          <p className="mt-1 font-mono text-2xl text-ink">{data.readiness}%</p>
          <p className="mt-1 text-xs text-muted">номеров освоено: {data.mastered_numbers} из 25 · тем: {data.mastered_subtopics} из {data.total_subtopics}</p>
        </div>
      </div>
      <div className={`mt-4 grid gap-1 ${compact ? "grid-cols-9" : "grid-cols-9 sm:grid-cols-[repeat(25,minmax(0,1fr))]"}`} aria-label="Номера ОГЭ">
        {data.numbers.map((n) => (
          <span key={n.number} title={n.state === "mastered" ? "освоено" : n.state === "learning" ? "в процессе" : "не начато"}
            aria-label={`Задание ${n.number}: ${n.state === "mastered" ? "освоено" : n.state === "learning" ? "в процессе" : "не начато"}`}
            className={`grid h-7 place-items-center rounded font-mono text-[11px] ${
              n.state === "mastered" ? "bg-indigo text-onprimary" : n.state === "learning" ? "bg-indigo-soft text-sigtext" : "bg-paper text-muted"}`}>
            {n.number}
          </span>
        ))}
      </div>
      <p className="mt-3 text-xs text-muted">
        Освоено — последний ответ верный и не меньше 70 % верных из пяти последних.{" "}
        <Link href="/oge" className="text-sigtext underline-offset-2 hover:underline">Решить вариант</Link>
      </p>
      </div>
      )}
    </section>
  );
}
