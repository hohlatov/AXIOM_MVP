"use client";

import Link from "next/link";
import { track } from "@/lib/analytics";
import { buyItem, coinsText, patchProfile, type Catalogue, type Game } from "@/lib/game";
import { Bar, Icon, LevelBar, type Act } from "./parts";

export function AchievementsTab({ game, act, busy }: { game: Game; act: Act; busy: boolean }) {
  const pinned = game.profile.showcase;
  const list = [...game.achievements].sort((a, b) =>
    Number(!!b.unlocked_at) - Number(!!a.unlocked_at) || b.value / b.target - a.value / a.target);
  const open = list.filter((a) => a.unlocked_at).length;
  const toggle = (id: string) => act(() => patchProfile({ showcase: pinned.includes(id) ? pinned.filter((x) => x !== id) : [...pinned, id].slice(-3) }));
  return (
    <section className="profileCard">
      <div className="profileSectionTitle"><h2>Достижения · {open} из {list.length}</h2><small>Звёздочкой закрепи до трёх на своей странице</small></div>
      <div className="achievementGrid">
        {list.map((a) => {
          const pin = pinned.includes(a.id), reward = a.coins ? ` · +${coinsText(a.coins)}` : "";
          return (
            <article key={a.id} className={a.unlocked_at ? "achievement open" : "achievement"}>
              <span className="badge small"><Icon name={a.icon} size={20} /></span>
              <div>
                <b>{a.title}</b><small>{a.text}</small>
                {a.unlocked_at ? (
                  <span className="achDone">Открыто {new Date(a.unlocked_at).toLocaleDateString("ru-RU", { day: "numeric", month: "long" })}{reward}</span>
                ) : (
                  <><Bar small value={a.value} max={a.target} label={a.title} /><span className="achProgress">{a.value} из {a.target}{reward}</span></>
                )}
              </div>
              {a.unlocked_at && (
                <button type="button" disabled={busy} aria-pressed={pin} aria-label={`Закрепить «${a.title}» на странице`} className={pin ? "pin active" : "pin"} onClick={() => void toggle(a.id)}>
                  <Icon name="star" size={17} />
                </button>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

export function CoinsTab({ game, catalogue, act, busy }: { game: Game; catalogue: Catalogue; act: Act; busy: boolean }) {
  const s = game.streak, full = s.freezes >= s.freeze_limit;
  return (
    <section className="pointsTab">
      <div className="pointsSummary">
        <article><small>На счету</small><b><Icon name="coin" size={24} />{game.coins}</b><span>потрачено {game.spent}</span></article>
        <article><small>Заработано</small><b>{game.earned}</b><LevelBar game={game} compact /></article>
        <article><small>До уровня {game.level.level + 1}</small><b>{game.level.next - game.level.into}</b><span>очков опыта — с новым уровнем открывается особое оформление</span></article>
      </div>
      <div className="pointsColumns">
        <section className="profileCard">
          <h2>Заморозка серии</h2>
          <p className="rulesNote">Сама закрывает пропущенный день, и серия не сгорает. Сейчас подряд: {s.current}, рекорд: {s.best}.</p>
          <div className="freezeRow">
            <span role="img" aria-label={`Заморозок: ${s.freezes} из ${s.freeze_limit}`} className="inline-flex gap-1">
              {Array.from({ length: s.freeze_limit }, (_, i) => <span key={i} className={i < s.freezes ? "has" : "no"}><Icon name="snow" size={26} /></span>)}
            </span>
            <button type="button" disabled={busy || full || game.coins < s.freeze_price}
                    onClick={async () => { if (await act(() => buyItem("freeze"))) track("shop_bought", { item: "freeze" }); }}>
              {full ? "Запас полный" : `Купить за ${coinsText(s.freeze_price)}`}
            </button>
          </div>
          <h2>Куда тратить</h2>
          <p className="rulesNote">Цвет акцента всего приложения, обои, рамки аватара, стиль ника, титулы и эффекты обложки — во вкладке «Оформление». Предметы можно примерить до покупки.</p>
          <div className="freezeRow">
            <Link href="/me?tab=look" scroll={false} className="gb primary"><Icon name="palette" size={15} />Открыть оформление</Link>
            <Link href="/me?tab=gifts" scroll={false} className="gb"><Icon name="gift" size={15} />Подарки друзьям</Link>
          </div>
          <h2>Как заработать</h2>
          <table className="rulesTable"><tbody>{catalogue.rules.map((r) => <tr key={r.what}><td>{r.what}</td><td>{r.coins}</td></tr>)}</tbody></table>
          <p className="rulesNote">За одну и ту же задачу коины даются один раз.</p>
        </section>
        <section className="profileCard pointsLog">
          <h2>Последние начисления</h2>
          {game.log.length ? (
            <ol>
              {game.log.map((x, i) => (
                <li key={i}>
                  <span>{x.label}</span><small>{new Date(x.at).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</small>
                  <b className={x.coins < 0 ? "spent" : ""}>{x.coins > 0 ? `+${x.coins}` : `−${-x.coins}`}</b>
                </li>
              ))}
            </ol>
          ) : <p>Реши первую задачу — здесь появятся начисления.</p>}
        </section>
      </div>
    </section>
  );
}
