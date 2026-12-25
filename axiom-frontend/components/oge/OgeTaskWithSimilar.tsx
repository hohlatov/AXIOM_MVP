"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { OgeTaskCard } from "@/components/oge/OgeTaskCard";
import { Skeleton } from "@/components/Skeleton";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { hasSimilar, type OgeTask } from "@/lib/oge";

/**
 * Задание ОГЭ, у которого после ошибки предлагаем похожее (тот же номер, сначала та же подтема), а не повтор того же.
 * review — перерешивание после варианта: правильный ответ ученик уже видел, поэтому похожее открываем сразу.
 * Похожее не загрузилось — остаётся то же задание с «Ещё раз».
 */
export function OgeTaskWithSimilar({ task, review }: { task: OgeTask; review?: "wrong" | "skipped" }) {
  const possible = hasSimilar(task);
  const startWithSimilar = !!review && possible;
  const [similar, setSimilar] = useState<{ task: OgeTask; round: number } | null>(null);   // round — новая карточка на каждую загрузку
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [starting, setStarting] = useState(startWithSimilar);   // только первая загрузка: повтор после сбоя карточку не стирает
  const request = useRef(0);                     // номер последнего запроса: ответ устаревшего не подменит задание
  const top = useRef<HTMLDivElement>(null);

  // Всегда от исходного задания: иначе похожим к похожему могло бы прийти оно само
  const load = useCallback(async () => {
    const id = ++request.current;
    setBusy(true);
    setFailed(false);
    const next = await apiFetch<OgeTask | null>(`/api/v1/oge/tasks/${task.id}/similar`).catch(() => null);
    if (id !== request.current) return false;
    setStarting(false);
    setBusy(false);
    setFailed(!next);
    if (!next) return false;
    track("oge_similar_opened", { task_id: task.id, oge_number: task.number, source: review ? "oge_variant" : "oge_training" });
    setSimilar({ task: next, round: id });
    return true;
  }, [task.id, task.number, review]);

  useEffect(() => {
    const counter = request;
    if (startWithSimilar) void load();
    return () => { counter.current++; };
  }, [startWithSimilar, load]);

  function show() {   // карточка сменилась под нажатой кнопкой: возвращаем к её началу и экран, и фокус
    requestAnimationFrame(() => {
      top.current?.scrollIntoView({ block: "start" });
      top.current?.focus({ preventScroll: true });
    });
  }

  async function open() {
    if (!busy && await load()) show();
  }

  function back() {
    request.current++;
    setBusy(false);
    setFailed(false);
    setSimilar(null);
    show();
  }

  if (starting) return <Skeleton lines={4} label="Подбираем похожее задание" />;

  const offer = possible ? { open: () => void open(), busy, failed } : undefined;
  const note = !review ? "Похожее задание"
    : review === "skipped" ? `Похожее на пропущенное задание №${task.number}` : `Похожее на твою ошибку в №${task.number}`;
  return (
    <div ref={top} tabIndex={-1} className="min-w-0 scroll-mt-20 outline-none">
      {similar && (
        <div className="grid grid-cols-1 gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-ink">{note}</p>
            {!review && <button type="button" className="sb" onClick={back}>← К исходному</button>}
          </div>
          <OgeTaskCard key={similar.round} task={similar.task} source="oge_similar" similar={offer} />
        </div>
      )}
      {/* исходное только скрываем: после возврата его результат и решение на месте, решить его по памяти нельзя */}
      <div hidden={!!similar}>
        {startWithSimilar && !similar && <p role="status" className="mb-3 text-sm text-muted">Похожее задание не загрузилось. Реши пока это.</p>}
        <OgeTaskCard task={task} similar={offer} />
      </div>
    </div>
  );
}
