"use client";

import { useState, type CSSProperties } from "react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { track } from "@/lib/analytics";
import { buyItem, coinsText, patchProfile, refreshGame, type Catalogue, type Game, type Item, type Look, type Slot } from "@/lib/game";
import type { Goal } from "@/lib/learning";
import { accentOf } from "@/lib/look";
import { openPhoto, savePhoto, toPhoto, usePhoto } from "@/lib/photos";
import { setTheme, useTheme } from "@/lib/theme";
import { AvatarCard, FileButton } from "./AvatarCard";
import { Cover } from "./Cover";
import { Icon, NickName, Points, UserAvatar, kindOf, useWallImage, type Act } from "./parts";

const WIDGETS: [string, string][] = [
  ["level", "Уровень"], ["coins", "Коины"], ["streak", "Серия дней"], ["tasks", "Решено задач"],
  ["lessons", "Пройдено уроков"], ["achievements", "Достижения"], ["goal", "Цель на ОГЭ"], ["numbers", "Номера ОГЭ"],
];
type Trial = { slot: Slot; item: Item };

export function LookTab({ game, catalogue, act, busy }: { game: Game; catalogue: Catalogue; act: Act; busy: boolean }) {
  const [trial, setTrial] = useState<Trial | null>(null);
  const [nickname, setNickname] = useState(game.profile.nickname);
  const [motto, setMotto] = useState(game.profile.motto);
  const theme = useTheme();
  // обои страницы примеряем на обложке-образце: весь экран ради примерки не перекрашиваем
  const look: Partial<Look> = trial ? { [trial.slot === "page_wallpaper" ? "wallpaper" : trial.slot]: trial.item.id } : {};
  const blocked = trial ? reasonNot(game, trial.item) : null;
  const dirty = nickname !== game.profile.nickname || motto !== game.profile.motto;

  async function choose(slot: Slot, item: Item) {
    if (!game.owned.includes(item.id)) { setTrial({ slot, item }); return; }
    setTrial(null);
    if (await act(() => patchProfile({ look: { [slot]: item.id } }))) track("look_changed", { slot, item: item.id });
  }
  async function buyTrial() {
    if (!trial) return;
    const ok = await act(async () => {
      await buyItem(trial.item.id);
      await patchProfile({ look: { [trial.slot]: trial.item.id } });
    });
    if (ok) { track("shop_bought", { item: trial.item.id }); setTrial(null); }
  }
  const setGoal = (grade: number) => act(async () => {
    const g = await apiFetch<Goal>("/api/v1/progress/goal");
    await apiFetch("/api/v1/progress/goal", {
      method: "PUT", body: JSON.stringify({ target_grade: grade, rhythm_goal: g.rhythm_goal, study_days: g.study_days, skipped: false }),
    });
    await refreshGame();
  });

  return (
    <div className="lookTab">
      <aside className="lookPreview" aria-label="Предпросмотр">
        <Cover game={game} look={look} trialTitle={trial?.slot === "title" ? trial.item.title : undefined} compact />
        {trial && (
          <div className="trialBar" role="status">
            <span><b>Примерка: {trial.item.title}</b><small>{blocked ?? `${coinsText(trial.item.price)} · на счету ${game.coins}`}</small></span>
            {!blocked && <button type="button" className="primary" disabled={busy} onClick={() => void buyTrial()}>Купить</button>}
            <button type="button" onClick={() => setTrial(null)}>Отмена</button>
          </div>
        )}
        {!trial && <div className="lookBalance"><Points value={game.coins} label /><small>Предметы с ценой можно сначала примерить.</small></div>}
      </aside>

      <div className="lookSections">
        <section className="lookSection" aria-label="Профиль">
          <h3>Профиль</h3>
          <form className="editorFields" onSubmit={(e) => { e.preventDefault(); void act(() => patchProfile({ nickname, motto })); }}>
            <label>Ник<input type="text" value={nickname} maxLength={24} autoComplete="off" onChange={(e) => setNickname(e.target.value)} placeholder="Как тебя называть" /></label>
            <label>Девиз<input type="text" value={motto} maxLength={80} autoComplete="off" onChange={(e) => setMotto(e.target.value)} placeholder="Например: «Каждый день по чуть-чуть»" /></label>
            <label>Цель на ОГЭ
              <select value={game.goal ?? ""} disabled={busy} onChange={(e) => void setGoal(Number(e.target.value))}>
                {!game.goal && <option value="" disabled>Выбери</option>}
                {[3, 4, 5].map((g) => <option key={g} value={g}>«{g}»</option>)}
              </select>
            </label>
            <button type="submit" className="primary" disabled={busy || !dirty}>Сохранить</button>
          </form>
          <p className="formHint mt-3">Ник увидят друзья, которым ты даришь подарки. Фамилию не пиши.</p>
        </section>

        <AvatarCard game={game} act={act} busy={busy} />

        <section className="lookSection" aria-label="Тема">
          <h3>Тема</h3>
          <div className="segmented">
            <button type="button" aria-pressed={theme === "dark"} className={theme === "dark" ? "active" : ""} onClick={() => setTheme("dark")}><Icon name="star" size={15} />Тёмная</button>
            <button type="button" aria-pressed={theme === "light"} className={theme === "light" ? "active" : ""} onClick={() => setTheme("light")}><Icon name="spark" size={15} />Светлая</button>
          </div>
        </section>

        {catalogue.slots.map((s) => (
          <section key={s.id} className="lookSection" aria-label={s.title}>
            <h3>{s.title}{s.id === "title" && <small> · титулы за достижения открываются бесплатно</small>}</h3>
            {(s.id === "wallpaper" || s.id === "page_wallpaper") && <WallTools game={game} slot={s.id} act={act} busy={busy} />}
            <div className={`lookTiles tiles-${s.id === "page_wallpaper" ? "pageWallpaper" : s.id}`}>
              {s.items.map((item) => {
                const worn = game.profile.look[s.id] === item.id;
                const trying = trial?.item.id === item.id && trial.slot === s.id;
                return (
                  <button key={item.id} type="button" disabled={busy} aria-pressed={worn} title={item.title} onClick={() => void choose(s.id, item)}
                          className={`lookTile${worn ? " active" : ""}${trying ? " trial" : ""}`}>
                    <Thumb slot={s.id} item={item} game={game} /><span className="tileName">{item.title}</span><PriceTag game={game} item={item} />
                  </button>
                );
              })}
            </div>
          </section>
        ))}

        <section className="lookSection" aria-label="Что показывать на странице">
          <h3>Что показывать на странице</h3>
          <div className="editorChecks">
            {WIDGETS.map(([id, title]) => (
              <label key={id}>
                <input type="checkbox" disabled={busy} checked={game.profile.widgets.includes(id)}
                       onChange={(e) => {
                         const { widgets } = game.profile;
                         const next = e.target.checked ? [...widgets, id] : widgets.filter((w) => w !== id);
                         void act(() => patchProfile({ widgets: next }));
                       }} />{title}
              </label>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

function reasonNot(game: Game, item: Item): string | null {
  if (item.achievement) return `Откроется за достижение «${game.achievements.find((a) => a.id === item.achievement)?.title}»`;
  if (item.level > game.level.level) return `Откроется на уровне ${item.level}`;
  return item.price > game.coins ? `Нужно ещё ${coinsText(item.price - game.coins)}` : null;
}

function PriceTag({ game, item }: { game: Game; item: Item }) {
  if (game.owned.includes(item.id)) return null;
  if (item.achievement) return <span className="priceTag locked"><Icon name="trophy" size={13} />за достижение</span>;
  if (item.level > game.level.level) return <span className="priceTag locked"><Icon name="lock" size={13} />ур. {item.level}</span>;
  return <span className={item.price > game.coins ? "priceTag short" : "priceTag"}><Icon name="coin" size={13} />{item.price}</span>;
}

function Thumb({ slot, item, game }: { slot: Slot; item: Item; game: Game }) {
  const { user } = useAuth();
  const isWall = slot === "wallpaper" || slot === "page_wallpaper";
  const id = isWall ? item.id : slot === "effect" ? game.profile.look.wallpaper : "wall.none";
  const photo = usePhoto(user?.id, slot === "page_wallpaper" ? "page" : "cover", id === "wall.photo");
  const image = useWallImage(id, photo);
  if (slot === "accent") return <span className="swatch" style={{ background: accentOf(item.id).color }} />;
  if (slot === "frame") return <UserAvatar size={44} frame={item.id} />;
  if (slot === "name_style") return <span className="nameThumb"><NickName style={item.id} /></span>;
  if (slot === "title") return null;
  const style: CSSProperties = { backgroundImage: isWall && id === "wall.photo" && !photo ? "none" : image };
  return (
    <span className={`wallThumb${slot === "effect" ? ` fx-${kindOf(item.id)}` : ""}`} style={style}>
      {slot === "effect" && <span className="coverFx" />}
      {isWall && (item.id === "wall.none" || (item.id === "wall.photo" && !photo)) && <Icon name={item.id === "wall.none" ? "x" : "arrow"} size={18} />}
    </span>
  );
}

function WallTools({ game, slot, act, busy }: { game: Game; slot: "wallpaper" | "page_wallpaper"; act: Act; busy: boolean }) {
  const { user } = useAuth();
  const isPage = slot === "page_wallpaper", kind = isPage ? "page" : "cover";
  const photo = usePhoto(user?.id, kind);
  const [dim, setDim] = useState(game.profile.wall_dim);
  const [blur, setBlur] = useState(game.profile.wall_blur);
  const commit = () => {
    if (dim !== game.profile.wall_dim || blur !== game.profile.wall_blur) void act(() => patchProfile({ wall_dim: dim, wall_blur: blur }));
  };
  const on = { onPointerUp: commit, onKeyUp: commit, onBlur: commit };
  return (
    <div className="wallTools">
      <FileButton label="Загрузить своё фото" disabled={busy} onFile={(f) => void act(async () => {
        await savePhoto(user!.id, kind, toPhoto(await openPhoto(f, 1600)));
        await patchProfile({ look: { [slot]: "wall.photo" } });
      })} />
      {photo && (
        <button type="button" className="ghostDanger" disabled={busy} onClick={() => void act(async () => {
          if (game.profile.look[slot] === "wall.photo") await patchProfile({ look: { [slot]: "wall.midnight" } });
          await savePhoto(user!.id, kind, null);
        })}>Удалить своё фото</button>
      )}
      {isPage && (
        <>
          <label>Приглушить фон страницы<input type="range" min={0} max={85} value={dim} onChange={(e) => setDim(Number(e.target.value))} {...on} /><b>{dim}%</b></label>
          <label>Размытие фото страницы<input type="range" min={0} max={24} value={blur} onChange={(e) => setBlur(Number(e.target.value))} {...on} /><b>{blur}px</b></label>
        </>
      )}
    </div>
  );
}
