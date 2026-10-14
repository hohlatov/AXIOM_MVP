"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Logo } from "@/components/Logo";
import { Button, TextField } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

const ROLE_LABEL: Record<string, string> = { owner: "Владелец", team: "Команда", viewer: "Наблюдатель" };

/** Приглашение сотрудника: по ссылке из письма задаёт пароль (от 12 символов) и входит. Галочки ученика здесь нет. */
function Invite() {
  const token = useSearchParams().get("token") ?? "";
  const [info, setInfo] = useState<{ email: string; role: string } | null>(null);
  const [invalid, setInvalid] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!token) { setInvalid(true); return; }
    apiFetch<{ email: string; role: string }>(`/api/v1/staff/invite/${encodeURIComponent(token)}`)
      .then(setInfo).catch(() => setInvalid(true));
  }, [token]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < 12) { setError("Пароль — не короче 12 символов"); return; }
    if (password !== confirm) { setError("Пароли не совпадают"); return; }
    setBusy(true);
    try {
      await apiFetch("/api/v1/staff/invite/accept", { method: "POST", body: JSON.stringify({ token, password }) });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось — попробуйте ещё раз");
    } finally {
      setBusy(false);
    }
  }

  if (invalid) return <p className="text-sm text-ink">Приглашение недействительно или истекло — попросите прислать новое.</p>;
  if (!info) return null;
  if (done) {
    return (
      <div className="space-y-3 text-sm text-ink">
        <p>Пароль задан. Войдите с почтой <b>{info.email}</b>.</p>
        <Link href="/login" className="text-indigo underline">Войти</Link>
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-ink">
        Приглашение для <b>{info.email}</b>, роль — «{ROLE_LABEL[info.role] ?? info.role}». Задайте пароль для входа.
      </p>
      <TextField label="Пароль (от 12 символов)" type="password" autoComplete="new-password" value={password}
                 onChange={(e) => setPassword(e.target.value)} />
      <TextField label="Пароль ещё раз" type="password" autoComplete="new-password" value={confirm}
                 onChange={(e) => setConfirm(e.target.value)} />
      {error && <p className="text-sm text-brick">{error}</p>}
      <Button type="submit" disabled={busy} className="w-full">{busy ? "Сохраняем…" : "Задать пароль"}</Button>
    </form>
  );
}

export default function StaffInvitePage() {
  return (
    <div className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <Logo className="text-2xl" />
          <p className="mt-2 text-sm text-muted">Команда AXIOM</p>
        </div>
        <div className="rounded-card border border-hairline bg-card p-6">
          <Suspense fallback={null}><Invite /></Suspense>
        </div>
      </div>
    </div>
  );
}
