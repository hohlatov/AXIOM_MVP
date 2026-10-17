import Link from "next/link";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { OPERATOR } from "@/lib/legal";

export const metadata: Metadata = { title: "Помощь · AXIOM" };

const FAQ: { q: string; a: ReactNode }[] = [
  {
    q: "С чего начать?",
    a: <>Зарегистрируйся, задай цель (оценку и дни занятий) и открой «Главную»: там одна кнопка «На сегодня», план недели и темы по порядку.
      Не знаешь свой уровень? Пройди <Link href="/quiz" className="underline">прогноз за 10 минут</Link>.</>,
  },
  {
    q: "Забыл пароль",
    a: <>На странице входа нажми «Забыли пароль?», придёт письмо со ссылкой. Если входил через VK ID, пароль не нужен, входи
      через VK.</>,
  },
  {
    q: "Зачем согласие родителя?",
    a: <>Ученикам младше 14 лет регистрироваться может только родитель или законный представитель, так требует закон о
      персональных данных. Что мы храним и зачем, написано в <Link href="/privacy" className="underline">политике</Link>.</>,
  },
  {
    q: "Как родителю получать отчёт?",
    a: <>В «Профиле», в карточке «Отчёт родителю», укажи почту родителя. Родитель подтвердит её по ссылке из письма и по
      воскресеньям будет получать короткий отчёт: дни занятий, освоенные номера, прогноз. Ответы и переписка в отчёт не входят.</>,
  },
  {
    q: "Учитель дал код или ссылку на класс",
    a: <>Открой ссылку или введи код в «Профиле», в карточке «Класс». Учитель видит только сводку по
      номерам ОГЭ, без почты, ответов и переписки. Выйти из класса можно в той же карточке.</>,
  },
  {
    q: "Я учитель или репетитор. Как вести класс?",
    a: <>После регистрации: «Профиль» → карточка «Класс» → кабинет учителя. Создайте класс, раздайте ссылку или QR, выдавайте
      варианты на дом; по понедельникам придёт сводка на почту.</>,
  },
  {
    q: "Что такое прогноз ОГЭ и насколько ему верить?",
    a: <>Это оценка первичных баллов по твоим решениям за 30 дней. Она появляется после 10 решённых заданий и становится
      точнее с каждым вариантом. Это ориентир по тренировке, а не результат экзамена.</>,
  },
  {
    q: "Ассистент или проверка решения ошиблись",
    a: <>ИИ-ассистент и предварительная проверка части 2 работают на модели GigaChat и могут ошибаться. Нажми «Сообщить об
      ошибке» под ответом или заданием. Мы читаем каждое сообщение.</>,
  },
  {
    q: "Напоминания и письма",
    a: <>Напоминание о «Пятиминутке» включается в «Профиле»: в выбранный час и только в дни занятий. Отписаться можно там же
      или по ссылке в письме. Если письмо попало в «Спам», отметь «Не спам».</>,
  },
  {
    q: "Как удалить аккаунт и данные?",
    a: <>В <Link href="/account" className="underline">«Профиле»</Link> внизу есть «Удалить аккаунт». Данные удаляются сразу,
      из резервных копий за 14 дней. Можно и письмом на {OPERATOR.email}.</>,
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
