"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { PracticeBlitz } from "@/components/practice/PracticeBlitz";
import { PracticeRun } from "@/components/practice/PracticeRun";
import { PracticeTabs } from "@/components/study/PracticeTabs";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import type { PracticeCatalogue } from "@/lib/practice";

const range = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => from + i);
const PLACE_KEY = "axiom:practice:place";      // последний номер и ветка каждого номера на этом устройстве
type Place = { number?: number; branches?: Record<string, string> };

function readPlace(): Place {
  try { return JSON.parse(localStorage.getItem(PLACE_KEY) ?? "{}") as Place; } catch { return {}; }
}

/**
 * «Практика → Тренажёр навыков» — экран Валентины (SkillsPage.jsx): слева номера ОГЭ, справа ветки номера, «Твой путь» и
 * задание. /practice?number=8 открывает нужный номер (ссылки из плана недели и профиля).
 */
export default function PracticePage() {
  const { user, loading } = useRequireAuth();
  const [catalogue, setCatalogue] = useState<PracticeCatalogue | null>(null);
  const [state, setState] = useState<"loading" | "closed" | "error">("loading");
  const [place, setPlace] = useState<Place>({});
  const [blitz, setBlitz] = useState(false);

  const load = useCallback(() => {
    setState("loading");
    apiFetch<PracticeCatalogue>("/api/v1/practice/catalogue").then(setCatalogue)
      .catch((e) => setState(e instanceof ApiError && e.status === 404 ? "closed" : "error"));
  }, []);
  useEffect(() => {
    if (!user) return;
    const asked = Number(new URLSearchParams(window.location.search).get("number"));
    setPlace({ ...readPlace(), ...(Number.isInteger(asked) && asked > 0 ? { number: asked } : {}) });
    load();
  }, [user, load]);

  function choose(number: number, branch?: string) {
    const next = { number, branches: { ...place.branches, ...(branch ? { [number]: branch } : {}) } };
    setPlace(next);
    setBlitz(false);
    try { localStorage.setItem(PLACE_KEY, JSON.stringify(next)); } catch { /* приватный режим */ }
    track("plan_number_opened", { number, from: "practice", ...(branch ? { branch } : {}) });
  }

  if (loading || !user) return null;
  const numbers = catalogue?.numbers ?? [];
  const entry = numbers.find((n) => n.number === place.number) ?? numbers.find((n) => n.number === 6) ?? numbers[0];
  const saved = entry && place.branches?.[entry.number];
  const branch = entry?.branches.find((b) => b.id === saved)?.id ?? entry?.branches[0]?.id ?? "";
  const open = new Set(numbers.map((n) => n.number));

  const button = (n: number) => (
    <button key={n} type="button" disabled={!open.has(n)} aria-label={`Номер ${n}`} aria-pressed={n === entry?.number}
            className={n === entry?.number ? "active" : ""} onClick={() => choose(n)}>{n}</button>
  );
  return (
    <Shell>
      <PracticeTabs page="/practice" />
      <div className="studyPage adaptiveSkillsPage">
        <header className="adaptiveSkillsHero"><div><h1>Отработка навыков</h1><p>Выбери номер для тренировки.</p></div></header>
        {!catalogue && state === "loading" && <Skeleton lines={4} label="Загружаем практику" />}
        {state === "closed" && (
          <p className="numberPracticeCard">Тренажёр сейчас закрыт. Можно решать <Link href="/oge?number=6">задания ОГЭ по номерам</Link> или <Link href="/skills">задачи по темам</Link>.</p>
        )}
        {state === "error" && (
          <div className="numberPracticeCard"><p role="alert">Практика сейчас недоступна. Попробуй чуть позже.</p><button type="button" className="sb" onClick={load}>Ещё раз</button></div>
        )}
        {entry && (
          <div className="adaptiveSkillsShell">
            <aside className="ogeSkillsSidebar" aria-label="Номера ОГЭ">
              <span className="skillsPartLabel">Часть 1</span><div className="skillsNumberGrid">{range(1, 19).map(button)}</div>
              <span className="skillsPartLabel">Часть 2</span><div className="skillsNumberGrid second">{range(20, 25).map(button)}</div>
              <div className="studyLinks">
                {entry.number === 6 && <button type="button" className="sb" onClick={() => setBlitz(true)}>С чего начать? Быстрая проверка</button>}
                <Link href="/mistakes" className="sb">Мои ошибки</Link>
                <Link href="/skills" className="sb">Темы и теория</Link>
              </div>
            </aside>
            <div className="adaptiveSkillsContent">
              {blitz ? (
                <PracticeBlitz branches={entry.branches} onExit={() => setBlitz(false)} onTrain={(b) => choose(6, b)} />
              ) : (
                <>
                  {entry.branches.length > 0 && (
                    <div className="practiceDifficulty practiceBranches" role="group" aria-label={`Тема подготовки №${entry.number}`}>
                      {entry.branches.map((b) => <button key={b.id} type="button" aria-pressed={b.id === branch} onClick={() => choose(entry.number, b.id)}>{b.title}</button>)}
                    </div>
                  )}
                  <PracticeRun key={`${entry.number}:${branch}`} number={entry.number} branch={branch} />
                </>
              )}
            </div>
          </div>
        )}
      </div>
    </Shell>
  );
}
