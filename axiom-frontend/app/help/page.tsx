import Link from "next/link";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { OPERATOR } from "@/lib/legal";

export const metadata: Metadata = { title: "Помощь · AXIOM" };

const FAQ: { q: string; a: ReactNode }[] = [
  {
    q: "С чего начать?",
    a: <>Зарегистрируйся и нажми кнопку на «Главной». Можно сначала пройти <Link href="/quiz" className="underline">прогноз за 10 минут</Link>.</>,
  },
  {
    q: "Забыл пароль",
    a: <>На странице входа нажми «Забыли пароль?». Придёт письмо со ссылкой.</>,
  },
  {
    q: "Зачем согласие родителя?",
    a: <>До 14 лет так требует закон. Подробнее в <Link href="/privacy" className="underline">политике</Link>.</>,
  },
  {
    q: "Как родителю получать отчёт?",
    a: <>Укажи почту родителя в «Профиле». Родитель подтвердит её и будет получать отчёт по воскресеньям.</>,
  },
  {
    q: "Учитель дал код или ссылку на класс",
    a: <>Открой ссылку или введи код в «Профиле». Учитель видит только сводку, без почты и ответов.</>,
  },
  {
    q: "Я учитель или репетитор. Как вести класс?",
    a: <>«Профиль» → «Класс» → кабинет учителя. Создайте класс и раздайте ссылку или QR-код.</>,
  },
  {
    q: "Что такое прогноз ОГЭ?",
    a: <>Сколько баллов ты набрал бы сейчас, по твоим ответам за 30 дней. Появляется после 10 заданий.</>,
  },
  {
    q: "Помощник или проверка ошиблись",
    a: <>Такое бывает. Нажми «Сообщить об ошибке» под ответом.</>,
  },
  {
    q: "Напоминания и письма",
    a: <>Включаются и выключаются в «Профиле». Письмо в «Спаме»? Отметь «Не спам».</>,
  },
  {
    q: "Как удалить аккаунт и данные?",
    a: <>В <Link href="/account" className="underline">«Профиле»</Link> внизу, кнопка «Удалить аккаунт».</>,
  },
];

/** Помощь: частые вопросы и контакты (docs/business/competitor-myaxiom.md, I13). Открыта без входа. */
export default function HelpPage() {
  return (
    <div className="min-h-screen bg-dot-grid px-4 py-10">
      <article className="mx-auto max-w-3xl rounded-card border border-hairline bg-card p-6 sm:p-10">
        <Link href="/" className="inline-block focus-ring"><Logo className="text-xl" /></Link>
        <h1 className="mt-6 text-2xl font-semibold text-ink">Помощь</h1>
        <div className="mt-6 space-y-3">
          {FAQ.map((item) => (
            <details key={item.q} className="rounded-lg border border-hairline px-4 py-3">
              <summary className="cursor-pointer text-sm font-medium text-ink">{item.q}</summary>
              <p className="mt-2 text-sm leading-relaxed text-ink">{item.a}</p>
            </details>
          ))}
        </div>
        <h2 className="mt-8 text-base font-semibold text-ink">Не нашли ответ?</h2>
        <p className="mt-2 text-sm text-ink">
          Напишите на <a href={`mailto:${OPERATOR.email}`} className="underline">{OPERATOR.email}</a>, отвечаем в рабочие дни.
          Или нажмите «Сообщить о проблеме» в меню.
        </p>
        <p className="mt-8 border-t border-hairline pt-4 text-xs text-muted">
          <Link href="/privacy" className="underline">Политика обработки персональных данных</Link>
          {" · "}
          <Link href="/consent" className="underline">Согласие на обработку данных</Link>
        </p>
      </article>
    </div>
  );
}
