"use client";

import { ReactNode, useEffect, useState } from "react";

// Полные строки классов (Tailwind находит их в исходнике только целиком): xl — от 1280 px, 2xl — от 1536 px.
const GRID = {
  xl: "xl:grid xl:grid-cols-[minmax(0,1fr)_320px] xl:items-start xl:gap-8 2xl:grid-cols-[minmax(0,1fr)_360px]",
  "2xl": "2xl:grid 2xl:grid-cols-[minmax(0,1fr)_340px] 2xl:items-start 2xl:gap-8",
};
const ASIDE = {
  xl: "xl:sticky xl:top-10 xl:mt-0 xl:max-h-[calc(100vh-5rem)] xl:overflow-y-auto xl:pb-2",
  "2xl": "2xl:sticky 2xl:top-10 2xl:mt-0 2xl:max-h-[calc(100vh-5rem)] 2xl:overflow-y-auto 2xl:pb-2",
};
// Свёрнутая панель: на широком экране — вкладка у правого края, на узком — кнопка под содержимым.
const TAB = {
  xl: "xl:fixed xl:right-0 xl:top-32 xl:z-30 xl:mt-0 xl:rounded-l-lg xl:rounded-r-none xl:border-r-0 xl:px-2 xl:py-3 xl:[writing-mode:vertical-rl]",
  "2xl": "2xl:fixed 2xl:right-0 2xl:top-32 2xl:z-30 2xl:mt-0 2xl:rounded-l-lg 2xl:rounded-r-none 2xl:border-r-0 2xl:px-2 2xl:py-3 2xl:[writing-mode:vertical-rl]",
};
const OPEN_KEY = "axiom_rail_open";

/**
 * Раскладка «рабочая зона + правая панель» (концепция B «Пульт»): на широком экране справа закреплена панель
 * с контекстом экрана — прогноз, ритм, подсказки, теория; на узком она складывается под основной контент.
 * from="2xl" — для экранов, где слева уже есть своя колонка (сетка номеров): третья колонка влезает от 1536 px.
 * Панель можно скрыть вбок («Скрыть панель») — рабочая зона займёт всю ширину; вернуть — вкладкой «Панель» у края.
 * Выбор общий для всех экранов и запоминается в браузере.
 */
export function WithRail({ children, rail, label, mainClassName = "", from = "xl" }: {
  children: ReactNode;
  rail?: ReactNode;
  label: string;
  mainClassName?: string;
  from?: "xl" | "2xl";
}) {
  const [open, setOpen] = useState(true);

  useEffect(() => {
    try {
      if (localStorage.getItem(OPEN_KEY) === "0") setOpen(false);
    } catch {
      // приватный режим или запрет хранилища — панель просто открыта
    }
  }, []);

  function toggle(next: boolean) {
    setOpen(next);
    try { localStorage.setItem(OPEN_KEY, next ? "1" : "0"); } catch { /* не запомним — не страшно */ }
  }

  if (!rail) return <div className={mainClassName}>{children}</div>;
  if (!open) {
    return (
      <div className={mainClassName}>
        {children}
        <button type="button" onClick={() => toggle(true)} aria-label={`Показать панель «${label}»`}
                className={`focus-ring mt-6 rounded-lg border border-hairline bg-card px-3 py-2 text-xs font-medium text-sigtext shadow-sm hover:bg-paper ${TAB[from]}`}>
          ◂ Панель
        </button>
      </div>
    );
  }
  return (
    <div className={GRID[from]}>
      <div className={`min-w-0 ${mainClassName}`}>{children}</div>
      <aside aria-label={label} className={`mt-8 space-y-4 ${ASIDE[from]}`}>
        <div className="flex justify-end">
          <button type="button" onClick={() => toggle(false)} aria-label={`Скрыть панель «${label}»`}
                  className="focus-ring rounded text-xs text-muted hover:text-ink">
            Скрыть панель ▸
          </button>
        </div>
        {rail}
      </aside>
    </div>
  );
}

/** Карточка панели: заголовок мелким шрифтом и содержимое. */
export function RailCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-card border border-hairline bg-card p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
      <div className="mt-2">{children}</div>
    </section>
  );
}
