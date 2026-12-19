"use client";

import Link from "next/link";
import type { Game } from "@/lib/game";
import { Bar, Icon } from "./parts";

/** Задания дня на «Главной». */
export function QuestList({ game }: { game: Game }) {
  const bonus = game.quests_bonus;
  return (
    <section className="homeQuests" aria-label="Задания дня">
      <div className="homeSideTitle"><h3><Icon name="calendar" size={18} />Задания дня</h3><small>обновятся завтра</small></div>
      {game.quests.map((q) => (
        <Link key={q.id} href={q.href} className={q.done ? "gb quest done" : "gb quest"}>
          <span className="questCheck">{q.done && <Icon name="check" size={16} />}</span>
          <span className="questBody"><b>{q.title}</b><small>{q.text}</small><Bar small value={q.value} max={q.target} label={q.title} /></span>
          <span className="questReward">+{q.coins}<small>{q.done ? "готово" : `${q.value}/${q.target}`}</small></span>
        </Link>
      ))}
      <div className={bonus.done ? "questBonus done" : "questBonus"}>
        <Icon name="gift" size={18} /><span>{bonus.done ? "Бонус за все задания получен" : "Выполни все три — бонус"}</span><b>+{bonus.coins}</b>
      </div>
    </section>
  );
}
