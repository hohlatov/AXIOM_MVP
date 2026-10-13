import { ReactNode } from "react";

// Полные строки классов (Tailwind находит их в исходнике только целиком): xl — от 1280 px, 2xl — от 1536 px.
const GRID = {
  xl: "xl:grid xl:grid-cols-[minmax(0,1fr)_320px] xl:items-start xl:gap-8 2xl:grid-cols-[minmax(0,1fr)_360px]",
  "2xl": "2xl:grid 2xl:grid-cols-[minmax(0,1fr)_340px] 2xl:items-start 2xl:gap-8",
};
const ASIDE = {
  xl: "xl:sticky xl:top-10 xl:mt-0 xl:max-h-[calc(100vh-5rem)] xl:overflow-y-auto xl:pb-2",
  "2xl": "2xl:sticky 2xl:top-10 2xl:mt-0 2xl:max-h-[calc(100vh-5rem)] 2xl:overflow-y-auto 2xl:pb-2",
};

/**
 * Раскладка «рабочая зона + правая панель» (концепция B «Пульт»): на широком экране справа закреплена панель
 * с контекстом экрана — прогноз, ритм, подсказки, теория; на узком она складывается под основной контент.
 * from="2xl" — для экранов, где слева уже есть своя колонка (сетка номеров): третья колонка влезает от 1536 px.
 */
export function WithRail({ children, rail, label, mainClassName = "", from = "xl" }: {
  children: ReactNode;
  rail?: ReactNode;
  label: string;
  mainClassName?: string;
  from?: "xl" | "2xl";
}) {
  if (!rail) return <div className={mainClassName}>{children}</div>;
  return (
    <div className={GRID[from]}>
      <div className={`min-w-0 ${mainClassName}`}>{children}</div>
      <aside aria-label={label} className={`mt-8 space-y-4 ${ASIDE[from]}`}>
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
