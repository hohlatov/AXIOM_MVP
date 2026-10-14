"use client";

import Link from "next/link";
import { ADMIN_SECTIONS, AdminShell, useStaff } from "@/components/AdminShell";

const DESCRIPTION: Record<string, string> = {
  "/admin/metrics": "Воронка, возврат, кривая обучения, ошибки и темы — только агрегаты.",
  "/admin/feedback": "Сообщения учеников об ошибках в заданиях и в ответах ассистента.",
  "/admin/content": "Найти задание, исправить ответ, условие или разбор, снять с выдачи.",
  "/admin/staff": "Пригласить сотрудника, сменить или снять роль.",
  "/admin/audit": "Кто из сотрудников что и когда сделал.",
};

/** Главная админки: разделы, доступные роли. Обзор с цифрами — шаг 4 (docs/architecture/admin-panel.md §6.1). */
export default function AdminHome() {
  return (
    <AdminShell title="Админка">
      <Sections />
    </AdminShell>
  );
}

function Sections() {
  const me = useStaff();
  const sections = ADMIN_SECTIONS.filter((s) => me?.permissions.includes(s.permission));
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      {sections.map((s) => (
        <li key={s.href}>
          <Link href={s.href} className="focus-ring block rounded-card border border-hairline bg-card p-4 hover:bg-paper">
            <span className="font-semibold text-ink">{s.label}</span>
            <span className="mt-1 block text-sm text-muted">{DESCRIPTION[s.href]}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
