"use client";

import { useEffect, useRef, useState } from "react";
import { Info } from "@/components/Info";
import { insertAtCursor, needsIntervalKeys, SYMBOLS } from "@/lib/answerKeys";

export { needsIntervalKeys };

/**
 * Над полем ответа: справа — кнопка «Знаки» с выпадающим списком (∞, ∪, скобки…); у заданий на промежутки слева —
 * пример записи. Выбранный знак встаёт туда, где курсор. Проверка принимает и «U», «беск», и запись неравенствами.
 */
export function AnswerKeys({ question, ogeNumber, answerType, inputId, value, onChange, example }: {
  question: string; ogeNumber?: number | null; answerType?: string | null; inputId: string; value: string;
  onChange: (v: string) => void; example?: string | null;
}) {
  const interval = needsIntervalKeys(question, ogeNumber, answerType);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const menuId = `${inputId}-symbols`;

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent | TouchEvent) {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") { setOpen(false); document.getElementById(inputId)?.focus(); }
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("touchstart", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("touchstart", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, inputId]);

  function insert(token: string) {
    const el = document.getElementById(inputId) as HTMLInputElement | null;
    const start = el?.selectionStart ?? value.length;
    const end = el?.selectionEnd ?? start;
    const next = insertAtCursor(value, start, end, token);
    onChange(next.value);
    setOpen(false);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(next.caret, next.caret);
    });
  }

  return (
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
        {interval && (
          <>
            {example ?? <>Пример: <span className="font-mono text-ink">(−∞; 3) ∪ [5; +∞)</span></>}
            <Info label="Как записать промежуток">
              Круглая скобка ( ): число не входит. Квадратная [ ]: входит. У бесконечности скобка всегда круглая.
              Можно записать и так: x &lt; 3 или x ≥ 5.
            </Info>
          </>
        )}
      </p>
      <div ref={box} className="relative ml-auto">
        <button type="button" aria-haspopup="true" aria-expanded={open} aria-controls={menuId}
                onMouseDown={(e) => e.preventDefault()} onClick={() => setOpen((o) => !o)}
                className="focus-ring flex h-10 items-center gap-1.5 rounded-lg border border-hairline bg-paper px-3 text-sm text-ink hover:bg-raised">
          <span className="font-mono text-base" aria-hidden="true">∞</span> Знаки
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"
               className={`transition-transform ${open ? "rotate-180" : ""}`}><path d="M6 9l6 6 6-6" /></svg>
        </button>
        {open && (
          <div id={menuId} role="group" aria-label="Знаки для ответа"
               className="absolute right-0 z-20 mt-1.5 grid w-56 grid-cols-4 gap-1.5 rounded-xl border border-hairline bg-card p-2 shadow-lg">
            {SYMBOLS.map((k) => (
              <button key={k.show} type="button" aria-label={k.label} title={k.label}
                      onMouseDown={(e) => e.preventDefault()} onClick={() => insert(k.insert)}
                      className="focus-ring grid h-11 place-items-center rounded-lg border border-hairline bg-paper font-mono text-base text-ink hover:bg-raised">
                {k.show}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
