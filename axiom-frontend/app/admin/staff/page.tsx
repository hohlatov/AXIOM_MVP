"use client";

import { useCallback, useEffect, useState } from "react";
import { AdminShell, ROLE_LABEL, type StaffMe } from "@/components/AdminShell";
import { Skeleton } from "@/components/Skeleton";
import { Button, Notice, TextField } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

type Role = StaffMe["role"];
type Member = { user_id: string; email: string | null; role: Role; granted_at: string | null; from_env: boolean };
type Listing = { staff: Member[]; invites: { email: string; role: Role; expires_in_hours: number }[]; https_ready: boolean };

const ROLE_HINT: Record<Role, string> = {
  owner: "всё, включая учеников, сотрудников и журнал",
  team: "контент, сообщения, ИИ, метрики",
  viewer: "только метрики",
};

/** Сотрудники (только владелец): пригласить по почте, сменить или снять роль. Каждое действие — в журнал. */
export default function StaffPage() {
  return (
    <AdminShell title="Сотрудники" permission="staff.manage">
      <Staff />
    </AdminShell>
  );
}

function Staff() {
  const [data, setData] = useState<Listing | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("team");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => setData(await apiFetch<Listing>("/api/v1/admin/staff")), []);
  useEffect(() => { void load(); }, [load]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    try {
      setMessage({ ok: true, text: await action() });
      await load();
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось" });
    } finally {
      setBusy(false);
    }
  }

  function invite(e: React.FormEvent) {
    e.preventDefault();
    void run(async () => {
      const r = await apiFetch<{ status: string; mail_sent?: boolean }>("/api/v1/admin/staff", {
        method: "POST", body: JSON.stringify({ email, role, password: role === "owner" ? password : undefined }),
      });
      setEmail("");
      setPassword("");
      if (r.status === "granted") return "Аккаунт уже был — роль выдана.";
      return r.mail_sent ? "Приглашение отправлено на почту (ссылка на 48 часов)." : "Приглашение создано, но письмо не ушло — проверьте почту на сервере.";
    });
  }

  if (!data) return <Skeleton lines={4} />;
  return (
    <div className="max-w-3xl space-y-6">
      {!data.https_ready && (
        <Notice>Сайт пока открыт по HTTP: выдавать права нельзя, иначе пароль сотрудника пойдёт по сети открытым текстом.
          Приглашения заработают после подключения домена и HTTPS.</Notice>
      )}

      <section className="rounded-card border border-hairline bg-card p-4">
        <h2 className="font-semibold text-ink">Пригласить</h2>
        <form onSubmit={invite} className="mt-3 space-y-3">
          <TextField label="Почта" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <fieldset className="space-y-1.5 text-sm">
            <legend className="mb-1 font-medium text-ink">Роль</legend>
            {(["team", "viewer", "owner"] as Role[]).map((r) => (
              <label key={r} className="flex cursor-pointer items-start gap-2 text-ink">
                <input type="radio" name="role" checked={role === r} onChange={() => setRole(r)} className="mt-0.5 focus-ring" />
                <span><b>{ROLE_LABEL[r]}</b> — {ROLE_HINT[r]}</span>
              </label>
            ))}
          </fieldset>
          {role === "owner" && (
            <TextField label="Ваш пароль — подтверждение для роли «Владелец»" type="password" value={password}
                       onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          )}
          <Button type="submit" disabled={busy || !data.https_ready || !email}>Пригласить</Button>
        </form>
        {message && <p role="status" className={`mt-3 text-sm ${message.ok ? "text-teal" : "text-brick"}`}>{message.text}</p>}
      </section>

      <section>
        <h2 className="font-semibold text-ink">Команда</h2>
        <ul className="mt-2 divide-y divide-hairline rounded-card border border-hairline bg-card">
          {data.staff.map((m) => (
            <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
              <span>
                <span className="font-mono text-ink">{m.email}</span>
                <span className="ml-2 text-muted">{ROLE_LABEL[m.role]}{m.from_env ? " · из ADMIN_EMAILS" : ""}</span>
              </span>
              {!m.from_env && (
                <span className="flex gap-2">
                  <select aria-label={`Роль ${m.email}`} value={m.role} disabled={busy || !data.https_ready || m.role === "owner"}
                          onChange={(e) => void run(async () => {
                            await apiFetch(`/api/v1/admin/staff/${m.user_id}`, { method: "PATCH", body: JSON.stringify({ role: e.target.value }) });
                            return "Роль изменена.";
                          })}
                          className="rounded-md border border-hairline bg-card px-2 py-1 text-sm focus-ring">
                    {(["team", "viewer", "owner"] as Role[]).map((r) => <option key={r} value={r} disabled={r === "owner"}>{ROLE_LABEL[r]}</option>)}
                  </select>
                  <Button variant="secondary" disabled={busy} onClick={() => {
                    if (!window.confirm(`Снять роль с ${m.email}? Сессии сотрудника сразу закроются.`)) return;
                    void run(async () => {
                      await apiFetch(`/api/v1/admin/staff/${m.user_id}`, { method: "DELETE" });
                      return "Роль снята, сессии закрыты.";
                    });
                  }}>Снять роль</Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      </section>

      {data.invites.length > 0 && (
        <section>
          <h2 className="font-semibold text-ink">Ждут ответа</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {data.invites.map((i) => (
              <li key={i.email} className="text-ink">
                <span className="font-mono">{i.email}</span> — {ROLE_LABEL[i.role]}, ссылка действует ещё {i.expires_in_hours} ч
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
