"use client";

import { useSyncExternalStore } from "react";
import { apiFetch } from "./api";

/** «Моя страница» (docs/product/my-page.md): типы ответа /api/v1/game и общее для всех экранов состояние. */
export type Slot = "accent" | "page_wallpaper" | "wallpaper" | "frame" | "name_style" | "title" | "effect";
export type Look = Record<Slot, string>;
export type Item = { id: string; title: string; price: number; level: number; achievement: string | null };
export type GiftItem = { id: string; kind: "sticker" | "prank"; title: string; emoji: string; caption: string; price: number };
export type ReceivedGift = {
  id: string; item: GiftItem; from: string; claimed_at: string; effect_id: string | null; active: boolean; expires_at: string | null;
};
export type SentGift = { id: string; item: GiftItem; code: string; claimed: boolean; created_at: string };
export type Achievement = {
  id: string; title: string; text: string; icon: string; coins: number; target: number; value: number; unlocked_at: string | null;
};
export type Quest = { id: string; title: string; text: string; coins: number; target: number; value: number; href: string; done: boolean };
export type NoticeType = "coins" | "quest" | "quests_all" | "achievement" | "level" | "freeze" | "info";
export type GameNotice = { type: NoticeType; coins: number; label: string };
export type GameProfile = {
  nickname: string; motto: string; look: Look; title_text: string; avatar: "initials" | "photo"; avatar_version: string | null; wall_dim: number; wall_blur: number;
  widgets: string[]; showcase: string[]; allow_pranks: boolean;
};
export type Game = {
  today: string;
  profile: GameProfile;
  goal: number | null;
  coins: number; earned: number; spent: number;
  level: { level: number; title: string; into: number; next: number };
  streak: { current: number; best: number; today_active: boolean; freezes: number; freeze_limit: number; freeze_price: number };
  today_stats: { correct: number; lessons: number; minutes: number; coins: number };
  quests: Quest[];
  quests_bonus: { coins: number; done: boolean };
  totals: { correct: number; lessons: number; numbers: number[] };
  achievements: Achievement[];
  owned: string[];
  days: Record<string, number>;
  active_days: string[];
  frozen_days: string[];
  log: { label: string; coins: number; at: string }[];
  stickers: ReceivedGift[];
  prank: ReceivedGift | null;
  notices: GameNotice[];
};
export type Catalogue = {
  slots: { id: Slot; title: string; items: Item[] }[];
  gifts: GiftItem[];
  rules: { what: string; coins: string }[];
};

export function plural(n: number, one: string, few: string, many: string): string {
  const a = Math.abs(n) % 100, b = a % 10;
  return a > 10 && a < 20 ? many : b === 1 ? one : b >= 2 && b <= 4 ? few : many;
}
export const coinsText = (n: number) => `${n} ${plural(n, "коин", "коина", "коинов")}`;

// --- Состояние: одно на вкладку, переживает переходы между экранами ---------------------------------------------------

let game: Game | null = null;
let loadedAt = 0;
let running: Promise<void> | null = null;
let again = false;
let owner: string | null = null;   // чья страница в памяти
let session = 0;                 // вышел из аккаунта — ответ на старый запрос уже не наш
const listeners = new Set<() => void>();
const noticeListeners = new Set<(n: GameNotice[]) => void>();

const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };
export const useGame = () => useSyncExternalStore(subscribe, () => game, () => null);
export const onNotices = (fn: (n: GameNotice[]) => void) => { noticeListeners.add(fn); return () => { noticeListeners.delete(fn); }; };

/** Сервер на любое изменение отвечает полным состоянием — просто показываем его. */
export function setGame(next: Game): void {
  game = next;
  loadedAt = Date.now();
  listeners.forEach((fn) => fn());
  if (next.notices.length) noticeListeners.forEach((fn) => fn(next.notices));
}

/** Перечитать страницу. Запросы не накладываются: если один уже идёт, после него будет ровно один повторный. */
export function refreshGame(): Promise<void> {
  if (running) { again = true; return running; }
  const mine = session;
  running = apiFetch<Game>("/api/v1/game")
    .then((g) => { if (mine === session) setGame(g); })
    .catch(() => { /* страница ученика — не повод показывать ошибку поверх задания */ })
    .finally(() => {
      if (mine !== session) return;
      running = null;
      if (again) { again = false; void refreshGame(); }
    });
  return running;
}

export function ensureGame(userId: string, maxAgeMs = 60_000): void {
  if (owner && owner !== userId) resetGame();      // на общем компьютере вошёл другой ученик
  owner = userId;
  if (!game || Date.now() - loadedAt > maxAgeMs) void refreshGame();
}

export function resetGame(): void {
  session += 1;
  game = null;
  loadedAt = 0;
  again = false;
  running = null;
  owner = null;
  try { localStorage.removeItem(LOOK_CACHE); } catch { /* приватный режим */ }
  listeners.forEach((fn) => fn());
}

/** Оформление с прошлого захода: красим экран сразу, не дожидаясь ответа сервера. */
export const LOOK_CACHE = "axiom-look-flow";

export async function patchProfile(patch: Omit<Partial<GameProfile>, "look" | "title_text" | "avatar_version"> & { look?: Partial<Look>; stickers?: string[] }): Promise<void> {
  setGame(await apiFetch<Game>("/api/v1/game/profile", { method: "PATCH", body: JSON.stringify(patch) }));
}
export async function buyItem(itemId: string): Promise<void> {
  setGame(await apiFetch<Game>("/api/v1/game/buy", { method: "POST", body: JSON.stringify({ item_id: itemId }) }));
}

let catalogue: Promise<Catalogue> | null = null;
export function loadCatalogue(): Promise<Catalogue> {
  catalogue ??= apiFetch<Catalogue>("/api/v1/game/catalogue").catch((e) => { catalogue = null; throw e; });
  return catalogue;
}

// --- Календарь активности ----------------------------------------------------------------------------------------------

export type CalendarCell = { day: string; coins: number; kind: "future" | "frozen" | "empty" | "l1" | "l2" | "l3" };
const addDays = (day: string, n: number) => new Date(Date.parse(`${day}T12:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10);

/** 12 недель по столбцам, с понедельника; последний столбец — текущая неделя. */
export function calendarCells(g: Pick<Game, "today" | "days" | "active_days" | "frozen_days">): CalendarCell[] {
  const weekday = (new Date(`${g.today}T12:00:00Z`).getUTCDay() + 6) % 7;
  const start = addDays(g.today, -weekday - 77);
  const active = new Set(g.active_days), frozen = new Set(g.frozen_days);
  return Array.from({ length: 84 }, (_, i) => {
    const day = addDays(start, i), coins = g.days[day] ?? 0;
    const kind = day > g.today ? "future" : active.has(day) ? (coins >= 150 ? "l3" : coins >= 60 ? "l2" : "l1")
      : frozen.has(day) ? "frozen" : "empty";
    return { day, coins, kind };
  });
}
export const lastDays = (g: Pick<Game, "today" | "days">, n: number) =>
  Array.from({ length: n }, (_, i) => addDays(g.today, i - n + 1)).map((day) => ({ day, coins: g.days[day] ?? 0 }));
