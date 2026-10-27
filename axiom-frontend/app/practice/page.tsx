"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { PracticeBlitz } from "@/components/practice/PracticeBlitz";
import { PracticeRun } from "@/components/practice/PracticeRun";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import { LEVELS, NUMBER_TITLE, type PracticeCatalogue, type PracticeNumber, type PracticeProgress } from "@/lib/practice";

/**
 * Практика по шагам (макет 26.10.2026, экран 1): номер ОГЭ → ветка (№8: «Степени», «Корни») → сложность → решаем.
 * Открыт с /training (номера из PRACTICE_NUMBERS) как /practice?number=8. Прогресс хранит сервер.
 * У №6 есть быстрая проверка (экраны 4–5): 5 заданий, по итогу открываем ветку, с которой начать.
 */
export default function PracticePage() {
  const { user, loading } = useRequireAuth();
  const [number, setNumber] = useState<number | null>(null);
  const [entry, setEntry] = useState<PracticeNumber | null>(null);
  const [progress, setProgress] = useState<Record<string, PracticeProgress>>({});
  const [branch, setBranch] = useState("");
  const [level, setLevel] = useState(1);
  const [state, setState] = useState<"loading" | "ready" | "closed" | "error">("loading");
  const [running, setRunning] = useState<PracticeProgress | null>(null);
  const [blitz, setBlitz] = useState(false);

  useEffect(() => {
    const n = Number(new URLSearchParams(window.location.search).get("number"));
    setNumber(Number.isInteger(n) ? n : null);
  }, []);

  const load = useCallback(async (n: number) => {
    setState("loading");
    try {
      const cat = await apiFetch<PracticeCatalogue>("/api/v1/practice/catalogue");
      const e = cat.numbers.find((x) => x.number === n) ?? null;
      if (!e) { setState("closed"); return; }
      const ids = e.branches.length ? e.branches.map((b) => b.id) : [""];
      const all = await Promise.all(ids.map((id) =>
        apiFetch<PracticeProgress>(`/api/v1/practice/${n}/progress?branch=${encodeURIComponent(id)}`)));
      setEntry(e);
      setProgress(Object.fromEntries(all.map((p) => [p.branch, p])));
      // продолжить там, где начато: ветка с начатым заданием, иначе первая непройденная
      const started = all.find((p) => p.task) ?? all.find((p) => p.percent > 0 && p.percent < 100) ?? all.find((p) => p.percent < 100) ?? all[0];
      setBranch(started.branch);
      setState("ready");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => { if (user && number !== null) void load(number); }, [user, number, load]);

  if (loading || !user) return null;

  if (running && number !== null) {
    return (
      <Shell>
        <PracticeRun number={number} branch={running.branch} level={level} start={running}
                     onExit={() => { setRunning(null); void load(number); }} />
      </Shell>
    );
  }

  if (blitz && entry) {
    return (
      <Shell>
        <PracticeBlitz branches={entry.branches} onExit={() => setBlitz(false)}
                       onTrain={(b) => {
                         setBlitz(false);
                         const p = progress[b];
                         if (!p) return;
                         setBranch(b);
                         setLevel(1);
                         track("plan_number_opened", { number, from: "practice_blitz", branch: b });
                         setRunning(p);
                       }} />
      </Shell>
    );
  }

  const current = progress[branch];
  const title = number !== null ? NUMBER_TITLE[number] ?? `Задание ${number}` : "";
  return (
    <Shell>
      <div className="mx-auto max-w-xl">
        <div className="flex items-center gap-3">
          <Link href="/training" aria-label="Назад в тренировку"
                className="focus-ring grid h-11 w-11 place-items-center rounded-xl bg-card text-ink">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
          </Link>
          <span className="text-[15px] text-muted">Тренировка</span>
        </div>

        {number !== null && (
          <div className="mt-5">
            <p className="text-sm text-muted">Задание {number}</p>
            <h1 className="mt-1 font-display text-[28px] font-bold leading-tight text-ink">{title}</h1>
            <p className="mt-2 text-base text-muted">Решаем по шагам. Ошибся, покажем где.</p>
          </div>
        )}

        {state === "loading" && number !== null && <div className="mt-6"><Skeleton lines={3} label="Загружаем практику" /></div>}
        {(state === "closed" || number === null) && (
          <p className="mt-6 text-base text-muted">
            Для этого номера практики по шагам пока нет. <Link href="/training" className="text-sigtext underline">Выбрать другой</Link>
          </p>
        )}
        {state === "error" && (
          <div className="mt-6 space-y-3">
            <p className="text-base text-brick">Практика сейчас недоступна. Попробуй чуть позже.</p>
            <button type="button" onClick={() => number !== null && void load(number)}
                    className="focus-ring rounded-xl border border-hairline px-4 py-2.5 text-base text-ink">Ещё раз</button>
          </div>
        )}

        {state === "ready" && entry && current && (
          <>
            {number === 6 && (
              <button type="button" onClick={() => setBlitz(true)}
                      className="focus-ring mt-6 flex w-full items-center gap-3.5 rounded-2xl bg-indigo-soft p-4 text-left">
                <span className="min-w-0 flex-1">
                  <span className="block text-[17px] font-semibold text-ink">Не знаешь, с чего начать?</span>
                  <span className="mt-1 block text-[15px] text-muted">Быстрая проверка: 5 заданий</span>
                </span>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" className="shrink-0 text-ink"><path d="M9 6l6 6-6 6" /></svg>
              </button>
            )}
            {entry.branches.length > 0 && (
              <fieldset className="mt-6">
                <legend className="sr-only">Что тренируем</legend>
                <div className="space-y-3">
                  {entry.branches.map((b) => {
                    const p = progress[b.id];
                    const selected = b.id === branch;
                    return (
                      <label key={b.id}
                             className={`focus-within:ring-2 focus-within:ring-indigo flex cursor-pointer items-center gap-3.5 rounded-2xl border bg-card p-4 ${selected ? "border-indigo" : "border-hairline"}`}>
                        <input type="radio" name="branch" value={b.id} checked={selected} onChange={() => setBranch(b.id)} className="sr-only" />
                        <span className="min-w-0 flex-1">
                          <span className="block text-[17px] font-semibold text-ink">{b.title}</span>
                          <span className="mt-2 block h-1.5 rounded-full bg-hairline">
                            <span className="block h-1.5 rounded-full bg-indigo" style={{ width: `${p?.percent ?? 0}%` }} />
                          </span>
                          <span className="mt-1.5 block text-[13px] text-muted">{stepLabel(p)}</span>
                        </span>
                        <span aria-hidden="true" className={`grid h-6 w-6 shrink-0 place-items-center rounded-full border-2 ${selected ? "border-indigo bg-indigo" : "border-hairline"}`}>
                          {selected && <span className="h-2 w-2 rounded-full bg-onprimary" />}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>
            )}
            {entry.branches.length === 0 && (
              <div className="mt-6 rounded-2xl border border-hairline bg-card p-4">
                <div className="h-1.5 rounded-full bg-hairline"><div className="h-1.5 rounded-full bg-indigo" style={{ width: `${current.percent}%` }} /></div>
                <p className="mt-1.5 text-[13px] text-muted">{stepLabel(current)}</p>
              </div>
            )}

            <fieldset className="mt-6">
              <legend className="mb-2.5 text-sm text-muted">Сложность</legend>
              <div className="grid grid-cols-3 gap-2">
                {LEVELS.filter(([n]) => entry.levels.includes(n)).map(([n, name]) => (
                  <label key={n}
                         className={`focus-within:ring-2 focus-within:ring-indigo grid h-12 cursor-pointer place-items-center rounded-xl border text-[15px] font-semibold text-ink ${n === level ? "border-2 border-indigo bg-indigo-soft" : "border-hairline bg-card"}`}>
                    <input type="radio" name="level" value={n} checked={n === level} onChange={() => setLevel(n)} className="sr-only" />
                    {name}
                  </label>
                ))}
              </div>
            </fieldset>

            {/* на телефоне кнопка всегда над нижним меню: у №6 с проверкой и тремя ветками иначе она под ним */}
            <div className="sticky bottom-[calc(72px+env(safe-area-inset-bottom))] -mx-4 mt-8 space-y-1 bg-paper/95 px-4 pb-2 pt-3 backdrop-blur md:static md:mx-0 md:bg-transparent md:px-0 md:pt-0 md:backdrop-blur-none">
              <button type="button"
                      onClick={() => { track("plan_number_opened", { number, from: "practice", branch }); setRunning(current); }}
                      className="focus-ring h-14 w-full rounded-2xl bg-indigo text-[17px] font-bold text-onprimary">
                {current.percent > 0 || current.task ? "Продолжить" : "Начать"}
                {entry.branches.length > 0 ? `: ${entry.branches.find((b) => b.id === branch)?.title.toLowerCase()}` : ""}
              </button>
              <Link href={`/oge?number=${number}`}
                    className="focus-ring flex h-11 items-center justify-center text-[15px] text-muted hover:text-ink">
                Задания как на ОГЭ
              </Link>
            </div>
          </>
        )}
      </div>
    </Shell>
  );
}

function stepLabel(p: PracticeProgress | undefined): string {
  if (!p || p.stages.length === 0) return "Ещё не начинал";
  if (p.completed_stages === p.stages.length) return "Всё пройдено";
  if (p.percent === 0 && !p.task) return "Ещё не начинал";
  return `Шаг ${Math.min(p.current_stage, p.stages.length)} из ${p.stages.length}`;
}
