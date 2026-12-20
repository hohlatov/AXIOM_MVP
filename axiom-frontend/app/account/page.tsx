"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { Button, TextField } from "@/components/ui";
import { ClassCard } from "@/components/ClassCard";
import { FeedbackButton } from "@/components/FeedbackButton";
import { InviteCard } from "@/components/InviteCard";
import { ParentCard } from "@/components/ParentCard";
import { RemindersCard } from "@/components/RemindersCard";
import { RhythmCard } from "@/components/RhythmCard";
import { ThemePicker } from "@/components/ThemeToggle";
import { ProfileTabs } from "@/components/game/ProfileTabs";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth, useRequireAuth } from "@/lib/auth";
import { clearPhotos } from "@/lib/photos";
import type { Rhythm } from "@/lib/progress";

const CONFIRM_WORD = "УДАЛИТЬ";

/**
 * Настройки профиля (соседняя вкладка с «Моей страницей», /me): всё, что нужно один раз или изредка, — класс,
 * отчёт родителю, напоминания, ритм недели, «пригласить друга», а ещё выход, помощь и тема (на телефоне меню слева нет).
 * Внизу — аккаунт и удаление по запросу (152-ФЗ, отзыв согласия): защитное слово от случайного нажатия и пароль от
 * чужих рук; без пароля — только у вошедших через VK ID.
 */
export default function AccountPage() {
  const { user, loading } = useRequireAuth();
  const { deleteAccount, logout } = useAuth();
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const loadRhythm = useCallback(() => {
    apiFetch<Rhythm>("/api/v1/progress/rhythm").then(setRhythm).catch(() => setRhythm(null));
  }, []);
  useEffect(() => { if (user) loadRhythm(); }, [user, loadRhythm]);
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
      await clearPhotos(user!.id);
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
      <div className="profilePage"><ProfileTabs active="settings" /></div>
      <div className="mt-5 max-w-4xl">
        <h1 className="font-display text-[28px] font-bold leading-tight text-ink">Настройки</h1>

        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 [&>*]:min-w-0 [&_input]:max-w-full">
          <div id="class" className="scroll-mt-20"><ClassCard /></div>
          <ParentCard />
          <RemindersCard />
          <InviteCard />
        </div>
        {rhythm && <div className="mt-3"><RhythmCard rhythm={rhythm} onChanged={loadRhythm} /></div>}
        <p className="mt-3">
          <Link href="/goal" className="focus-ring inline-block rounded-md py-2 text-base text-sigtext underline-offset-4 hover:underline">
            Изменить цель: оценку и дни занятий
          </Link>
        </p>

        <section aria-label="Ещё" className="mt-6 overflow-hidden rounded-card border border-hairline bg-card">
          {user.staff_role && (
            <Link href="/admin" className="focus-ring flex min-h-14 items-center border-b border-hairline px-4 text-base text-ink hover:bg-paper">Админка</Link>
          )}
          <Link href="/help" className="focus-ring flex min-h-14 items-center border-b border-hairline px-4 text-base text-ink hover:bg-paper">Помощь и вопросы</Link>
          <div className="flex min-h-14 flex-wrap items-center justify-between gap-3 border-b border-hairline px-4 py-2">
            <span className="text-base text-ink">Тема оформления</span>
            <ThemePicker />
          </div>
          <div className="flex min-h-14 items-center border-b border-hairline px-4"><FeedbackButton /></div>
          <button onClick={logout} className="focus-ring flex min-h-14 w-full items-center px-4 text-left text-base text-brick hover:bg-paper">Выйти</button>
        </section>

        <h2 className="mt-8 text-lg font-semibold text-ink">Аккаунт и данные</h2>
        <section className="mt-3 rounded-card border border-hairline bg-card p-5 text-sm">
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
            Мы храним только то, что нужно для занятий и твоей страницы: адрес для входа, класс, цель, историю ответов, ник и
            оформление. Твои фото мы не получаем: они остаются на устройстве.
            Данные хранятся в России. Вопросы помощнику и решения проверяет модель GigaChat (Сбер), без почты и других данных аккаунта.
            Подробнее в{" "}
            <Link href="/privacy" className="underline">политике обработки персональных данных</Link>.
          </p>
        </section>

        <section aria-labelledby="delete-h" className="mt-8 rounded-card border border-brick/40 bg-card p-5">
          <h2 id="delete-h" className="font-semibold text-ink">Удалить аккаунт</h2>
          <p className="mt-2 text-sm text-ink leading-relaxed">
            Удалятся навсегда: путь и прогресс, карта навыков, все ответы и ошибки, опыт и уровень, твоя страница, коины и подарки, переписка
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
