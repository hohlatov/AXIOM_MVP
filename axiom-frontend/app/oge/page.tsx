"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Icon } from "@/components/game/parts";
import { PracticeTabs } from "@/components/study/PracticeTabs";
import { OgeContextBlock } from "@/components/oge/OgeContextBlock";
import { OgePart2Card } from "@/components/oge/OgePart2Card";
import { OgeTaskCard } from "@/components/oge/OgeTaskCard";
import { OgeTaskWithSimilar } from "@/components/oge/OgeTaskWithSimilar";
import { OgeVariantReview } from "@/components/oge/OgeVariantReview";
import { Skeleton } from "@/components/Skeleton";
import { ShareButtons } from "@/components/ShareButtons";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import { sharePath } from "@/lib/share";
import { onAnswerShown } from "@/lib/part2Preload";
import { STANDALONE_NUMBERS, applyAnswer, closePoint, isPart2, type OgeAnswer, type OgeBlock, type OgeGrade, type OgeTask, type OgeVariant, type VariantHistory } from "@/lib/oge";

type Mode = "variant" | "numbers";

/**
 * «Практика → Варианты ОГЭ»: полный вариант 1–25 и тренировка по номерам на банке Валентины, в её раскладке (App.jsx:
 * слева режимы и номера, справа задание). Вариант, ответы и развёрнутые решения хранятся на сервере — его можно продолжить с другого устройства.
 */
// Невидимый: подключает редакторы части 2 заранее (гипотеза E2, lib/part2Preload.ts). Без SSR — как сама карточка №20.
const Part2Preload = dynamic(() => import("@/components/oge/editors/Part2Preload"), { ssr: false });

export default function OgePage() {
  const { user, loading } = useRequireAuth();
  const [mode, setMode] = useState<Mode>("variant");
  const [startNumber, setStartNumber] = useState<number | null>(null);
  useEffect(() => {   // /oge?number=9 — сразу тренировка нужного номера (ссылки из плана недели)
    const n = Number(new URLSearchParams(window.location.search).get("number"));
    if (Number.isInteger(n) && n >= 1 && n <= 25) {
      setStartNumber(n <= 5 ? BLOCK : n);
      setMode("numbers");
    }
  }, []);
  if (loading || !user) return null;
  return (
    <Shell>
      <PracticeTabs page="/oge" />
      <div className="studyPage">
        {mode === "variant" ? <VariantMode onMode={setMode} /> : <NumbersMode initial={startNumber ?? 9} onMode={setMode} />}
      </div>
    </Shell>
  );
}

/** Левая панель: «Вариант ОГЭ» / «Тренировка по номерам», под ними номера. */
function NumberPanel({ mode, onMode, label, children }: { mode: Mode; onMode: (m: Mode) => void; label: string; children: React.ReactNode }) {
  return (
    <aside className="numberPanel" aria-label={label}>
      <p className="panelTitle">Подготовка к ОГЭ</p>
      <div role="group" aria-label="Режим" className="studyModeTabs">
        {([["variant", "grid", "Вариант ОГЭ"], ["numbers", "target", "Тренировка по номерам"]] as const).map(([key, icon, title]) => (
          <button key={key} type="button" aria-pressed={mode === key} className={mode === key ? "active" : ""} onClick={() => onMode(key)}><Icon name={icon} size={18} />{title}</button>
        ))}
      </div>
      {children}
    </aside>
  );
}

// --- Вариант -----------------------------------------------------------------------------------------------------------

