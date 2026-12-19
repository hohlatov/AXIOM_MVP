"use client";

import Link from "next/link";
import { useEffect } from "react";
import { Icon } from "@/components/game/parts";

const LAST_KEY = "axiom:practice:last";
const TABS = [
  { href: "/practice", icon: "stack", title: "Тренажёр навыков", text: "цепочка от простого к сложному" },
  { href: "/oge", icon: "exam", title: "Варианты ОГЭ", text: "полный вариант и номера" },
];

/** Куда ведёт «Практика» в меню: вкладка, открытая в прошлый раз. */
export function lastPractice(): string {
  try {
    return localStorage.getItem(LAST_KEY) === "/oge" ? "/oge" : "/practice";
  } catch {
    return "/practice";
  }
}

/** Две вкладки раздела «Практика» — как у Валентины. */
export function PracticeTabs({ page }: { page: "/practice" | "/oge" }) {
  useEffect(() => { try { localStorage.setItem(LAST_KEY, page); } catch { /* приватный режим */ } }, [page]);
  return (
    <nav className="practiceTabs" aria-label="Практика">
      {TABS.map((t) => (
        <Link key={t.href} href={t.href} aria-current={t.href === page ? "page" : undefined} className={t.href === page ? "gb active" : "gb"}>
          <Icon name={t.icon} size={20} /><span><b>{t.title}</b><small>{t.text}</small></span>
        </Link>
      ))}
    </nav>
  );
}
