"use client";

import Link from "next/link";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import { calendarCells, coinsText, lastDays, plural, refreshGame, type Game } from "@/lib/game";
import { Cover } from "./Cover";
import { Icon } from "./parts";

const dayText = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString("ru-RU", { day: "numeric", month: "long" });

export function PageTab({ game, tryPrank, onStopTry }: { game: Game; tryPrank: string | null; onStopTry: () => void }) {
  const prank = tryPrank ?? game.prank?.effect_id ?? null;
  const unlocked = game.achievements.filter((a) => a.unlocked_at);
  const shown = game.profile.showcase.map((id) => unlocked.find((a) => a.id === id)).filter((a) => a !== undefined);
  const { coins, streak, totals } = game;
  const widgets: Record<string, [string, string | number, string]> = {
    level: ["star", game.level.level, `уровень · ${game.level.title}`],
    coins: ["coin", coins, `${plural(coins, "коин", "коина", "коинов")} · всего ${game.earned}`],
    streak: ["flame", streak.current, `${plural(streak.current, "день", "дня", "дней")} подряд · рекорд ${streak.best}`],
    tasks: ["check", totals.correct, `${plural(totals.correct, "задача решена", "задачи решено", "задач решено")} верно`],
    lessons: ["book", totals.lessons, plural(totals.lessons, "урок пройден", "урока пройдено", "уроков пройдено")],
    achievements: ["trophy", `${unlocked.length}/${game.achievements.length}`, "достижений открыто"],
    goal: ["target", game.goal ? `«${game.goal}»` : "—", "цель на ОГЭ"],
    numbers: ["grid", `${totals.numbers.length}/25`, "номеров ОГЭ решено верно"],
  };
  return (
    <>
      <Cover game={game} prank={prank} prankFrom={tryPrank ? "твой друг" : game.prank?.from}>
        <Link href="/me?tab=look" scroll={false} className="gb coverButton"><Icon name="palette" size={16} />Оформление</Link>
      </Cover>
      {prank && <PrankNotice game={game} trying={!!tryPrank} onStopTry={onStopTry} />}
      {game.stickers.length > 0 && (
        <div className="stickerShelf" role="group" aria-label="Подаренные стикеры" style={{ margin: 0 }}>
          {game.stickers.map((g) => (
            <div key={g.id} className="shelfSticker"><span aria-hidden="true">{g.item.emoji}</span><b>{g.item.caption}</b><small>от {g.from}</small></div>
          ))}
        </div>
      )}
      <section className="profileWidgets" aria-label="Коротко обо мне">
        {game.profile.widgets.filter((id) => widgets[id]).map((id) => {
          const [icon, value, label] = widgets[id];
          return <article key={id}><span className="widgetIcon"><Icon name={icon} size={19} /></span><b>{value}</b><small>{label}</small></article>;
        })}
      </section>
      <section className="profileCard">
        <div className="profileSectionTitle"><h2><Icon name="trophy" size={18} />Витрина</h2><Link href="/me?tab=achievements" scroll={false} className="gb">Все достижения</Link></div>
        <div className="showcaseRow">
          {[0, 1, 2].map((i) => {
            const a = shown[i];
            return a ? (
              <article key={i} className="showcaseItem"><span className="badge"><Icon name={a.icon} size={28} /></span><b>{a.title}</b><small>{a.text}</small></article>
            ) : (
              <Link key={i} href="/me?tab=achievements" scroll={false} className="gb showcaseItem empty" aria-label="Закрепить достижение">
                <span className="badge ghost"><Icon name="trophy" size={24} /></span>
                <small>{unlocked.length ? "Закрепи достижение звёздочкой" : "Здесь появятся твои достижения"}</small>
              </Link>
            );
          })}
        </div>
      </section>
      <div className="profileColumns"><Calendar game={game} /><CoinsChart game={game} /></div>
      <section className="profileCard numbersCard">
        <div className="profileSectionTitle"><h2><Icon name="grid" size={18} />Номера ОГЭ</h2><Link href="/practice" className="gb">К практике</Link></div>
        <div className="numbersGrid">
          {Array.from({ length: 25 }, (_, i) => i + 1).map((n) => {
            const done = totals.numbers.includes(n);
            return <Link key={n} href={`/oge?number=${n}`} aria-label={`Номер ${n}${done ? ", решён верно" : ""}`} className={`${done ? "done" : ""}${n >= 20 ? " part2" : ""}`}>{n}</Link>;
          })}
        </div>
        <p className="numbersHint">Номер подсвечивается после первого верного решения · 1–19 — первая часть, 20–25 — вторая.</p>
      </section>
    </>
  );
}

