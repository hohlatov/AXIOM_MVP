"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { Daily } from "@/lib/daily";

/** Карточка «Пятиминутки» на пути: сколько из 5 решено сегодня и серия дней. */
export function DailyCard() {
  const [daily, setDaily] = useState<Daily | null>(null);
  useEffect(() => {
    apiFetch<Daily>("/api/v1/daily").then(setDaily).catch(() => setDaily(null));
  }, []);
  if (!daily) return null;
  return (
    <Link href="/daily" aria-label="Пятиминутка"
      className="focus-ring mt-3 flex items-center justify-between gap-4 rounded-card border border-hairline bg-card px-5 py-4 hover:bg-paper">
      <span>
        <span className="block text-sm font-semibold text-ink">
          {daily.completed ? "Пятиминутка на сегодня решена" : daily.done ? "Продолжить пятиминутку" : "Пятиминутка на сегодня"}
        </span>
        <span className="block text-sm text-muted">
          {daily.completed ? "Завтра будет новый набор" : "5 заданий: похожие на ошибки, повторение и слабые места"}
          {daily.streak > 0 && <> · серия <span className="font-mono text-ink">{daily.streak}</span></>}
        </span>
      </span>
      <span className="font-mono text-sm text-sigtext">{daily.done}/{daily.tasks.length}</span>
    </Link>
  );
}
