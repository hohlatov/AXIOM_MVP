"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode } from "react";
import { useAuth, useHelpEnabled } from "@/lib/auth";
import { FeedbackButton } from "./FeedbackButton";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

/**
 * Каркас экранов ученика (docs/product/student-journeys.md; макет «новая главная», 16.10.2026):
 * четыре раздела простыми словами. На компьютере меню слева, на телефоне — панель внизу экрана с иконками и
 * подписями, как в привычных приложениях. Профиль (класс, родители, напоминания, аккаунт) — отдельно, справа вверху
 * на телефоне и внизу меню на компьютере.
 */
const NAV_ITEMS = [
  { href: "/path", label: "Главная", icon: HomeIcon, match: ["/path"] },
  { href: "/training", label: "Тренировка", icon: TargetIcon, match: ["/training", "/oge", "/skills"] },
  { href: "/mistakes", label: "Мои ошибки", icon: MistakesIcon, match: ["/mistakes"] },
  { href: "/assistant", label: "Помощник", icon: ChatIcon, match: ["/assistant"] },
];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "";
  const { user, logout } = useAuth();
  const help = useHelpEnabled();
  const isActive = (match: string[]) => match.some((m) => pathname === m || pathname.startsWith(`${m}/`));
  const profileActive = pathname.startsWith("/account");

  return (
    <div className="min-h-screen flex flex-col md:flex-row">
      {/* Телефон: шапка с логотипом и профилем */}
      <header className="md:hidden sticky top-0 z-30 flex h-14 items-center justify-between border-b border-hairline bg-card px-4">
        <Link href="/path" aria-label="AXIOM, на главную" className="focus-ring rounded-md"><Logo /></Link>
        <Link href="/account" aria-label="Профиль" aria-current={profileActive ? "page" : undefined}
              className={`focus-ring grid h-11 w-11 place-items-center rounded-full ${profileActive ? "bg-indigo-soft text-sigtext" : "bg-raised text-ink"}`}>
          <ProfileIcon />
        </Link>
      </header>

      <aside className="md:w-60 md:min-h-screen md:border-r border-hairline md:bg-card md:flex md:flex-col">
        <div className="hidden md:flex px-5 py-5 items-center justify-between">
          <Link href="/path" aria-label="AXIOM, на главную" className="focus-ring rounded-md"><Logo className="text-lg" /></Link>
        </div>
        <nav aria-label="Основная"
             className="fixed inset-x-0 bottom-0 z-30 grid h-[72px] grid-cols-4 border-t border-hairline bg-card pb-[env(safe-area-inset-bottom)]
                        md:static md:flex md:h-auto md:flex-col md:gap-1 md:border-t-0 md:bg-transparent md:px-3 md:pb-0">
          {NAV_ITEMS.filter(({ href }) => help || href !== "/assistant").map(({ href, label, icon: Icon, match }) => {
            const active = isActive(match);
            return (
              <Link key={href} href={href} aria-current={active ? "page" : undefined}
                    className={`focus-ring flex flex-col items-center justify-center gap-1 text-xs font-medium
                                md:flex-row md:justify-start md:gap-3 md:rounded-lg md:px-3 md:py-2.5 md:text-[15px] ${
                      active ? "text-sigtext md:bg-indigo-soft" : "text-muted hover:text-ink md:hover:bg-raised"}`}>
                <Icon />
                {label}
              </Link>
            );
          })}
          {user?.staff_role && (
            <Link href="/admin" className="focus-ring hidden md:flex rounded-lg px-3 py-2.5 text-[15px] font-medium text-muted hover:bg-raised hover:text-ink">
              Админка
            </Link>
          )}
        </nav>
        <div className="hidden md:block md:mt-auto px-3 py-4 border-t border-hairline space-y-1">
          <Link href="/account" aria-current={profileActive ? "page" : undefined}
                className={`focus-ring flex items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-medium ${
                  profileActive ? "bg-indigo-soft text-sigtext" : "text-muted hover:bg-raised hover:text-ink"}`}>
            <ProfileIcon />
            Профиль
          </Link>
          <div className="space-y-2 px-3 pt-2 text-sm">
            <div className="flex items-center gap-4">
              <Link href="/help" className="focus-ring font-medium text-muted hover:text-ink">Помощь</Link>
              <FeedbackButton />
            </div>
            <div className="flex items-center justify-between">
              <button onClick={logout} className="focus-ring font-medium text-brick hover:underline">Выйти</button>
              <ThemeToggle />
            </div>
          </div>
        </div>
      </aside>
      {/* снизу на телефоне — место под панель меню */}
      <main className="flex-1 px-4 pt-5 pb-28 md:px-10 md:py-10">{children}</main>
    </div>
  );
}

const iconProps = {
  width: 24, height: 24, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8,
  strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true,
};

function HomeIcon() {
  return <svg {...iconProps}><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" /></svg>;
}
function TargetIcon() {
  return <svg {...iconProps}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></svg>;
}
function MistakesIcon() {
  return <svg {...iconProps}><path d="M5 4h11l3 3v13H5z" /><path d="M9 10l6 6M15 10l-6 6" /></svg>;
}
function ChatIcon() {
  return <svg {...iconProps}><path d="M4 5h16v11H9l-5 4z" /></svg>;
}
export function ProfileIcon() {
  return <svg {...iconProps}><circle cx="12" cy="8" r="4" /><path d="M4 20c1.5-4 4.5-6 8-6s6.5 2 8 6" /></svg>;
}
