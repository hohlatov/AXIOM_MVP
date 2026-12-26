"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { VariantHistory } from "@/lib/oge";

/** Пробник месяца (growth-features R2): напоминание, если месяц без варианта, иначе — рост с прошлого пробника. */
export function MockCard() {
  const [h, setH] = useState<VariantHistory | null>(null);
  useEffect(() => { apiFetch<VariantHistory>("/api/v1/oge/variants/history").then(setH).catch(() => setH(null)); }, []);
  if (!h) return null;
  const last = h.variants[0];
  return (
    <Link href="/oge" aria-label="Пробник месяца"
          className="focus-ring mt-3 flex items-center justify-between gap-4 rounded-card border border-hairline bg-card px-5 py-4 hover:bg-paper">
      <span>
        <span className="block text-sm font-semibold text-ink">
          {h.mock_due ? "Пора на пробник месяца" : "Последний пробник"}
        </span>
        <span className="block text-sm text-muted">
          {h.mock_due
            ? "Полный вариант ОГЭ раз в месяц покажет, как вырос результат и что стало твоим."
            : h.delta !== null
              ? `${last.points - h.delta} → ${last.points} баллов${h.gained.length ? ` · стали твоими: ${h.gained.map((n) => `№${n}`).join(", ")}` : ""}`
              : `${last.points} баллов. Следующий пробник покажет рост`}
        </span>
      </span>
      {!h.mock_due && h.delta !== null && (
        <span className={`font-mono text-sm ${h.delta > 0 ? "text-teal" : h.delta < 0 ? "missText text-brick" : "text-muted"}`}>
          {h.delta > 0 ? `+${h.delta}` : h.delta}
        </span>
      )}
    </Link>
  );
}
