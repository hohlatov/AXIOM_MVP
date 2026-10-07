"use client";

import { MathText } from "@/components/MathText";

/**
 * Подсказка о типовой ошибке: ответ ученика совпал с известным неверным ответом
 * из базы знаний, поэтому мы знаем, что именно пошло не так (без LLM).
 * Ничего не показывает, если ошибка не опознана — гадать мы не хотим.
 */
export function ErrorHint({
  title,
  hint,
  className = "",
}: {
  title?: string | null;
  hint?: string | null;
  className?: string;
}) {
  if (!title && !hint) return null;
  return (
    <div role="note" className={`rounded-lg border border-amber/30 bg-amber-soft px-3 py-2 text-sm text-ink ${className}`}>
      {title && (
        <p className="font-medium">
          Типичная ошибка: <MathText text={title} />
        </p>
      )}
      {hint && (
        <p className={`leading-relaxed ${title ? "mt-1" : ""}`}>
          <MathText text={hint} />
        </p>
      )}
    </div>
  );
}
