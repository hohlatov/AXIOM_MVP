import type { ReactNode } from "react";

/**
 * Пояснение под «?»: на экране только то, что нужно для следующего шага; подробности — по нажатию
 * (docs/product/student-journeys.md, «детям — меньше читать»). <details> работает без скриптов и с клавиатуры.
 */
export function Info({ label = "Подробнее", children }: { label?: string; children: ReactNode }) {
  return (
    <details className="group inline-block align-middle">
      <summary aria-label={label} title={label}
               className="focus-ring grid h-6 w-6 cursor-pointer list-none place-items-center rounded-full border border-hairline text-xs font-semibold text-muted hover:text-ink [&::-webkit-details-marker]:hidden">
        ?
      </summary>
      <div className="mt-2 max-w-sm rounded-lg bg-paper px-3 py-2 text-sm leading-relaxed text-ink">{children}</div>
    </details>
  );
}
