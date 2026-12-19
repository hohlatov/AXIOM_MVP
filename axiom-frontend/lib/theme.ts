"use client";

import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
const EVENT = "axiom-theme";

const read = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
const subscribe = (fn: () => void) => { window.addEventListener(EVENT, fn); return () => window.removeEventListener(EVENT, fn); };

/** Тема хранится в localStorage (только удобство), до отрисовки её ставит скрипт в app/layout.tsx. По умолчанию — тёмная. */
export const useTheme = (): Theme => useSyncExternalStore(subscribe, read, () => "dark");

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("axiom-theme", theme); } catch { /* приватный режим — не критично */ }
  window.dispatchEvent(new Event(EVENT));
}
