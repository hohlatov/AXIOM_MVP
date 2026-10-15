"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ADMIN_SECTIONS, AdminShell, useStaff } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { apiFetch } from "@/lib/api";

type Overview = {
  students?: { total: number; new_24h: number; new_7d: number; active_7d: number; parents_confirmed: number; referred: number };
  feedback_new?: { tasks: number; ai: number; general: number };
  ai_today?: { all: number; limit: number } & Record<string, number>;
  system?: {
    checks: Record<string, string>;
    backup: { file: string; size_kb: number; age_hours: number } | null;
    selfcheck: { checked_at: string; problems: string[] } | null;
    version: string | null;
  };
};

const AI_KIND: Record<string, string> = {
  oge_grade: "проверка части 2", chat: "ассистент", skill_check: "проверка навыков", theory: "теория", hint: "подсказки",
  together: "«Решаем вместе»",
};

/** Обзор (docs/architecture/admin-panel.md §6.1): главное на одном экране; блоки — по правам сотрудника. */
export default function AdminHome() {
  return (
    <AdminShell title="Обзор">
      <OverviewBody />
    </AdminShell>
  );
}

function OverviewBody() {
  const me = useStaff();
  const [data, setData] = useState<Overview | null>(null);
  useEffect(() => { apiFetch<Overview>("/api/v1/admin/overview").then(setData).catch(() => setData({})); }, []);
  if (!data) return <Skeleton lines={5} />;
  const sections = ADMIN_SECTIONS.filter((s) => s.href !== "/admin" && me?.permissions.includes(s.permission));
  const fb = data.feedback_new;
  const sys = data.system;
  const healthy = sys ? Object.values(sys.checks).every((v) => v === "ok") : true;
  return (
    <div className="max-w-4xl space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {data.students && (
          <Card title="Ученики">
            <Row label="Всего" value={data.students.total} />
            <Row label="Новых за сутки / неделю" value={`${data.students.new_24h} / ${data.students.new_7d}`} />
            <Row label="Занимались за неделю" value={data.students.active_7d} />
            <Row label="Родитель получает отчёт" value={data.students.parents_confirmed} />
            <Row label="Пришли по приглашению друга" value={data.students.referred} />
          </Card>
        )}
        {fb && (
          <Card title="Новые сообщения" link={{ href: "/admin/feedback", label: "Разобрать" }}>
            <Row label="Ошибки в заданиях" value={fb.tasks} warn={fb.tasks > 0} />
            <Row label="Ответы ассистента" value={fb.ai} warn={fb.ai > 0} />
            <Row label="Общие отзывы" value={fb.general} />
          </Card>
        )}
        {data.ai_today && (
          <Card title="ИИ сегодня">
            <Row label="Вызовов модели" value={`${data.ai_today.all} из ${data.ai_today.limit}`}
                 warn={data.ai_today.all > data.ai_today.limit * 0.8} />
            {Object.entries(AI_KIND).filter(([k]) => (data.ai_today?.[k] ?? 0) > 0).map(([k, label]) => (
              <Row key={k} label={label} value={data.ai_today?.[k] ?? 0} />
            ))}
          </Card>
        )}
        {sys && (
          <Card title="Система">
            <Row label="База и Redis" value={healthy ? "в порядке" : JSON.stringify(sys.checks)} warn={!healthy} />
            <Row label="Последний бэкап" value={sys.backup ? `${sys.backup.age_hours} ч назад · ${sys.backup.size_kb} КБ` : "нет данных"}
                 warn={!sys.backup || sys.backup.age_hours > 26} />
            <Row label="Самопроверка"
                 value={sys.selfcheck ? (sys.selfcheck.problems.length ? sys.selfcheck.problems.join("; ") : "всё в норме") : "нет данных"}
                 warn={!!sys.selfcheck?.problems.length} />
            <Row label="Версия" value={sys.version ?? "—"} />
          </Card>
        )}
      </div>
      <ul className="grid gap-2 sm:grid-cols-3">
        {sections.map((s) => (
          <li key={s.href}>
            <Link href={s.href} className="focus-ring block rounded-card border border-hairline bg-card px-4 py-3 text-sm font-medium text-ink hover:bg-paper">
              {s.label} →
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Card({ title, link, children }: { title: string; link?: { href: string; label: string }; children: ReactNode }) {
  return (
    <section className="rounded-card border border-hairline bg-card p-4">
      <div className="flex items-baseline justify-between">
        <h2 className="font-semibold text-ink">{title}</h2>
        {link && <Link href={link.href} className="text-sm text-sigtext hover:underline">{link.label}</Link>}
      </div>
      <div className="mt-2">{children}</div>
    </section>
  );
}

function Row({ label, value, warn }: { label: string; value: ReactNode; warn?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-t border-hairline py-1.5 text-sm first:border-t-0">
      <span className="text-ink">{label}</span>
      <span className={`font-mono ${warn ? "text-brick" : "text-ink"}`}>{value}</span>
    </div>
  );
}
