"use client";

import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Button } from "@/components/ui";
import { OgeContextBlock } from "@/components/oge/OgeContextBlock";
import { OgePart2Card } from "@/components/oge/OgePart2Card";
import { OgeTaskCard } from "@/components/oge/OgeTaskCard";
import { OgeForecastCard } from "@/components/OgeForecastCard";
import { Skeleton } from "@/components/Skeleton";
import { RailCard, WithRail } from "@/components/WithRail";
import { ShareButtons } from "@/components/ShareButtons";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import { sharePath } from "@/lib/share";
import { STANDALONE_NUMBERS, isPart2, type OgeBlock, type OgeGrade, type OgeTask, type OgeVariant, type VariantHistory } from "@/lib/oge";

type Mode = "variant" | "numbers";

/**
 * «Варианты ОГЭ» (docs/architecture/valentina-ui-migration.md, фазы 1–2): полный вариант 1–25 и тренировка по номерам
 * на банке Валентины. Вариант, ответы и развёрнутые решения хранятся на сервере — его можно продолжить с другого устройства.
 */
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
      <div className="max-w-5xl 2xl:max-w-none">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Варианты ОГЭ</h1>
        <p className="mt-1 text-sm text-muted">
          Задания 1–25 в формате ОГЭ: часть 1 с кратким ответом и часть 2 с развёрнутым решением.
        </p>
        <div role="tablist" aria-label="Режим" className="mt-5 inline-flex gap-1 rounded-lg border border-hairline bg-card p-1">
          {([["variant", "Вариант"], ["numbers", "По номерам"]] as const).map(([key, label]) => (
            <button
              key={key}
              role="tab"
              aria-selected={mode === key}
              onClick={() => setMode(key)}
              className={`focus-ring rounded-md px-4 py-1.5 text-sm font-medium ${mode === key ? "bg-indigo text-onprimary" : "text-muted hover:text-ink"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="mt-6">
          <WithRail from="2xl" label="Прогноз и устройство экзамена" rail={
            <>
              <OgeForecastCard compact />
              <RailCard title="Как устроен ОГЭ">
                <ul className="space-y-1.5 text-sm text-ink">
                  <li><span className="font-mono">1–5</span> — блок с общим условием (практическая задача)</li>
                  <li><span className="font-mono">6–19</span> — краткий ответ, по 1 баллу</li>
                  <li><span className="font-mono">20–25</span> — развёрнутое решение, до 2 баллов</li>
                  <li>Максимум — <span className="font-mono">31</span> балл, время — 3 ч 55 мин</li>
                </ul>
              </RailCard>
            </>
          }>
            {mode === "variant" ? <VariantMode /> : <NumbersMode initial={startNumber ?? 9} />}
          </WithRail>
        </div>
      </div>
    </Shell>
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
        Прошлый пробник — <span className="font-mono">{before}</span>, сейчас — <span className="font-mono">{h.variants[0].points}</span>
        {h.delta > 0 ? <span className="ml-1 font-mono text-teal">(+{h.delta})</span> : h.delta < 0 ? <span className="ml-1 font-mono text-brick">({h.delta})</span> : " — так же"}.
      </p>
      {h.gained.length > 0 && <p className="mt-1">Стали твоими: <span className="font-mono">{h.gained.map((n) => `№${n}`).join(", ")}</span>.</p>}
      {h.lost.length > 0 && <p className="mt-1 text-muted">Не сошлись в этот раз: <span className="font-mono">{h.lost.map((n) => `№${n}`).join(", ")}</span> — их стоит повторить.</p>}
      {h.delta > 0 && before >= 0 && (
        <div className="mt-2">
          <p className="text-xs text-muted">Поделись ростом — в карточке только баллы, без имени и почты:</p>
          <div className="mt-1">
            <ShareButtons path={sharePath.mock(before, h.variants[0].points)} what="mock"
                          text={`Пробник ОГЭ по математике: ${before} → ${h.variants[0].points}`} />
          </div>
        </div>
      )}
    </div>
  );
}

function VariantMode() {
  const [variant, setVariant] = useState<OgeVariant | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [current, setCurrent] = useState(1);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<OgeVariant | null>("/api/v1/oge/variants/current")
      .then((v) => { setVariant(v); setState("ready"); })
      .catch(() => setState("error"));
  }, []);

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
      <section className="max-w-xl rounded-card border border-hairline bg-card p-6">
        <p className="font-display text-lg font-semibold text-ink">Вариант ОГЭ</p>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          25 заданий как на экзамене: блок 1–5 с общим условием, задания 6–19 с кратким ответом (по 1 баллу) и 20–25
          с развёрнутым решением (до 2 баллов). Решай в любом порядке, прогресс сохраняется. Максимум — 31 балл.
        </p>
        <Button className="mt-5" onClick={start} disabled={busy}>Начать вариант</Button>
      </section>
    );
  }

  const solved = new Set(variant.solved);
  const numbers = variant.tasks.map((t) => t.number);
  const last = numbers[numbers.length - 1];
  const markSolved = (v: OgeVariant, n: number) => (v.solved.includes(n) ? v.solved : [...v.solved, n].sort((a, b) => a - b));
  const onAnswered = (n: number, ok: boolean) => {
    setVariant((v) => (v && ok && !v.solved.includes(n) ? { ...v, solved: markSolved(v, n), points: v.points + 1 } : v));
  };
  const onGraded = (n: number, r: OgeGrade) => {
    setVariant((v) => {
      if (!v) return v;
      const prev = v.part2[String(n)];
      const bestScore = r.score === null ? (prev ?? null) : Math.max(prev ?? 0, r.score);
      return {
        ...v,
        part2: { ...v.part2, [String(n)]: bestScore },
        points: r.variant_points ?? v.points,
        solved: r.score !== null && r.score >= r.max_score ? markSolved(v, n) : v.solved,
      };
    });
  };

  if (variant.finished) {
    return (
      <section className="max-w-xl rounded-card border border-hairline bg-card p-6">
        <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Вариант завершён</p>
        <p className="mt-2 font-display text-3xl font-semibold text-ink">
          <span className="font-mono">{variant.points}</span> из {variant.max_points}
        </p>
        <p className="mt-1 text-sm text-muted">
          баллов · решено полностью {variant.solved.length} из {variant.total}. Баллы за часть 2 предварительные.
        </p>
        <Comparison variantId={variant.id} />
        <Button className="mt-5" onClick={start} disabled={busy}>Новый вариант</Button>
      </section>
    );
  }

  const task = variant.tasks.find((t) => t.number === current);
  return (
    <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
      <aside aria-label="Задания варианта" className="lg:sticky lg:top-6 lg:self-start">
        <div className="flex items-baseline justify-between">
          <p className="text-xs text-muted">Баллы</p>
          <p className="font-mono text-sm text-ink">{variant.points} из {variant.max_points}</p>
        </div>
        <div className="mt-2 h-1.5 rounded-full bg-hairline" role="progressbar" aria-label="Баллы за вариант" aria-valuemin={0} aria-valuemax={variant.max_points} aria-valuenow={variant.points}>
          <div className="h-full rounded-full bg-sigtext" style={{ width: `${(100 * variant.points) / Math.max(1, variant.max_points)}%` }} />
        </div>
        <NumberGrid numbers={numbers} current={current} done={solved} onPick={setCurrent} />
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="secondary" onClick={finish} disabled={busy}>Завершить</Button>
          <Button variant="secondary" onClick={start} disabled={busy}>Новый вариант</Button>
        </div>
      </aside>
      <div className="min-w-0 space-y-4">
        {current <= 5 ? (
          <>
            <OgeContextBlock context={variant.context} />
            {variant.tasks.filter((t) => t.number <= 5).map((t) => (
              <OgeTaskCard key={t.id} task={t} variantId={variant.id} solved={solved.has(t.number)} onAnswered={(r) => onAnswered(t.number, r.is_correct)} />
            ))}
          </>
        ) : task && isPart2(task.number) ? (
          <OgePart2Card key={task.id} task={task} variantId={variant.id} best={variant.part2[String(task.number)]} onGraded={(r) => onGraded(task.number, r)} />
        ) : (
          task && <OgeTaskCard key={task.id} task={task} variantId={variant.id} solved={solved.has(task.number)} onAnswered={(r) => onAnswered(task.number, r.is_correct)} />
        )}
        {current < last && (
          <Button variant="secondary" onClick={() => setCurrent(current <= 5 ? 6 : current + 1)}>
            Следующее задание →
          </Button>
        )}
      </div>
    </div>
  );
}

function NumberGrid({ numbers, current, done, onPick, label }: {
  numbers: number[]; current: number; done?: Set<number>; onPick: (n: number) => void; label?: (n: number) => string;
}) {
  return (
    <div className="mt-4 grid grid-cols-7 gap-1.5 lg:grid-cols-5">
      {numbers.map((n) => {
        const active = n === current || (current <= 5 && n <= 5 && !label);
        return (
          <button
            key={n}
            onClick={() => onPick(n)}
            aria-current={n === current ? "step" : undefined}
            aria-label={`Задание ${n}${done?.has(n) ? ", решено" : ""}`}
            className={`focus-ring grid h-10 place-items-center rounded-lg border font-mono text-sm ${
              active ? "border-indigo bg-indigo text-onprimary"
                : done?.has(n) ? "border-sigtext/40 bg-indigo-soft text-sigtext"
                : "border-hairline text-ink hover:bg-raised"
            }`}
          >
            {label ? label(n) : n}
          </button>
        );
      })}
    </div>
  );
}

// --- Тренировка по номерам -----------------------------------------------------------------------------------------------

const BLOCK = 0; // «задания 1–5» — один пункт: они решаются блоком с общим условием

function NumbersMode({ initial }: { initial: number }) {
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
    <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
      <aside aria-label="Номера заданий" className="lg:sticky lg:top-6 lg:self-start">
        <p className="text-xs text-muted">Выбери номер</p>
        <NumberGrid numbers={[BLOCK, ...STANDALONE_NUMBERS]} current={number} onPick={setNumber} label={(n) => (n === BLOCK ? "1–5" : String(n))} />
      </aside>
      <div className="min-w-0 space-y-4">
        {error && <p className="text-sm text-brick">{error}</p>}
        {!items && !error && <Skeleton lines={4} label="Загружаем задания" />}
        {items && count > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted">
              {number === BLOCK ? "Блок" : `Задание ${number} · вариант`} <span className="font-mono text-ink">{index + 1}</span> из {count}
            </p>
            <div className="flex gap-2">
              <Button variant="secondary" disabled={index === 0} onClick={() => setIndex(index - 1)}>← Назад</Button>
              <Button variant="secondary" disabled={index >= count - 1} onClick={() => setIndex(index + 1)}>Дальше →</Button>
            </div>
          </div>
        )}
        {number === BLOCK && blocks?.[index] && (
          <>
            <OgeContextBlock context={blocks[index].context} />
            {blocks[index].tasks.map((t) => <OgeTaskCard key={t.id} task={t} />)}
          </>
        )}
        {number !== BLOCK && tasks?.[index] && (isPart2(number)
          ? <OgePart2Card key={tasks[index].id} task={tasks[index]} />
          : <OgeTaskCard key={tasks[index].id} task={tasks[index]} />)}
      </div>
    </div>
  );
}
