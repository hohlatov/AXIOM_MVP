"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { apiFetch } from "@/lib/api";

type Entry = {
  created_at: string;
  actor_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  details: Record<string, unknown> | null;
};

const ACTION: Record<string, string> = {
  "feedback.status": "Статус сообщения",
  "staff.invite": "Приглашение сотрудника",
  "staff.invite_accepted": "Сотрудник принял приглашение",
  "staff.grant": "Выдана роль",
  "staff.role": "Изменена роль",
  "staff.revoke": "Снята роль",
  "content.edit": "Правка задания",
  "content.create": "Создано задание (черновик)",
  "ai.setting": "Настройка ИИ",
  "content.revert": "Откат правки",
  "content.reapply": "Правка возвращена поверх банка",
  "content.disable": "Задание снято с выдачи",
  "content.enable": "Задание возвращено в выдачу",
  "users.view": "Открыта карточка ученика",
  "users.export": "Выгрузка данных ученика",
  "users.delete": "Удалён аккаунт по запросу",
  "users.block": "Вход заблокирован",
  "users.unblock": "Вход разблокирован",
  "users.password_reset": "Отправлен сброс пароля",
  "actions.view": "Просмотр действий учеников",
  "actions.export": "Выгрузка действий учеников",
  "users.group": "Смена группы эксперимента",
  "experiment.start": "Эксперимент запущен",
  "experiment.stop": "Эксперимент остановлен",
};

/** Журнал действий сотрудников (только владелец). Записи не правятся и не удаляются. */
export default function AuditPage() {
  return (
    <AdminShell title="Журнал действий" permission="audit.read">
      <Log />
    </AdminShell>
  );
}

function Log() {
  const [entries, setEntries] = useState<Entry[] | null>(null);
  useEffect(() => { apiFetch<Entry[]>("/api/v1/admin/audit").then(setEntries).catch(() => setEntries([])); }, []);
  if (!entries) return <Skeleton lines={4} />;
  if (entries.length === 0) return <p className="text-sm text-muted">Действий пока не было.</p>;
  return (
    <div className="overflow-x-auto rounded-card border border-hairline bg-card">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted">
          <tr><th className="px-3 py-2">Когда</th><th className="px-3">Кто</th><th className="px-3">Действие</th><th className="px-3">Подробности</th></tr>
        </thead>
        <tbody>
          {entries.map((e, i) => (
            <tr key={i} className="border-t border-hairline align-top">
              <td className="whitespace-nowrap px-3 py-2 font-mono text-xs">{new Date(e.created_at).toLocaleString("ru-RU")}</td>
              <td className="px-3 py-2 font-mono text-xs">{e.actor_email ?? "—"}</td>
              <td className="px-3 py-2">{ACTION[e.action] ?? e.action}</td>
              <td className="px-3 py-2 font-mono text-xs text-muted">
                {e.target_type ? `${e.target_type} ${e.target_id?.slice(0, 8) ?? ""}` : ""}
                {e.details ? ` ${JSON.stringify(e.details)}` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
