"use client";

import { setTheme, useTheme, useThemePref, type ThemePref } from "@/lib/theme";

/** Переключатель тёмной/светлой темы. */
export function ThemeToggle({ className = "" }: { className?: string }) {
  const dark = useTheme() === "dark";
  return (
    <button
      type="button"
      onClick={() => setTheme(dark ? "light" : "dark")}
      aria-label={dark ? "Включить светлую тему" : "Включить тёмную тему"}
      className={`focus-ring grid h-11 w-11 place-items-center rounded-lg text-muted hover:bg-raised hover:text-ink ${className}`}
    >
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {dark ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </>
        ) : (
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        )}
      </svg>
    </button>
  );
}

const OPTIONS: [ThemePref, string][] = [["system", "Системная"], ["light", "Светлая"], ["dark", "Тёмная"]];

/** Выбор темы в настройках: как в системе, светлая или тёмная. */
export function ThemePicker() {
  const pref = useThemePref();
  return (
    <div role="group" aria-label="Тема оформления" className="flex flex-wrap gap-1 rounded-lg border border-hairline p-1">
      {OPTIONS.map(([id, title]) => (
        <button key={id} type="button" aria-pressed={pref === id} onClick={() => setTheme(id)}
                className={`focus-ring min-h-11 rounded-md px-3 text-sm ${pref === id ? "bg-raised font-semibold text-ink" : "text-muted hover:text-ink"}`}>
          {title}
        </button>
      ))}
    </div>
  );
}