function PrankNotice({ game, trying, onStopTry }: { game: Game; trying: boolean; onStopTry: () => void }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const gift = game.prank;
  const until = gift?.expires_at ? `до ${new Date(gift.expires_at).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}` : "меньше часа";
  async function remove() {
    if (trying || !gift) { onStopTry(); return; }
    setBusy(true);
    setFailed(false);
    try {
      await apiFetch(`/api/v1/game/gifts/${gift.id}/dismiss`, { method: "POST" });
      await refreshGame();
    } catch { setFailed(true); } finally { setBusy(false); }
  }
  return (
    <div className="prankNotice" role="status" style={{ margin: 0 }}>
      <span aria-hidden="true">{trying ? "👀" : gift?.item.emoji}</span>
      <div>
        <b>{trying ? "Примерка пакости" : gift?.item.title}</b>
        <p>{failed ? "Не получилось снять. Проверь интернет и попробуй ещё раз." : trying ? "Так её увидит твой друг на своей странице." : `От ${gift?.from} · действует ${until}`}</p>
      </div>
      <button type="button" disabled={busy} onClick={remove}>{trying ? "Закончить примерку" : "Снять бесплатно"}</button>
    </div>
  );
}

function Calendar({ game }: { game: Game }) {
  const cells = calendarCells(game);
  const count = cells.filter((c) => c.kind.startsWith("l")).length;
  return (
    <section className="profileCard calendarCard">
      <div className="profileSectionTitle"><h2><Icon name="calendar" size={18} />Активность</h2><small>{count} {plural(count, "день", "дня", "дней")} за 12 недель</small></div>
      <div className="calendarWrap">
        <div className="calendarDays" aria-hidden="true">{["Пн", "", "Ср", "", "Пт", "", "Вс"].map((d, i) => <span key={i}>{d}</span>)}</div>
        <div className="calendarGrid" role="img" aria-label={`Активных дней за 12 недель: ${count}`}>
          {cells.map((c) => <i key={c.day} className={c.kind} title={`${dayText(c.day)}${c.kind === "frozen" ? " · заморозка" : c.coins ? ` · ${coinsText(c.coins)}` : ""}`} />)}
        </div>
      </div>
      <div className="calendarLegend" aria-hidden="true"><span>меньше</span><i /><i className="l1" /><i className="l2" /><i className="l3" /><span>больше</span></div>
    </section>
  );
}

function CoinsChart({ game }: { game: Game }) {
  const days = lastDays(game, 14);
  const max = Math.max(30, ...days.map((d) => d.coins)), total = days.reduce((s, d) => s + d.coins, 0);
  return (
    <section className="profileCard chartCard">
      <div className="profileSectionTitle"><h2><Icon name="chart" size={18} />Коины за 14 дней</h2><small>всего {total}</small></div>
      <div className="pointsChart" role="img" aria-label={`За 14 дней заработано ${coinsText(total)}`}>
        {days.map((d) => (
          <div key={d.day} className={d.day === game.today ? "today" : ""} title={`${dayText(d.day)} · ${coinsText(d.coins)}`}>
            <span className="barValue">{d.coins || ""}</span><i style={{ height: `${Math.max(d.coins ? 6 : 2, (78 * d.coins) / max)}%` }} /><small>{Number(d.day.slice(8))}</small>
          </div>
        ))}
      </div>
    </section>
  );
}
