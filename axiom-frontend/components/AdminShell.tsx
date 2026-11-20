"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { ApiError, apiFetch } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";

export type StaffMe = { role: "owner" | "team" | "viewer"; permissions: string[] };

/** Разделы админки; в меню — только те, на которые у сотрудника есть право (их же проверяет сервер). */
export const ADMIN_SECTIONS = [
  { href: "/admin", label: "Обзор", permission: "metrics.read" },
  { href: "/admin/metrics", label: "Метрики", permission: "metrics.read" },
  { href: "/admin/feedback", label: "Сообщения", permission: "feedback.read" },
  { href: "/admin/content", label: "Контент", permission: "content.edit" },
  { href: "/admin/ai", label: "ИИ", permission: "ai.settings" },
  { href: "/admin/users", label: "Ученики", permission: "users.manage" },
  { href: "/admin/actions", label: "Действия учеников", permission: "actions.read" },
  { href: "/admin/experiment", label: "Эксперимент", permission: "experiment.manage" },
  { href: "/admin/staff", label: "Сотрудники", permission: "staff.manage" },
  { href: "/admin/audit", label: "Журнал", permission: "audit.read" },
];

export const ROLE_LABEL: Record<StaffMe["role"], string> = { owner: "Владелец", team: "Команда", viewer: "Наблюдатель" };

const StaffContext = createContext<StaffMe | null>(null);
export const useStaff = () => useContext(StaffContext);

/**
 * Оболочка админки (docs/architecture/admin-panel.md): общий Shell, меню разделов по правам, проверка права страницы.
 * Без права — «Страница не найдена», как и ответ сервера (404): права решает сервер, интерфейс их только отражает.
 */
export function AdminShell({ permission, title, children }: { permission?: string; title: string; children: ReactNode }) {
  const { user, loading } = useRequireAuth();
  const pathname = usePathname();
  const [me, setMe] = useState<StaffMe | null>(null);
  const [denied, setDenied] = useState(false);

  useEffect(() => {
    if (!user) return;
    apiFetch<StaffMe>("/api/v1/admin/me")
      .then(setMe)
      .catch((e) => { if (e instanceof ApiError && e.status === 404) setDenied(true); });
  }, [user]);

  if (loading || !user) return null;
  if (denied || (me && permission && !me.permissions.includes(permission))) {
    return <Shell><h1 className="font-display text-2xl font-semibold text-ink">Страница не найдена</h1></Shell>;
  }
  if (!me) return <Shell><Skeleton lines={4} /></Shell>;

  const sections = ADMIN_SECTIONS.filter((s) => me.permissions.includes(s.permission));
  return (
    <Shell>
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">{title}</h1>
          <span className="font-mono text-xs text-muted">Админка · {ROLE_LABEL[me.role]}</span>
        </div>
        <nav aria-label="Разделы админки" className="mt-3 flex gap-1 overflow-x-auto border-b border-hairline">
          {sections.map((s) => {
            const active = pathname === s.href || (s.href !== "/admin" && pathname?.startsWith(`${s.href}/`));
            return (
              <Link key={s.href} href={s.href} aria-current={active ? "page" : undefined}
                    className={`focus-ring -mb-px shrink-0 border-b-2 px-3 py-2 text-sm font-medium ${
                      active ? "border-indigo text-sigtext" : "border-transparent text-muted hover:text-ink"}`}>
                {s.label}
              </Link>
            );
          })}
        </nav>
        <StaffContext.Provider value={me}>
          <div className="mt-5">{children}</div>
        </StaffContext.Provider>
      </div>
    </Shell>
  );
}
