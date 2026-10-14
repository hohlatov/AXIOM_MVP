"use client";

import { useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { Button, TextField } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useAuth, useRequireAuth } from "@/lib/auth";

const CONFIRM_WORD = "УДАЛИТЬ";

/**
 * Аккаунт и данные ученика. Главное здесь — удаление аккаунта по запросу (152-ФЗ, отзыв согласия):
 * защитное слово от случайного нажатия и пароль от чужих рук; без пароля — только у вошедших через VK ID.
 */
export default function AccountPage() {
  const { user, loading } = useRequireAuth();
  const { deleteAccount } = useAuth();
  const [confirm, setConfirm] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (loading || !user) return null;

  const ready = confirm.trim().toUpperCase() === CONFIRM_WORD && (!user.has_password || password.length > 0);

  async function onDelete(e: React.FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(confirm, user!.has_password ? password : null);
      window.location.replace("/?deleted=1"); // полная перезагрузка: состояние приложения сбрасывается вместе с сессией
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.status === 429
            ? "Слишком много попыток. Попробуй через 15 минут."
            : err.message
          : "Не получилось удалить аккаунт. Проверь соединение и попробуй ещё раз."
      );
      setBusy(false);
    }
  }

  return (
    <Shell>
      <div className="max-w-xl">
        <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">Аккаунт</h1>

        <section className="mt-5 rounded-card border border-hairline bg-card p-5 text-sm">
          <dl className="space-y-2">
            <div className="flex gap-2">
              <dt className="text-muted">Вход:</dt>
              <dd className="font-mono text-ink">{user.email ?? "через VK ID"}</dd>
            </div>
            {user.grade && (
              <div className="flex gap-2">
                <dt className="text-muted">Класс:</dt>
                <dd className="text-ink">{user.grade}</dd>
              </div>
            )}
          </dl>
          <p className="mt-4 text-muted leading-relaxed">
            Мы храним только то, что нужно для занятий: адрес для входа, класс, цель и историю ответов.
            Данные хранятся в России. Вопросы ассистенту и решения проверяет языковая модель GigaChat (Сбер) —
            без адреса почты и других данных аккаунта. Подробнее — в{" "}
            <Link href="/privacy" className="underline">политике обработки персональных данных</Link>.
          </p>
        </section>

        <section aria-labelledby="delete-h" className="mt-8 rounded-card border border-brick/40 bg-card p-5">
          <h2 id="delete-h" className="font-semibold text-ink">Удалить аккаунт</h2>
          <p className="mt-2 text-sm text-ink leading-relaxed">
            Удалятся навсегда: путь и прогресс, карта навыков, все ответы и ошибки, опыт и уровень, переписка
            с ассистентом и обратная связь. Восстановить их будет нельзя.
          </p>
          <form onSubmit={onDelete} className="mt-4 space-y-4">
            <TextField
              label={`Чтобы подтвердить, напиши ${CONFIRM_WORD}`}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="off"
            />
            {user.has_password && (
              <TextField
                label="Пароль"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            )}
            {error && <p role="alert" className="text-sm text-brick">{error}</p>}
            <Button type="submit" variant="danger" disabled={!ready || busy}>
              {busy ? "Удаляем…" : "Удалить аккаунт навсегда"}
            </Button>
          </form>
        </section>
      </div>
    </Shell>
  );
}
