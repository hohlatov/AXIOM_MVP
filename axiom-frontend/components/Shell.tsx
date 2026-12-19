"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { useAuth, useHelpEnabled } from "@/lib/auth";
import { useGame } from "@/lib/game";
import { GameLayer } from "./game/GameLayer";
import { lastPractice } from "./study/PracticeTabs";
import { Icon, NickName, Points, Streak, UserAvatar } from "./game/parts";

/**
 * Каркас экранов ученика — оболочка Валентины (components/AppNav.jsx): на компьютере меню слева, на планшете узкая
 * колонка с иконками, на телефоне — шапка и пять разделов внизу. Разделы тоже её. «Мои ошибки» открываются с главной и из
 * «Практики»; помощь, выход, тема и сообщение о проблеме — в «Профиль» → «Настройки».
 */
const SECTIONS = [
  { href: "/path", title: "Главная", icon: "home", match: ["/path", "/daily", "/placement"] },
  { href: "/lessons", title: "Уроки", icon: "book", match: ["/lessons", "/lesson"] },
  { href: "/practice", title: "Практика", icon: "target", match: ["/practice", "/oge", "/training", "/skills", "/mistakes"] },
  { href: "/assistant", title: "AI-помощник", short: "Помощник", icon: "sparkles", match: ["/assistant"] },
  { href: "/me", title: "Профиль", icon: "user", match: ["/me", "/account"] },
];
// контрольной группе эксперимента уроки и помощник закрыты и на сервере (docs/product/experiment-groups.md)
const HELP_SECTIONS = ["/lessons", "/assistant"];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "";
  const { user } = useAuth();
  const help = useHelpEnabled();
  const game = useGame();
  const [practice, setPractice] = useState("/practice");      // «Практика» открывает вкладку, где занимались в прошлый раз
  useEffect(() => setPractice(lastPractice()), [pathname]);
  const sections = SECTIONS.filter((s) => help || !HELP_SECTIONS.includes(s.href))
    .map((s) => ({ ...s, href: s.href === "/practice" ? practice : s.href, active: s.match.some((m) => pathname === m || pathname.startsWith(`${m}/`)) }));

  return (
    <div className="appShell">
      <GameLayer />
      <aside className="appSidebar">
        <Link href="/path" aria-label="AXIOM, на главную" className="navBrand"><b>AXIOM</b><span>ОГЭ по математике</span></Link>
        <nav className="navList" aria-label="Основная">
          {sections.map((s) => (
            <Link key={s.href} href={s.href} title={s.title} aria-current={s.active ? "page" : undefined} className={s.active ? "gb active" : "gb"}>
              <Icon name={s.icon} size={20} /><span>{s.title}</span>
            </Link>
          ))}
          {user?.staff_role && <Link href="/admin" title="Админка" className={pathname.startsWith("/admin") ? "gb active" : "gb"}><Icon name="list" size={20} /><span>Админка</span></Link>}
        </nav>
        {game && (
          <>
            <div className="navStats"><Streak game={game} word /><Points value={game.coins} /></div>
            <Link href="/me" className="navProfile" aria-label={`Моя страница: ${game.profile.nickname || "Ученик"}`}>
              <UserAvatar size={40} />
              <span><b><NickName /></b><small>Ур. {game.level.level} · {game.profile.title_text}</small></span>
            </Link>
          </>
        )}
      </aside>
      <header className="mobileTop">
        <Link href="/path" aria-label="AXIOM, на главную" className="navBrand"><b>AXIOM</b></Link>
        {game && (
          <div className="mobileTopStats">
            <Streak game={game} /><Points value={game.coins} />
            <Link href="/me" aria-label="Моя страница" className="navProfile compact"><UserAvatar size={32} /></Link>
          </div>
        )}
      </header>
      <main className="appMain">{children}</main>
      <nav className="mobileTabs" aria-label="Основная">
        {sections.map((s) => (
          <Link key={s.href} href={s.href} aria-current={s.active ? "page" : undefined} className={s.active ? "active" : ""}>
            <Icon name={s.icon} size={22} /><span>{s.short ?? s.title}</span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
