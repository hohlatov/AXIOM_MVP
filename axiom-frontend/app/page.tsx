"use client";

import { useEffect, useState } from "react";
import { trackLanding } from "@/lib/analytics";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { Notice } from "@/components/ui";
import { Logo } from "@/components/Logo";
import { SkillGraph } from "@/components/SkillGraph";
import { ThemeToggle } from "@/components/ThemeToggle";

const STEPS = [
  {
    title: "Получи свой путь",
    body: "7 тем ОГЭ по математике в нужном порядке. Короткая разметка за 10 минут покажет, с чего начать именно тебе.",
  },
  {
    title: "Занимайся по 20 минут",
    body: "Занятие подстраивается под твои ответы: не знаешь тему — начнём с разобранного примера, знаешь — подтвердишь за 3 задания.",
  },
  {
    title: "Разбирай ошибки сразу",
    body: "Если ошибка типичная, сразу скажем, в чём она. Через день дадим похожее задание, а через неделю — повторение темы.",
  },
];

export default function Home() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading || !user) return;
    router.replace("/path");
  }, [user, loading, router]);

  useEffect(() => {
    if (!loading && !user) trackLanding();
  }, [loading, user]);

  // После удаления аккаунта сюда ведёт /?deleted=1 — подтверждаем, что всё стёрто.
  const [deleted, setDeleted] = useState(false);
  useEffect(() => {
    setDeleted(new URLSearchParams(window.location.search).has("deleted"));
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper">
        <p className="text-sm text-muted">Загрузка…</p>
      </div>
    );
  }

  if (user) return null; // уже авторизован — эффект выше уводит на /path

  return (
    <div className="min-h-screen bg-paper">
      <header className="sticky top-0 z-40 border-b border-hairline bg-paper/90 backdrop-blur">
        <div className="mx-auto max-w-6xl px-4 h-14 flex items-center justify-between">
          <Link href="/" aria-label="AXIOM — на главную" className="focus-ring rounded-md">
            <Logo />
          </Link>
          <nav aria-label="Основная" className="flex items-center gap-1 sm:gap-2">
            <ThemeToggle />
            <Link
              href="/login"
              className="focus-ring grid min-h-11 place-items-center rounded-lg border border-hairline bg-card px-4 text-sm font-medium text-ink hover:bg-raised"
            >
              Войти
            </Link>
          </nav>
        </div>
      </header>

      <main>
        {deleted && (
          <div role="status" className="mx-auto max-w-6xl px-4 pt-4">
            <Notice>Аккаунт и все данные удалены. Если захочешь вернуться — просто зарегистрируйся заново.</Notice>
          </div>
        )}
        <section className="border-b border-hairline bg-dot-grid bg-[length:22px_22px]">
          <div className="mx-auto max-w-6xl px-4 py-12 md:py-20 grid gap-10 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-6">
              <p className="font-mono text-xs text-muted">ОГЭ · математика · 9 класс · бесплатно в бета-тесте</p>
              <h1 className="mt-3 font-display font-semibold text-[2rem] leading-[1.12] sm:text-5xl sm:leading-[1.08] tracking-[-0.02em] text-ink">
                Знай, где ты стоишь на&nbsp;ОГЭ.
                <br />
                <span className="text-sigtext">С точностью до навыка.</span>
              </h1>
              <p className="mt-5 text-lg text-muted max-w-xl leading-relaxed">
                Каждая попытка двигает твою карту навыков. AXIOM видит, что получается, а что нет, и
                ведёт по пути: что решать сегодня и что повторить.
              </p>
              <div className="mt-8 flex flex-col sm:flex-row gap-3">
                <Link
                  href="/quiz"
                  className="focus-ring grid min-h-12 place-items-center rounded-lg bg-indigo px-6 text-sm font-semibold text-onprimary hover:bg-indigo-hover"
                >
                  Узнать прогноз ОГЭ за 10 минут
                </Link>
                <Link
                  href="/register"
                  className="focus-ring grid min-h-12 place-items-center rounded-lg border border-hairline bg-card px-6 text-sm font-semibold text-ink hover:bg-raised"
                >
                  Начать бесплатно
                </Link>
                <Link
                  href="/login"
                  className="focus-ring grid min-h-12 place-items-center rounded-lg border border-hairline bg-card px-6 text-sm font-semibold text-ink hover:bg-raised"
                >
                  У меня уже есть аккаунт
                </Link>
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="rounded-card border border-hairline bg-card p-4 sm:p-5">
                <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                  <p className="text-sm font-medium text-ink">Карта навыков</p>
                  <p className="font-mono text-xs text-muted flex items-center gap-1.5">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-indigo" aria-hidden="true" />
                    пример · обновляется после каждой попытки
                  </p>
                </div>
                <div className="mt-2">
                  <SkillGraph />
                </div>
                <ul className="mt-3 space-y-1.5 font-mono text-[13px]" aria-label="Пример последних событий">
                  <li className="flex gap-3"><span className="text-muted">18:42</span><span className="text-sigtext">+6</span><span className="text-ink">Виета · верно со 2-й попытки</span></li>
                  <li className="flex gap-3"><span className="text-muted">18:40</span><span className="text-amber">±0</span><span className="text-ink">Виета · ошибка: знак суммы корней</span></li>
                  <li className="flex gap-3"><span className="text-muted">18:31</span><span className="text-sigtext">+4</span><span className="text-ink">Квадр. ур. · верно</span></li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        <div className="mx-auto max-w-6xl px-4 py-12">
          <section aria-labelledby="how-h">
            <h2 id="how-h" className="font-display font-semibold tracking-tight text-xl text-ink">Как это работает</h2>
            <ol className="mt-5 grid gap-4 sm:grid-cols-3">
              {STEPS.map((step, i) => (
                <li key={step.title} className="rounded-card border border-hairline bg-card p-5">
                  <p className="font-mono text-sm font-semibold text-sigtext">{String(i + 1).padStart(2, "0")}</p>
                  <p className="mt-2 text-sm font-semibold text-ink">{step.title}</p>
                  <p className="mt-1.5 text-sm text-muted leading-relaxed">{step.body}</p>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="who-h" className="mt-10">
            <h2 id="who-h" className="font-display font-semibold tracking-tight text-xl text-ink">Родителям и учителям</h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div className="rounded-card border border-hairline bg-card p-5">
                <p className="text-sm font-semibold text-ink">Родителям — отчёт раз в неделю</p>
                <p className="mt-1.5 text-sm text-muted leading-relaxed">
                  Ребёнок указывает вашу почту, вы подтверждаете — и по воскресеньям получаете короткое письмо: сколько
                  занимался, что освоил, прогноз ОГЭ и на что обратить внимание. Только учебные числа: ответы и переписку
                  ребёнка мы не пересылаем. Данные хранятся в России.
                </p>
              </div>
              <div className="rounded-card border border-hairline bg-card p-5">
                <p className="text-sm font-semibold text-ink">Учителям и репетиторам — бесплатный кабинет</p>
                <p className="mt-1.5 text-sm text-muted leading-relaxed">
                  Создайте класс (или группу из одного-трёх учеников), раздайте ссылку или QR — ученики подключатся сами.
                  Тепловая карта по 25 номерам ОГЭ, задания на дом со сроком и сводка на почту по понедельникам.
                  Кабинет откроется после регистрации — раздел «Путь» → «Класс».
                </p>
              </div>
            </div>
          </section>

          <section className="mt-8">
            <Notice>
              Честно о статусе: AXIOM в пилоте. Путь, занятия, карта навыков и разбор ошибок работают от твоих реальных
              ответов. ИИ-ассистент и предварительная проверка решений части 2 работают на модели GigaChat — это
              подсказка, а не оценка экзамена: модель может ошибаться.
            </Notice>
          </section>
        </div>
      </main>

      <footer className="border-t border-hairline">
        <div className="mx-auto max-w-6xl px-4 py-6 text-xs text-muted">
          AXIOM — учебный проект, подготовка к ОГЭ. Для учеников младше 14 лет требуется согласие
          родителя или законного представителя.{" "}
          <Link href="/privacy" className="underline">Политика обработки персональных данных</Link>
          {" · "}
          <Link href="/consent" className="underline">Согласие на обработку данных</Link>
          {" · "}
          <Link href="/help" className="underline">Помощь</Link>
        </div>
      </footer>
    </div>
  );
}
