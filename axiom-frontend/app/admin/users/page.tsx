"use client";

import Link from "next/link";
import { useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { Button, Notice, TextField } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

type UserRow = { id: string; email: string | null; vk: boolean; created_at: string; blocked: boolean; staff_role: string | null };
type UserCard = UserRow & {
  grade: number | null;
  timezone: string;
  parental_consent_given: boolean;
  parental_consent_at: string | null;
  consent_version: string | null;
  reminders_enabled: boolean;
  last_activity: string | null;
  counts: Record<string, number>;
  classes: string[];
  experiment_group: "full" | "control";
  experiment_assigned_at: string | null;
};

const GROUP_LABEL = { full: "полный функционал", control: "контрольная (без помощи)" } as const;

const COUNT_LABEL: Record<string, string> = {
  attempts: "ответов", mistakes: "ошибок в журнале", knowledge: "тем в карте", learning_sessions: "занятий",
  oge_submissions: "решений части 2", chat_sessions: "диалогов с ассистентом", chat_messages: "сообщений в диалогах",
  avatars: "картинка аватара", feedback: "отзывов", class_memberships: "классов", analytics_events: "событий", xp_events: "начислений XP",
  diagnostic_sessions: "диагностик", rhythm_pauses: "пауз", practice_attempts: "ответов в практике",
  user_actions: "действий в журнале",
};

const date = (s: string | null) => (s ? new Date(s).toLocaleString("ru-RU") : "—");

/**
 * Ученики и запросы по данным (только владелец, docs/architecture/admin-panel.md §6.5): поиск по точной почте, VK ID
 * или id; выгрузка данных, удаление по запросу, блокировка, сброс пароля. Ответы и переписка — только в выгрузке.
 */
export default function UsersPage() {
  return (
    <AdminShell title="Ученики" permission="users.manage">
      <Users />
    </AdminShell>
  );
}

function Users() {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<UserRow[] | null>(null);
  const [card, setCard] = useState<UserCard | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function search(e: React.FormEvent) {
    e.preventDefault();
    setCard(null);
    setMessage(null);
    setRows(await apiFetch<UserRow[]>(`/api/v1/admin/users?q=${encodeURIComponent(q.trim())}`).catch(() => []));
  }

  async function open(id: string) {
    setMessage(null);
    setCard(await apiFetch<UserCard>(`/api/v1/admin/users/${id}`));
  }

  async function run(action: () => Promise<unknown>, done: string, reload = true) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage({ ok: true, text: done });
      if (reload && card) await open(card.id);
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось" });
    } finally {
      setBusy(false);
    }
  }

  async function exportData(u: UserCard) {
    // Файл — через fetch с той же сессией (cookie + защитный заголовок), затем сохранение в браузере
    const data = await apiFetch<unknown>(`/api/v1/admin/users/${u.id}/export`);
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `axiom-data-${u.id.slice(0, 8)}.json` });
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="max-w-3xl space-y-5">
      <Notice>Запросы ученика или родителя о данных приходят на axiom-mvp@mail.ru. Ответить нужно в течение 10 рабочих дней.
        Каждое действие здесь пишется в журнал.</Notice>
      <form onSubmit={search} className="flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1">
          <TextField label="Точная почта, VK ID или id" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Button type="submit" disabled={q.trim().length < 3}>Найти</Button>
      </form>

      {rows?.length === 0 && <p className="text-sm text-muted">Не найдено. Поиск только по точной почте.</p>}
      {rows && rows.length > 0 && !card && (
        <ul className="divide-y divide-hairline rounded-card border border-hairline bg-card">
          {rows.map((u) => (
            <li key={u.id}>
              <button type="button" onClick={() => open(u.id)} className="focus-ring flex w-full justify-between gap-2 px-4 py-3 text-left text-sm hover:bg-paper">
                <span className="font-mono text-ink">{u.email ?? "вход через VK ID"}</span>
                <span className="text-muted">{u.staff_role ? "сотрудник · " : ""}{u.blocked ? "заблокирован · " : ""}с {date(u.created_at)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {message && <p role="status" className={`text-sm ${message.ok ? "text-teal" : "text-brick"}`}>{message.text}</p>}

      {card && (
        <section className="space-y-4 rounded-card border border-hairline bg-card p-4">
          <div>
            <p className="font-mono text-ink">{card.email ?? "вход через VK ID"}</p>
            <p className="mt-1 text-sm text-muted">
              Регистрация {date(card.created_at)} · {card.grade ? `${card.grade} класс · ` : ""}последний ответ {date(card.last_activity)}
            </p>
            <p className="text-sm text-muted">
              Согласие: {card.parental_consent_given ? `дано ${date(card.parental_consent_at)}` : "нет"}
              {card.consent_version ? ` · редакция ${card.consent_version}` : " · до публикации документов"}
            </p>
            {card.classes.length > 0 && <p className="text-sm text-muted">Классы: {card.classes.join(", ")}</p>}
            <p className="text-sm text-muted">
              Группа эксперимента: <span className="text-ink">{GROUP_LABEL[card.experiment_group]}</span>
              {card.experiment_assigned_at ? ` · с ${date(card.experiment_assigned_at)}` : " · до эксперимента"}
            </p>
            {card.staff_role && <p className="text-sm text-muted">Сотрудник. Роль меняется в разделе «Сотрудники».</p>}
            {card.blocked && <p className="text-sm text-brick">Вход заблокирован.</p>}
          </div>
          <p className="text-sm text-ink">
            {Object.entries(card.counts).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${COUNT_LABEL[k] ?? k}`).join(" · ") || "Данных активности нет."}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link href={`/admin/actions?user=${card.id}`}
                  className="ui-button ui-button-secondary focus-ring inline-flex items-center justify-center rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper">
              Лента действий
            </Link>
            <Button variant="secondary" disabled={busy}
                    onClick={() => {
                      const to = card.experiment_group === "control" ? "full" : "control";
                      if (!confirm(`Перевести в группу «${GROUP_LABEL[to]}»? Смена попадёт в журнал.`)) return;
                      void run(() => apiFetch(`/api/v1/admin/users/${card.id}/group`, { method: "POST", body: JSON.stringify({ group: to }) }),
                               "Группа изменена.");
                    }}>
              {card.experiment_group === "control" ? "В полную группу" : "В контрольную группу"}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => run(() => exportData(card), "Файл с данными сохранён. Отправьте его заявителю.", false)}>
              Выгрузить данные
            </Button>
            {card.email && (
              <Button variant="secondary" disabled={busy}
                      onClick={() => run(() => apiFetch(`/api/v1/admin/users/${card.id}/password-reset`, { method: "POST" }), "Письмо со ссылкой на сброс пароля отправлено.")}>
                Отправить сброс пароля
              </Button>
            )}
            {card.blocked ? (
              <Button variant="secondary" disabled={busy}
                      onClick={() => run(() => apiFetch(`/api/v1/admin/users/${card.id}/unblock`, { method: "POST" }), "Вход разблокирован.")}>
                Разблокировать
              </Button>
            ) : (
              <Button variant="secondary" disabled={busy || !!card.staff_role} onClick={() => {
                const reason = window.prompt("Причина блокировки (видна в журнале):");
                if (reason && reason.trim().length >= 3) {
                  void run(() => apiFetch(`/api/v1/admin/users/${card.id}/block`, { method: "POST", body: JSON.stringify({ reason }) }),
                           "Вход заблокирован, открытые сессии закрыты.");
                }
              }}>Заблокировать вход</Button>
            )}
          </div>
          {!card.staff_role && <DeleteForm busy={busy} onDelete={(reason, password) => run(async () => {
            await apiFetch(`/api/v1/admin/users/${card.id}/delete`, { method: "POST", body: JSON.stringify({ reason, password }) });
            setCard(null);
            setRows(null);
          }, "Аккаунт и все данные удалены. Из резервных копий данные уйдут за 14 дней, сообщите это заявителю.", false)} />}
        </section>
      )}
    </div>
  );
}

function DeleteForm({ busy, onDelete }: { busy: boolean; onDelete: (reason: string, password: string) => void }) {
  const [reason, setReason] = useState("");
  const [password, setPassword] = useState("");
  return (
    <details className="rounded-md border border-brick/40 p-3 text-sm">
      <summary className="cursor-pointer font-medium text-brick">Удалить аккаунт по запросу</summary>
      <p className="mt-2 text-ink">Удалится всё: ответы, прогресс, переписка, отзывы. Вернуть будет нельзя. Сначала выгрузите данные, если их просили.</p>
      <div className="mt-2 space-y-2">
        <TextField label="Основание (например, «письмо родителя от 14.10»)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <TextField label="Ваш пароль" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <Button variant="secondary" disabled={busy || reason.trim().length < 3 || !password} onClick={() => onDelete(reason, password)}>
          Удалить навсегда
        </Button>
      </div>
    </details>
  );
}
