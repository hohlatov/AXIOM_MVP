"use client";

import { Info } from "@/components/Info";
import { needsIntervalKeys } from "@/lib/answerKeys";

export { needsIntervalKeys };

const KEYS: { show: string; insert: string; label: string }[] = [
  { show: "−∞", insert: "-∞", label: "минус бесконечность" },
  { show: "+∞", insert: "+∞", label: "плюс бесконечность" },
  { show: "∪", insert: " ∪ ", label: "объединение" },
  { show: ";", insert: "; ", label: "точка с запятой" },
  { show: "(", insert: "(", label: "круглая скобка открывается" },
  { show: ")", insert: ")", label: "круглая скобка закрывается" },
  { show: "[", insert: "[", label: "квадратная скобка открывается" },
  { show: "]", insert: "]", label: "квадратная скобка закрывается" },
];

/**
 * Пример записи ответа-промежутка и кнопки знаков, которых нет на клавиатуре (∞, ∪). Кнопка вставляет знак туда,
 * где стоит курсор, и не забирает фокус у поля ответа. Проверка принимает и «U», «беск», и запись неравенствами.
 */
export function AnswerKeys({ question, ogeNumber, inputId, value, onChange, example }: {
  question: string; ogeNumber?: number | null; inputId: string; value: string; onChange: (v: string) => void; example?: string | null;
}) {
  if (!needsIntervalKeys(question, ogeNumber)) return null;

  function insert(token: string) {
    const el = document.getElementById(inputId) as HTMLInputElement | null;
    const start = el?.selectionStart ?? value.length;
    const end = el?.selectionEnd ?? start;
    onChange(value.slice(0, start) + token + value.slice(end));
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(start + token.length, start + token.length);
    });
  }

  return (
    <div className="mb-2">
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
        {example ?? <>Пример: <span className="font-mono text-ink">(−∞; 3) ∪ [5; +∞)</span></>}
        <Info label="Как записать промежуток">
          Круглая скобка ( ): число не входит. Квадратная [ ]: входит. У бесконечности скобка всегда круглая.
          Можно записать и так: x &lt; 3 или x ≥ 5.
        </Info>
      </p>
      <div className="mt-1.5 flex flex-wrap gap-1.5" aria-label="Знаки для ответа">
        {KEYS.map((k) => (
          <button key={k.show} type="button" aria-label={k.label} title={k.label}
                  onMouseDown={(e) => e.preventDefault()} onClick={() => insert(k.insert)}
                  className="focus-ring grid h-10 min-w-10 place-items-center rounded-lg border border-hairline bg-paper px-2 font-mono text-base text-ink hover:bg-raised">
            {k.show}
          </button>
        ))}
      </div>
    </div>
  );
}
