"use client";

import { useState } from "react";
import { MathText } from "@/components/MathText";
import { track } from "@/lib/analytics";
import type { TopicLesson } from "@/lib/learning";

/**
 * Тексты урока каталога Валентины (backend/data/lessons/catalog.json у неё) в занятии по карточкам:
 * вступление — перед первым заданием, теория и типичная ошибка — вместе с разбором навыка, итог — на экране итога.
 * Тексты готовые и проверенные, показываются как есть.
 */

export function LessonOpening({ lesson }: { lesson: TopicLesson }) {
  const [open, setOpen] = useState(false);
  const o = lesson.opening;
  if (!o) return null;
  return (
    <section aria-label="Зачем это нужно" className="mt-6 rounded-card border border-hairline bg-card p-5 text-sm text-ink">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Зачем это нужно</p>
      {lesson.goal && <p className="mt-2 text-muted"><MathText text={lesson.goal} /></p>}
      <p className="mt-3 leading-relaxed"><MathText text={o.situation} /></p>
      <p className="mt-2 font-medium leading-relaxed"><MathText text={o.question} /></p>
      {open ? (
        <div className="mt-3 rounded-lg bg-paper p-4">
          <p className="leading-relaxed"><MathText text={o.answer} /></p>
          {o.bridge && <p className="mt-2 leading-relaxed text-muted"><MathText text={o.bridge} /></p>}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => { setOpen(true); track("lesson_opening_revealed", { lesson_id: lesson.id }); }}
          className="focus-ring mt-3 text-sm font-semibold text-sigtext hover:underline"
        >
          Подумай и посмотри ответ
        </button>
      )}
      <p className="mt-4 text-xs text-muted">Сначала — короткий чек: 4 задания, чтобы понять, с чего начать.</p>
    </section>
  );
}

export function LessonIntro({ lesson }: { lesson: TopicLesson }) {
  if (!lesson.intro.length && !lesson.mistake) return null;
  return (
    <div className="mt-4 space-y-3 rounded-lg bg-paper p-4 text-sm text-ink">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">Урок: {lesson.title}</p>
      {lesson.intro.map((x, i) => (
        <div key={i}>
          {x.title && <p className="font-medium">{x.title}</p>}
          <p className="mt-1 leading-relaxed"><MathText text={x.text} /></p>
        </div>
      ))}
      {lesson.mistake && <LessonMistake text={lesson.mistake} />}
    </div>
  );
}

export function LessonMistake({ text }: { text: string }) {
  return (
    <div className="rounded-lg border border-hairline bg-card p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-amber">Типичная ошибка</p>
      <p className="mt-1 leading-relaxed"><MathText text={text} /></p>
    </div>
  );
}

export function LessonTakeaways({ lesson }: { lesson: TopicLesson }) {
  if (!lesson.summary.length) return null;
  return (
    <section aria-label="Главное из урока" className="mt-5 rounded-card border border-hairline bg-card p-5 text-sm text-ink">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Главное из урока · {lesson.title}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {lesson.summary.map((x, i) => <li key={i} className="leading-relaxed"><MathText text={x} /></li>)}
      </ul>
    </section>
  );
}
