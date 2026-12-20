"use client";

import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
export type ThemePref = Theme | "system";
const EVENT = "axiom-theme";

const read = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
const readPref = (): ThemePref => {
  const pref = document.documentElement.dataset.themePref;
  return pref === "light" || pref === "dark" ? pref : "system";
};
const subscribe = (fn: () => void) => { window.addEventListener(EVENT, fn); return () => window.removeEventListener(EVENT, fn); };

/** Тема, которая сейчас на экране. По умолчанию берётся из системы; ставит её скрипт lib/themeInit.ts. */
export const useTheme = (): Theme => useSyncExternalStore(subscribe, read, () => "dark");
/** Что выбрал ученик в настройках. */
export const useThemePref = (): ThemePref => useSyncExternalStore(subscribe, readPref, () => "system");

/** Явный выбор хранится в localStorage (только удобство); «как в системе» — это отсутствие записи. */
export function setTheme(pref: ThemePref): void {
  const light = pref === "system" ? window.matchMedia?.("(prefers-color-scheme: light)").matches : pref === "light";
  document.documentElement.dataset.themePref = pref;
  document.documentElement.dataset.theme = light ? "light" : "dark";
  try {
    if (pref === "system") localStorage.removeItem("axiom-theme");
    else localStorage.setItem("axiom-theme", pref);
  } catch { /* приватный режим — не критично */ }
  window.dispatchEvent(new Event(EVENT));
}
