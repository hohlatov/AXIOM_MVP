"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { Button, TextField } from "@/components/ui";
import { AchievementsCard } from "@/components/AchievementsCard";
import { ClassCard } from "@/components/ClassCard";
import { FeedbackButton } from "@/components/FeedbackButton";
import { InviteCard } from "@/components/InviteCard";
import { ParentCard } from "@/components/ParentCard";
import { RemindersCard } from "@/components/RemindersCard";
import { RhythmCard } from "@/components/RhythmCard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { XpBar } from "@/components/progress";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth, useRequireAuth } from "@/lib/auth";
import type { Progress, Rhythm } from "@/lib/progress";

const CONFIRM_WORD = "УДАЛИТЬ";

/**
 * Профиль (макет «новая главная», 16.10.2026): всё, что нужно один раз или изредка, — уровень и достижения, класс,
 * отчёт родителю, напоминания, ритм недели, «пригласить друга», а ещё выход, помощь и тема (на телефоне меню слева нет).
 * Внизу — аккаунт и удаление по запросу (152-ФЗ, отзыв согласия): защитное слово от случайного нажатия и пароль от
 * чужих рук; без пароля — только у вошедших через VK ID.
 */
export default function AccountPage() {
  const { user, loading } = useRequireAuth();
  const { deleteAccount, logout } = useAuth();
  const [progress, setProgress] = useState<Progress | null>(null);
  const [rhythm, setRhythm] = useState<Rhythm | null>(null);
  const loadProgress = useCallback(() => {
    apiFetch<Progress>("/api/v1/progress/me").then(setProgress).catch(() => setProgress(null));
    apiFetch<Rhythm>("/api/v1/progress/rhythm").then(setRhythm).catch(() => setRhythm(null));
  }, []);
  useEffect(() => { if (user) loadProgress(); }, [user, loadProgress]);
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
      <div className="mx-auto max-w-2xl">
        <h1 className="font-display text-[28px] font-bold leading-tight text-ink">Профиль</h1>

        {progress && (
          <section aria-label="Уровень" className="mt-5 flex items-center gap-4 rounded-card border border-hairline bg-card p-4">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-indigo-soft font-mono text-xl font-semibold text-sigtext">
              {progress.level}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-base font-semibold text-ink">Уровень {progress.level}{user.grade ? ` · ${user.grade} класс` : ""}</p>
              <div className="mt-1.5"><XpBar into={progress.xp_into_level} next={progress.xp_for_next_level} /></div>
            </div>
          </section>
        )}
        <AchievementsCard />

        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <div id="class" className="scroll-mt-20"><ClassCard /></div>
          <ParentCard />
          <RemindersCard />
          <InviteCard />
        </div>
        {rhythm && <div className="mt-3"><RhythmCard rhythm={rhythm} onChanged={loadProgress} /></div>}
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
          <div className="flex min-h-14 items-center justify-between gap-3 border-b border-hairline px-4">
            <span className="text-base text-ink">Тема оформления</span>
            <ThemeToggle />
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
