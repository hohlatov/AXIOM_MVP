"use client";

import type { CSSProperties, ReactNode } from "react";
import { useAuth } from "@/lib/auth";
import { plural, type Game } from "@/lib/game";
import { accentVars } from "@/lib/look";
import { usePhoto } from "@/lib/photos";
import { Icon, LevelBar, NickName, UserAvatar, kindOf, useWallImage, type Try } from "./parts";

const PRANK_LABEL: Record<string, string> = {
  "prank.pink": "💖 ✨ 🎀 💅 💗 ✨", "prank.sigma": "🐺 🔥 Сигма на минималках 🔥 🐺", "prank.wanted": "🚨 Розыск: деление на ноль",
  "prank.clown": "🤡 Клоунская лицензия №1", "prank.potato": "🥔 Теперь ты клубень", "prank.npc": "Нажми E, чтобы поговорить",
};

/** Обложка «Моей страницы». look — примерка до покупки (trialTitle — название титула), prank — действующая пакость. */
export function Cover({ game, look = {}, trialTitle, prank, prankFrom, compact = false, children }: {
  game: Game; look?: Try; trialTitle?: string; prank?: string | null; prankFrom?: string; compact?: boolean; children?: ReactNode;
}) {
  const { user } = useAuth();
  const p = { ...game.profile.look, ...look };
  const photo = usePhoto(user?.id, "cover", p.wallpaper === "wall.photo");
  const image = useWallImage(p.wallpaper, photo);
  const { current } = game.streak, motto = game.profile.motto.trim();
  const title = p.title === "title.level" ? game.level.title : trialTitle ?? game.profile.title_text;
  return (
    <header className={`profileCover fx-${kindOf(p.effect)}${compact ? " compact" : ""}${prank ? ` prank-${kindOf(prank)}` : ""}`}
            style={{ ...accentVars(p.accent), backgroundImage: image } as CSSProperties}>
      <div className="coverFx" aria-hidden="true" />
      <div className="coverShade" aria-hidden="true" />
      {prank && <p className="prankLabel"><span>{prank === "prank.takeover" ? `🏴 Трон захвачен${prankFrom ? `: ${prankFrom}` : ""}` : PRANK_LABEL[prank]}</span></p>}
      <div className="coverBody">
        <div className="profileAvatarWrap">
          <UserAvatar size={compact ? 88 : 128} frame={p.frame} potato={prank === "prank.potato"} />
          {prank === "prank.clown" && <span className="prankNose" aria-hidden="true">🔴</span>}
          {prank === "prank.npc" && <span className="prankNpc" aria-hidden="true">NPC</span>}
          <span className="levelEmblem"><small>ур</small>{game.level.level}</span>
        </div>
        <div className="profileName">
          <h1><NickName style={p.name_style} /></h1>
          <div className="profileChips">
            <span className="chip accent"><Icon name="star" size={13} />{title}</span>
            {current > 0 && <span className="chip"><Icon name="flame" size={13} />{current} {plural(current, "день", "дня", "дней")}</span>}
            {game.goal && <span className="chip"><Icon name="target" size={13} />цель «{game.goal}»</span>}
          </div>
          {!compact && <p className="profileMotto">{motto ? `«${motto}»` : "Добавь девиз во вкладке «Оформление»."}</p>}
          <LevelBar game={game} compact />
        </div>
        {children}
      </div>
    </header>
  );
}