/** «Было → стало» с прошлым пробником (growth-features R2) — под итогом завершённого варианта. */
function Comparison({ variantId }: { variantId: string }) {
  const [h, setH] = useState<VariantHistory | null>(null);
  useEffect(() => { apiFetch<VariantHistory>("/api/v1/oge/variants/history").then(setH).catch(() => setH(null)); }, [variantId]);
  if (!h || h.delta === null || h.variants[0]?.id !== variantId) return null;
  const before = h.variants[0].points - h.delta;
  return (
    <div aria-label="Сравнение с прошлым пробником" className="mt-4 rounded-lg bg-paper px-4 py-3 text-sm text-ink">
      <p>
        Прошлый пробник: <span className="font-mono">{before}</span>, сейчас: <span className="font-mono">{h.variants[0].points}</span>
        {h.delta > 0 ? <span className="ml-1 font-mono text-teal">(+{h.delta})</span> : h.delta < 0 ? <span className="missText ml-1 font-mono text-brick">({h.delta})</span> : ", так же"}.
      </p>
      {h.gained.length > 0 && <p className="mt-1">Стали твоими: <span className="font-mono">{h.gained.map((n) => `№${n}`).join(", ")}</span>.</p>}
      {h.lost.length > 0 && <p className="mt-1 text-muted">Не сошлись в этот раз: <span className="font-mono">{h.lost.map((n) => `№${n}`).join(", ")}</span>. Их стоит повторить.</p>}
      {h.delta > 0 && before >= 0 && (
        <div className="mt-2">
          <p className="text-xs text-muted">Поделись ростом. В карточке только баллы, без имени и почты:</p>
          <div className="mt-1">
            <ShareButtons path={sharePath.mock(before, h.variants[0].points)} what="mock"
                          text={`Пробник ОГЭ по математике: ${before} → ${h.variants[0].points}`} />
          </div>
        </div>
      )}
    </div>
  );
}

