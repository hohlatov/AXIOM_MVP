"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { Notice } from "@/components/ui";

const STEPS = [
  {
    title: "Решай задания в тренажёре",
    body: "45 заданий по математике и русскому языку в стиле ОГЭ — с мгновенной проверкой и разбором ошибки.",
  },
  {
    title: "Смотри живую карту навыков",
    body: "После каждой попытки уровень владения темой обновляется у тебя на глазах — видно, что реально получается, а что ещё нет.",
  },
  {
    title: "Тренируйся там, где слабее",
    body: "Тренажёр сам предлагает следующее задание по самой слабой теме — не нужно гадать, что учить сегодня.",
  },
];

export default function Home() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading || !user) return;
    router.replace("/dashboard");
  }, [user, loading, router]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper">
        <p className="text-sm text-muted">Загрузка…</p>
      </div>
    );
  }

  if (user) return null; // уже авторизован — эффект выше уводит на /dashboard

  return (
    <div className="min-h-screen bg-paper">
      <header className="border-b border-hairline bg-card">
        <div className="mx-auto max-w-3xl px-4 py-5 flex items-center justify-between">
          <span className="font-display font-extrabold text-lg tracking-tight text-indigo">
            AXIOM
          </span>
          <div className="flex items-center gap-4">
            <Link href="/login" className="focus-ring text-sm font-medium text-ink hover:underline">
              Войти
            </Link>
            <Link
              href="/register"
              className="focus-ring rounded-lg bg-indigo px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-hover"
            >
              Зарегистрироваться
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-4 py-12">
        <section className="relative overflow-hidden rounded-card border border-hairline bg-card p-8 sm:p-10">
          <div className="absolute inset-0 bg-dot-grid opacity-40 pointer-events-none" />
          <div className="relative">
            <h1 className="font-display font-extrabold text-3xl sm:text-4xl text-ink leading-tight">
              Тренажёр для подготовки к ОГЭ с живой картой навыков
            </h1>
            <p className="mt-4 text-base text-muted leading-relaxed max-w-xl">
              Математика и русский язык, 9 класс. Решаешь задания — тренажёр видит,
              что получается, а что нет, и сам предлагает, что тренировать дальше.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                href="/register"
                className="focus-ring rounded-lg bg-indigo px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-hover"
              >
                Начать бесплатно
              </Link>
              <Link
                href="/login"
                className="focus-ring rounded-lg border border-hairline bg-white px-5 py-3 text-sm font-semibold text-ink hover:bg-paper"
              >
                У меня уже есть аккаунт
              </Link>
            </div>
          </div>
        </section>

        <section className="mt-10">
          <h2 className="font-display font-bold text-xl text-ink">Как это работает</h2>
          <div className="mt-5 grid gap-4 sm:grid-cols-3">
            {STEPS.map((step, i) => (
              <div key={step.title} className="rounded-card border border-hairline bg-card p-5">
                <p className="font-mono text-sm text-indigo font-semibold">{i + 1}</p>
                <p className="mt-2 text-sm font-semibold text-ink">{step.title}</p>
                <p className="mt-1.5 text-sm text-muted leading-relaxed">{step.body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mt-8">
          <Notice>
            Честно о статусе: диагностика и ИИ-ассистент сейчас работают в упрощённом
            режиме — мы активно их дорабатываем. Тренажёр и карта навыков уже полностью
            рабочие и обновляются от ваших реальных ответов.
          </Notice>
        </section>
      </main>

      <footer className="border-t border-hairline">
        <div className="mx-auto max-w-3xl px-4 py-6 text-xs text-muted">
          AXIOM — учебный проект, подготовка к ОГЭ. Персональные данные обрабатываются
          в соответствии с 152-ФЗ; для учеников младше 14 лет требуется согласие
          родителя или законного представителя.
        </div>
      </footer>
    </div>
  );
}
