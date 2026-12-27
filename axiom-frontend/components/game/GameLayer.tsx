"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ANSWER_EVENT } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { LOOK_CACHE, coinsText, ensureGame, onNotices, refreshGame, useGame, type GameNotice, type Look, type NoticeType } from "@/lib/game";
import { FLOW_LOOK, flowLookCss, lookCss, wallFor } from "@/lib/look";
import { usePhoto } from "@/lib/photos";
import { useTheme } from "@/lib/theme";
import { useConcept } from "@/lib/useConcept";
import { Icon, useWallImage } from "./parts";
import "./valentina.css";
import "./game.css";
import "../study/study.css";

type Saved = { user: string; look: Pick<Look, "accent" | "page_wallpaper">; dim: number; blur: number };
const FIRST: Saved = { user: "", look: { accent: "accent.violet", page_wallpaper: "wall.midnight" }, dim: 0, blur: 0 };

/** Оформление на всех экранах ученика: цвет, обои, уведомления о наградах. Живёт в Shell. */
export function GameLayer() {
  const { user } = useAuth();
  const game = useGame();
  const theme = useTheme();
  const flow = useConcept() !== null;
  const [cached, setCached] = useState<Saved | null>(null);
  const userId = user?.id;

  useEffect(() => {
    let found: Saved | null = null;
    try { found = JSON.parse(localStorage.getItem(LOOK_CACHE) ?? "null") as Saved | null; } catch { /* нет кэша */ }
    setCached(found ?? FIRST);
  }, []);
  useEffect(() => { if (userId) ensureGame(userId); }, [userId]);

  useEffect(() => {      // ответ ученика записан → чуть позже забираем награды, одним запросом на серию ответов
    if (!userId) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const later = () => { clearTimeout(timer); timer = setTimeout(() => void refreshGame(), 700); };
    window.addEventListener(ANSWER_EVENT, later);
    return () => { window.removeEventListener(ANSWER_EVENT, later); clearTimeout(timer); };
  }, [userId]);

  const saved = useMemo<Saved | null>(() => {
    const first = flow ? { ...FIRST, look: FLOW_LOOK } : FIRST;
    if (game) return { user: userId ?? "", look: { accent: game.profile.look.accent, page_wallpaper: game.profile.look.page_wallpaper },
      dim: game.profile.wall_dim, blur: game.profile.wall_blur };
    // чужое оформление не показываем; без сохранённого – вид по умолчанию
    return cached && (!cached.user || (userId && cached.user !== userId)) ? first : cached;
  }, [game, cached, userId, flow]);
  useEffect(() => {
    if (!game || !userId) return;
    try { localStorage.setItem(LOOK_CACHE, JSON.stringify(saved)); } catch { /* приватный режим */ }
  }, [game, saved, userId]);

  const wall = saved ? wallFor(saved.look.page_wallpaper, theme) : "wall.none";
  const photo = usePhoto(userId, "page", wall === "wall.photo");
  const image = useWallImage(wall, photo);
  const css = saved ? (flow ? flowLookCss : lookCss)(saved.look, saved.dim, wall === "wall.photo" ? photo?.tone : undefined) : "";
  const blur = wall === "wall.photo" && photo && saved?.blur ? saved.blur : 0;   // готовые обои и так мягкие, а размытие тяжело для телефонов

  return (
    <>
      {css && <style>{css}</style>}
      {wall !== "wall.none" && (
        <div className="appBackdrop" aria-hidden="true">
          <div className="appBackdropImage" style={{ backgroundImage: image, ...(blur ? { filter: `blur(${blur}px)`, transform: "scale(1.06)" } : {}) }} />
          <div className="appBackdropDim" />
        </div>
      )}
      <Toasts />
    </>
  );
}

const TOAST_ICON: Record<NoticeType, string> = {
  coins: "coin", quest: "check", quests_all: "gift", achievement: "trophy", level: "star", freeze: "snow", info: "spark",
};
type Toast = GameNotice & { key: number; until: number };
let nextKey = 0;

/** Награды: на компьютере справа внизу, на телефоне сверху — чтобы не закрывать поле ответа. */
function Toasts() {
  const [items, setItems] = useState<Toast[]>([]);
  useEffect(() => onNotices((notices) => {
    const plain = notices.filter((n) => n.type === "coins");
    const merged: GameNotice[] = plain.length > 1
      ? [{ type: "coins", coins: plain.reduce((s, n) => s + n.coins, 0), label: "За решённые задания" }] : plain;
    const all = [...merged, ...notices.filter((n) => n.type !== "coins")].map((n) =>
      ({ ...n, key: nextKey++, until: Date.now() + (["level", "achievement", "info"].includes(n.type) ? 6000 : 3500) }));
    setItems((old) => [...old, ...all].slice(-4));
  }), []);
  const waiting = items.length > 0;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => setItems((list) => list.filter((x) => x.until > Date.now())), 500);
    return () => clearInterval(timer);
  }, [waiting]);

  return (
    <div className="gToasts" aria-live="polite">
      {items.map((t) => {
        const plus = t.coins > 0 ? `+${coinsText(t.coins)}` : "";
        const [title, text] = t.type === "coins" ? [plus, t.label]
          : t.type === "quests_all" ? ["Все задания дня выполнены", `${plus} бонусом`]
          : t.type === "level" ? [t.label, "В магазине открылось новое оформление"] : [t.label, plus];
        return (
          <Link key={t.key} href={t.type === "achievement" ? "/me?tab=achievements" : "/me"} className={`gToast t-${t.type}`}
                onClick={() => setItems((l) => l.filter((x) => x.key !== t.key))}>
            <span className="gToastIcon"><Icon name={TOAST_ICON[t.type]} size={18} /></span>
            <span className="gToastText"><b>{title}</b>{text && <small>{text}</small>}</span>
          </Link>
        );
      })}
    </div>
  );
}
