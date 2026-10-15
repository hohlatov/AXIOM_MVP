"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode } from "react";
import { useAuth } from "@/lib/auth";
import { FeedbackButton } from "./FeedbackButton";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const NAV_ITEMS = [
  { href: "/path", label: "Путь" },
  { href: "/oge", label: "Варианты ОГЭ" },
  { href: "/mistakes", label: "Ошибки" },
  { href: "/skills", label: "Навыки" },
  { href: "/assistant", label: "Ассистент" },
];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <div className="min-h-screen flex flex-col md:flex-row">
      <aside className="md:w-56 md:min-h-screen border-b md:border-b-0 md:border-r border-hairline bg-card flex flex-col">
        <div className="px-5 py-5 flex items-center justify-between">
          <Logo className="text-lg" />
          <ThemeToggle className="md:hidden" />
        </div>
        <nav aria-label="Основная" className="flex md:flex-col px-3 pb-3 md:pb-0 gap-1 overflow-x-auto">
          {[...NAV_ITEMS, ...(user?.staff_role ? [{ href: "/admin", label: "Админка" }] : [])].map((item) => {
            const active = pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`focus-ring shrink-0 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-indigo-soft text-sigtext"
                    : "text-muted hover:bg-raised hover:text-ink"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="md:mt-auto px-5 py-4 border-t border-hairline space-y-2">
          <Link
            href="/account"
            className="focus-ring block font-mono text-xs text-muted truncate hover:text-ink"
            title="Аккаунт и данные"
          >
            {user?.email ?? "Аккаунт"}
          </Link>
          <div className="flex items-center gap-3">
            <button
              onClick={logout}
              className="focus-ring text-sm font-medium text-brick hover:underline"
            >
              Выйти
            </button>
            <FeedbackButton />
            <Link href="/help" className="focus-ring text-sm font-medium text-muted hover:text-ink">Помощь</Link>
            <ThemeToggle className="hidden md:grid ml-auto" />
          </div>
        </div>
      </aside>
      <main className="flex-1 px-4 py-6 md:px-10 md:py-10">{children}</main>
    </div>
  );
}
