"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { PENDING_JOIN_KEY } from "@/components/ClassCard";
import { Logo } from "@/components/Logo";
import { useAuth } from "@/lib/auth";

/**
 * Ссылка-приглашение учителя (growth-features A3): /join?code=…. Код запоминаем в браузере; вошедшего ученика
 * сразу ведём в профиль — карточка класса подставит код. Новичок регистрируется, а главная покажет приглашение.
 */
function Join() {
  const code = (useSearchParams().get("code") ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);
  const { user, loading } = useAuth();
  const router = useRouter();
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!code) return;
    try { localStorage.setItem(PENDING_JOIN_KEY, code); } catch { /* без хранилища — код введут руками */ }
    setSaved(true);
  }, [code]);

  useEffect(() => {
    if (saved && !loading && user) router.replace("/account#class")   // карточка «Класс» — в профиле;
  }, [saved, loading, user, router]);

  if (!code) return <p className="text-sm text-ink">В ссылке нет кода класса. Попросите учителя прислать её ещё раз.</p>;
  if (loading || user) return <p className="text-sm text-muted">Открываем…</p>;
  return (
    <div className="space-y-4 text-sm text-ink">
      <p>Учитель приглашает тебя в класс в AXIOM, это подготовка к ОГЭ по математике. Код класса: <b className="font-mono">{code}</b>.</p>
      <p>Зарегистрируйся или войди. Потом останется написать, как тебя показать учителю.</p>
      <div className="flex flex-wrap gap-3">
        <Link href="/register" className="ui-button ui-button-primary focus-ring rounded-lg bg-indigo px-4 py-2 font-medium text-onprimary">Зарегистрироваться</Link>
        <Link href="/login" className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-4 py-2 font-medium text-ink">Войти</Link>
      </div>
    </div>
  );
}

export default function JoinPage() {
  return (
    <div className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center"><Logo className="text-2xl" /></div>
        <div className="rounded-card border border-hairline bg-card p-6"><Suspense fallback={null}><Join /></Suspense></div>
      </div>
    </div>
  );
}
