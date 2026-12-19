"use client";

import { useEffect, useState } from "react";
import { ICONS } from "@/lib/gameIcons.mjs";
import { useAuth } from "@/lib/auth";
import { plural, useGame, type Game, type Look } from "@/lib/game";
import { initials } from "@/lib/look";
import { usePhoto, type Photo } from "@/lib/photos";

// Разметка и имена классов — как у Валентины (components/game/GameUI.jsx): так её правки переносятся проще.

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const icons = ICONS as Record<string, string>;
  return (
    <span className="gIcon" style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"
           strokeLinejoin="round" dangerouslySetInnerHTML={{ __html: icons[name] ?? icons.star }} />
    </span>
  );
}

export const kindOf = (id: string) => id.split(".")[1];

/** Обои по id → CSS background-image. Рисунки грузятся отдельным файлом. */
export function useWallImage(id: string, photo: Photo | null | undefined): string {
  const [image, setImage] = useState("none");
  const isPhoto = id === "wall.photo";
  useEffect(() => {
    if (id === "wall.none" || (isPhoto && photo === undefined)) { setImage("none"); return; }
    if (isPhoto && photo) { setImage(`url("${photo.url}")`); return; }
    let alive = true;       // «Своё фото», которого на этом устройстве нет, — обои по умолчанию
    import("@/lib/wallpapers.mjs").then((m) => { if (alive) setImage(m.wallpaperUrl(isPhoto ? m.DEFAULT_WALLPAPER : id)); }).catch(() => {});
    return () => { alive = false; };
  }, [id, isPhoto, photo]);
  return image;
}

/** Аватар: своё фото (если оно есть на этом устройстве) или инициалы на градиенте акцента; вокруг — рамка. */
export function UserAvatar({ size, frame, potato = false }: { size: number; frame?: string; potato?: boolean }) {
  const { user } = useAuth();
  const profile = useGame()?.profile;
  const wantsPhoto = profile?.avatar === "photo";
  const photo = usePhoto(user?.id, "avatar", wantsPhoto);
  const ring = kindOf(frame ?? profile?.look.frame ?? "frame.line");
  const pad = ring === "none" ? 0 : Math.max(2, Math.round(size / 22));
  const box = { width: size, height: size };
  return (
    <span className={`gAvatar frame-${ring}`} style={{ width: size + 2 * pad, height: size + 2 * pad, padding: pad }} aria-hidden="true">
      {potato ? <span className="gAvatarImg" style={{ ...box, background: "#4a2e13", fontSize: size * 0.62 }}>🥔</span>
        // eslint-disable-next-line @next/next/no-img-element -- data:-картинка из браузера, next/image ей не нужен
        : wantsPhoto && photo ? <img className="gAvatarImg" src={photo.url} alt="" style={box} />
        : <span className="gAvatarImg gMonogram" style={{ ...box, fontSize: Math.round(size * 0.38) }}>{initials(profile?.nickname ?? "")}</span>}
    </span>
  );
}

export function NickName({ style }: { style?: string }) {
  const profile = useGame()?.profile;
  return <span className={`nick name-${kindOf(style ?? profile?.look.name_style ?? "name.plain")}`}>{profile?.nickname || "Ученик"}</span>;
}

export function Bar({ value, max, label, small = false }: { value: number; max: number; label: string; small?: boolean }) {
  const pct = max ? Math.min(100, (100 * value) / max) : 0;
  return (
    <span className={small ? "gBar small" : "gBar"} role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}>
      <i style={{ width: `${pct}%` }} />
    </span>
  );
}

export function LevelBar({ game, compact = false }: { game: Game; compact?: boolean }) {
  const { level, title, into, next } = game.level;
  return (
    <div className="gLevel">
      <div className="gLevelTop"><b>Уровень {level}</b><span>{title}</span>{!compact && <small>{into} / {next}</small>}</div>
      <Bar value={into} max={next} label={`Опыт уровня ${level}`} />
    </div>
  );
}

export function Points({ value, label = false }: { value: number; label?: boolean }) {
  const word = plural(value, "коин", "коина", "коинов");
  return <span className="gPoints" title="Коины"><Icon name="coin" size={16} />{value}{label ? <small> {word}</small> : <span className="sr-only"> {word}</span>}</span>;
}

export function Streak({ game, word = false }: { game: Game; word?: boolean }) {
  const { current, today_active } = game.streak;
  const days = plural(current, "день", "дня", "дней");
  return (
    <span className={today_active ? "navStreak lit" : "navStreak"} title="Дней подряд">
      <Icon name="flame" size={16} />{current}{word ? <span className="navStreakWord">&nbsp;{days}</span> : <span className="sr-only"> {days} подряд</span>}
    </span>
  );
}

export type Try = Partial<Look>;
/** Действие на странице: показывает ошибку, блокирует кнопки на время запроса; true — получилось. */
export type Act = (fn: () => Promise<unknown>) => Promise<boolean>;