function VariantMode({ onMode }: { onMode: (m: Mode) => void }) {
  const [variant, setVariant] = useState<OgeVariant | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [current, setCurrent] = useState(1);
  const [busy, setBusy] = useState(false);
  const [lastId, setLastId] = useState<string | null>(null);       // последний завершённый вариант — для разбора
  const [showLast, setShowLast] = useState(false);

  useEffect(() => {
    apiFetch<OgeVariant | null>("/api/v1/oge/variants/current")
      .then((v) => { setVariant(v); setState("ready"); })
      .catch(() => setState("error"));
  }, []);

  const noVariant = state === "ready" && !variant;
  useEffect(() => {   // итог не должен пропадать после перезагрузки: текущего варианта уже нет, разбор берём по истории
    if (!noVariant) return;
    apiFetch<VariantHistory>("/api/v1/oge/variants/history").then((h) => setLastId(h.variants[0]?.id ?? null)).catch(() => {});
  }, [noVariant]);

  // Задания 20–25 варианта: их редактор и сохранённые решения грузятся заранее (lib/part2Preload.ts, гипотеза E2)
  const part2Ids = variant && !variant.finished ? variant.tasks.filter((t) => isPart2(t.number)).map((t) => t.id).join(",") : "";
  const [warm, setWarm] = useState(false);

  async function start() {
    setBusy(true);
    try {
      const v = await apiFetch<OgeVariant>("/api/v1/oge/variants", { method: "POST" });
      track("oge_variant_started", { context: v.context.subtopic });
      setVariant(v);
      setCurrent(1);
    } catch {
      setState("error");
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    if (!variant) return;
    setBusy(true);
    try {
      const v = await apiFetch<OgeVariant>(`/api/v1/oge/variants/${variant.id}/finish`, { method: "POST" });
      track("oge_variant_finished", { solved: v.solved.length, total: v.total });
      setVariant(v);
    } finally {
      setBusy(false);
    }
  }

  if (state === "loading") return <Skeleton lines={4} label="Загружаем вариант" />;
  if (state === "error") return <p className="text-sm text-brick">Не получилось загрузить вариант. Обнови страницу через минуту.</p>;

  if (!variant) {
    return (
      <>
        <section className="examStart">
          <h1>Вариант ОГЭ</h1>
          <p>25 заданий, как на экзамене, максимум 31 балл. Решай в любом порядке, прогресс сохраняется. На экзамен дают 3 часа 55 минут.</p>
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button type="button" className="sb primary" onClick={start} disabled={busy}>Начать вариант</button>
            <button type="button" className="sb" onClick={() => onMode("numbers")}>Тренировка по номерам</button>
            {lastId && !showLast && <button type="button" className="sb" onClick={() => setShowLast(true)}>Разбор последнего варианта</button>}
          </div>
        </section>
        {lastId && showLast && <OgeVariantReview key={lastId} variantId={lastId} source="start_button" />}
      </>
    );
  }

  const solved = new Set(variant.solved);
  const numbers = variant.tasks.map((t) => t.number);
  const last = numbers[numbers.length - 1];
  const markSolved = (v: OgeVariant, n: number) => (v.solved.includes(n) ? v.solved : [...v.solved, n].sort((a, b) => a - b));
  const onAnswered = (n: number, r: OgeAnswer) => {
    if (part2Ids) onAnswerShown(part2Ids.split(","), () => setWarm(true));
    setVariant((v) => v && applyAnswer(v, n, r));
  };
  const onSolution = (n: number) => setVariant((v) => v && closePoint(v, n, "solution"));
  const onGraded = (n: number, r: OgeGrade) => {
    setVariant((v) => {
      if (!v) return v;
      const best = r.variant_score ?? null;   // считает сервер: после открытого образца балл не растёт
      return {
        ...v,
        part2: { ...v.part2, [String(n)]: best },
        points: r.variant_points ?? v.points,
        solved: best !== null && best >= r.max_score ? markSolved(v, n) : v.solved,
      };
    });
  };

  if (variant.finished) {
    return (
      <>
      <section className="examStart examResult" style={{ "--share": variant.points / Math.max(1, variant.max_points) } as React.CSSProperties}>
        <p className="panelTitle">Вариант завершён</p>
        <h1 className="examScore"><span className="font-mono">{variant.points}</span> из {variant.max_points}</h1>
        <p>баллов · решено полностью {variant.solved.length} из {variant.total}. Баллы за часть 2 предварительные.</p>
        <Comparison variantId={variant.id} />
        <div className="mt-4 flex flex-wrap gap-2.5">
          <button type="button" className="sb primary" onClick={start} disabled={busy}>Новый вариант</button>
          <button type="button" className="sb" onClick={() => onMode("numbers")}>Тренировка по номерам</button>
        </div>
      </section>
      <OgeVariantReview key={variant.id} variantId={variant.id} source="finish" />
      </>
    );
  }

  const task = variant.tasks.find((t) => t.number === current);
  return (
    <>
      <div className="examToolbar">
        <span>Вариант ОГЭ · решено {variant.solved.length} из {variant.total}</span>
        <div>
          <button type="button" className="gb" onClick={finish} disabled={busy}>Завершить</button>
          <button type="button" className="gb primary" onClick={start} disabled={busy}>Новый вариант</button>
        </div>
      </div>
      <div className="examShell">
      <NumberPanel mode="variant" onMode={onMode} label="Задания варианта">
        <NumberGrids numbers={numbers} current={current} done={solved} onPick={setCurrent} />
        <div className="variantProgressCard">
          <div className="variantProgressTop"><span>Прогресс варианта</span><b>{variant.solved.length} из {variant.total}</b></div>
          <div className="variantProgressBar" role="progressbar" aria-label="Решено заданий" aria-valuemin={0} aria-valuemax={variant.total} aria-valuenow={variant.solved.length}>
            <i style={{ width: `${(100 * variant.solved.length) / Math.max(1, variant.total)}%` }} />
          </div>
          <div className="variantLegend"><span>Решено</span><span>Текущее</span></div>
          <p className="mt-2">Баллы: <b>{variant.points} из {variant.max_points}</b></p>
        </div>
      </NumberPanel>
      <div className="examContent">
        {warm && <Part2Preload />}
        {current <= 5 ? (
          <>
            <BlockHeader />
            <OgeContextBlock context={variant.context} />
            {variant.tasks.filter((t) => t.number <= 5).map((t) => (
              <OgeTaskCard key={t.id} task={t} variantId={variant.id} solved={solved.has(t.number)} noPoint={variant.no_point[String(t.number)]}
                           onAnswered={(r) => onAnswered(t.number, r)} onSolution={() => onSolution(t.number)} />
            ))}
          </>
        ) : task && isPart2(task.number) ? (
          <OgePart2Card key={task.id} task={task} variantId={variant.id} best={variant.part2[String(task.number)]}
                        noPoint={variant.no_point[String(task.number)]} onSolution={() => onSolution(task.number)} onGraded={(r) => onGraded(task.number, r)} />
        ) : (
          task && <OgeTaskCard key={task.id} task={task} variantId={variant.id} solved={solved.has(task.number)} noPoint={variant.no_point[String(task.number)]}
                               onAnswered={(r) => onAnswered(task.number, r)} onSolution={() => onSolution(task.number)} />
        )}
        {current < last && (
          <button type="button" className="sb justify-self-start" onClick={() => { setCurrent(current <= 5 ? 6 : current + 1); window.scrollTo(0, 0); }}>
            Следующее задание →
          </button>
        )}
      </div>
      </div>
    </>
  );
}

function BlockHeader() {
  return (
    <header className="practicalBlockHeader">
      <span>Практико-ориентированный блок</span>
      <h1>Задания 1–5</h1>
      <p>У заданий одно общее условие. Прочитай его и решай по порядку.</p>
    </header>
  );
}

function NumberGrids({ numbers, current, done, onPick, label }: {
  numbers: number[]; current: number; done?: Set<number>; onPick: (n: number) => void; label?: (n: number) => string;
}) {
  const button = (n: number) => (
    <button key={n} type="button" onClick={() => onPick(n)} aria-current={n === current ? "step" : undefined}
            aria-label={`Задание ${label ? label(n) : n}${done?.has(n) ? ", решено" : ""}`}
            className={`${done?.has(n) ? "solved" : ""} ${n === current ? "active" : ""}`}>{label ? label(n) : n}</button>
  );
  return (
    <>
      <span className="skillsPartLabel">Часть 1</span><div className="numberGrid">{numbers.filter((n) => !isPart2(n)).map(button)}</div>
      <span className="skillsPartLabel">Часть 2</span><div className="numberGrid six">{numbers.filter(isPart2).map(button)}</div>
    </>
  );
}

// --- Тренировка по номерам -----------------------------------------------------------------------------------------------

const BLOCK = 0; // «задания 1–5» — один пункт: они решаются блоком с общим условием

function NumbersMode({ initial, onMode }: { initial: number; onMode: (m: Mode) => void }) {
  const [number, setNumber] = useState<number>(initial);
  const [tasks, setTasks] = useState<OgeTask[] | null>(null);
  const [blocks, setBlocks] = useState<OgeBlock[] | null>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (n: number) => {
    setError(null);
    setIndex(0);
    try {
      if (n === BLOCK) {
        setTasks(null);
        setBlocks(await apiFetch<OgeBlock[]>("/api/v1/oge/blocks"));
      } else {
        setBlocks(null);
        setTasks((await apiFetch<{ tasks: OgeTask[] }>(`/api/v1/oge/numbers/${n}`)).tasks);
      }
    } catch {
      setError("Не получилось загрузить задания. Проверь соединение.");
    }
  }, []);

  useEffect(() => { void load(number); }, [number, load]);

  const items = number === BLOCK ? blocks : tasks;
  const count = items?.length ?? 0;
  return (
    <div className="examShell">
      <NumberPanel mode="numbers" onMode={onMode} label="Номера заданий">
        <NumberGrids numbers={[BLOCK, ...STANDALONE_NUMBERS]} current={number} onPick={setNumber} label={(n) => (n === BLOCK ? "1–5" : String(n))} />
        <div className="trainingSummary">
          <span>Выбрано задание</span><b>№ {number === BLOCK ? "1–5" : number}</b>{count > 0 && <small>{index + 1} из {count} вариантов</small>}
        </div>
      </NumberPanel>
      <div className="examContent">
        {error && <p role="alert" className="errorBox">{error}</p>}
        {!items && !error && <Skeleton lines={4} label="Загружаем задания" />}
        {items && count > 0 && (
          <div className="reviewControls">
            <div><span>Тренировка по номерам</span><b>{number === BLOCK ? "Задания №1–5" : `Задание №${number}`}</b></div>
            <div>
              <button type="button" className="sb" disabled={index === 0} onClick={() => setIndex(index - 1)}>← Предыдущий</button>
              <span>вариант {index + 1} из {count}</span>
              <button type="button" className="sb primary" disabled={index >= count - 1} onClick={() => setIndex(index + 1)}>Следующий →</button>
            </div>
          </div>
        )}
        {number === BLOCK && blocks?.[index] && (
          <>
            <BlockHeader />
            <OgeContextBlock context={blocks[index].context} />
            {blocks[index].tasks.map((t) => <OgeTaskCard key={t.id} task={t} />)}
          </>
        )}
        {number !== BLOCK && tasks?.[index] && (isPart2(number)
          ? <OgePart2Card key={tasks[index].id} task={tasks[index]} />
          : <OgeTaskWithSimilar key={tasks[index].id} task={tasks[index]} />)}
      </div>
    </div>
  );
}
