import Link from "next/link";
import type { ReactNode } from "react";
import { OPERATOR } from "@/lib/legal";

const CARD = "rounded-card border border-hairline bg-card p-5";

/** Раздел главной: заголовок и содержимое под ним. */
export function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="mt-12 first:mt-0">
      <h2 id={id} className="font-display font-semibold tracking-tight text-xl text-ink">{title}</h2>
      {children}
    </section>
  );
}

// По мотивам интервью с учениками (docs/PRD.md, §1). Отвечаем только тем, что в сервисе уже есть.
const WORRIES = [
  {
    quote: "Открываю сборник, и опускаются руки",
    answer: "Не нужно решать всё подряд. Покажем одну тему, с которой начать сегодня.",
  },
  {
    quote: "План был, но я его бросил",
    answer: "Выбери от 2 до 4 занятий в неделю. Пропустил день – продолжишь с того же места.",
  },
  {
    quote: "Написано «неверно», а почему – непонятно",
    answer: "Многие частые ошибки узнаём и сразу объясняем. В остальных поможем подсказками по шагам.",
  },
  {
    quote: "Не знаю, на сколько сдам",
    answer: "Реши 12 заданий без регистрации. Увидишь ориентир по баллам за первую часть и слабые номера.",
  },
];

export function Worries() {
  return (
    <Section id="worries-h" title="Знакомо?">
      <ul className="mt-5 grid gap-4 sm:grid-cols-2">
        {WORRIES.map((w) => (
          <li key={w.quote} className={CARD}>
            <p className="font-semibold text-ink">{w.quote}</p>
            <p className="mt-1.5 text-sm text-muted leading-relaxed">{w.answer}</p>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function WhoChecks() {
  return (
    <Section id="check-h" title="Кто проверяет ответы">
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div className={CARD}>
          <p className="text-sm font-semibold text-ink">Варианты ОГЭ – обычная программа</p>
          <p className="mt-1.5 text-sm text-muted leading-relaxed">
            В первой части варианта твой ответ с верным сравнивает не нейросеть, а программа по точным правилам. Запись
            «2,5» и «5/2» она считает одним числом.
          </p>
        </div>
        <div className={CARD}>
          <p className="text-sm font-semibold text-ink">Вторая часть и ответы словами – ИИ</p>
          <p className="mt-1.5 text-sm text-muted leading-relaxed">
            ИИ ставит предварительный балл за решения второй части, проверяет ответы словами в «Темах и теории» и отвечает
            на вопросы. Он может ошибиться, поэтому рядом есть кнопка «Сообщить об ошибке».
          </p>
        </div>
      </div>
    </Section>
  );
}

export function AboutUs() {
  return (
    <Section id="about-h" title="Команда AXIOM">
      <p className="mt-2 max-w-2xl text-muted leading-relaxed">
        Помогаем девятиклассникам подготовиться к ОГЭ по математике: спокойно, по шагам и без лишних заданий.
      </p>
      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <div className={CARD}>
          <p className="text-sm font-semibold text-ink">Зачем мы это делаем</p>
          <p className="mt-1.5 text-sm text-muted leading-relaxed">
            Готовиться трудно, когда нет плана и непонятен свой уровень. Мы хотим, чтобы каждый день было ясно, что решать
            дальше.
          </p>
        </div>
        <div className={CARD}>
          <p className="text-sm font-semibold text-ink">Говорим честно</p>
          <p className="mt-1.5 text-sm text-muted leading-relaxed">
            Баллов не обещаем. Показываем, что уже получается и что подтянуть до экзамена.
          </p>
        </div>
        <div className={CARD}>
          <p className="text-sm font-semibold text-ink">Становимся лучше с тобой</p>
          <p className="mt-1.5 text-sm text-muted leading-relaxed">
            Проект молодой, идёт бета-тест. Нашёл ошибку или есть идея – напиши на{" "}
            <a href={`mailto:${OPERATOR.email}`} className="underline">{OPERATOR.email}</a>.
          </p>
        </div>
      </div>
      <p className="mt-4 text-sm text-muted">
        Данные хранятся в России, подробности – в <Link href="/privacy" className="underline">политике</Link>.
      </p>
    </Section>
  );
}
