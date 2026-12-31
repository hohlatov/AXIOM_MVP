"use client";

import { AnswerKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import { Button } from "@/components/ui";
import { hintSteps, type PracticeLesson, type PracticeTask } from "@/lib/practice";

/** Части карточки из банка Валентины, общие для занятия, журнала ошибок и «Пятиминутки». */

// как записать ответ, если в нём не одно число (её проверка понимает и другие записи)
const PLACEHOLDER: Record<string, string> = { number_set: "Например: -2; 3", interval: "Например: (-∞; 5]" };

/** Условие и рисунок. */
export function CardStatement({ card, className = "mt-3" }: { card: PracticeTask; className?: string }) {
  return (
    <>
      <p className={`${className} text-base leading-relaxed text-ink`}><MathText text={card.statement} /></p>
      {card.graph_spec && <PracticeVisual spec={card.graph_spec} />}
      {card.diagram && <PracticeVisual spec={card.diagram} />}
    </>
  );
}

/** Ответ ученика словами: у заданий с вариантами он прислан номером. */
export function chosenAnswer(card: PracticeTask, answer: string): string {
  const n = Number(answer.trim());
  if (!Number.isInteger(n) || n < 1) return answer;
  return card.options?.[n - 1] ?? (card.option_graphs?.[n - 1] ? `рисунок ${n}` : answer);
}

/** Вариант-рисунок, который выбрал ученик: по одному номеру свою ошибку не понять. */
export function ChosenPicture({ card, answer }: { card: PracticeTask; answer: string }) {
  const spec = card.option_graphs?.[Number(answer.trim()) - 1];
  return spec ? <div className="mt-2 max-w-sm"><PracticeVisual spec={spec} /></div> : null;
}

/** Варианты, клавиши и поле ответа. */
export function CardAnswer({ card, inputId, value, onChange, onSubmit, busy, submitLabel = "Ответить" }: {
  card: PracticeTask; inputId: string; value: string; onChange: (v: string) => void; onSubmit: () => void; busy: boolean;
  submitLabel?: string;
}) {
  const options = card.options ?? [];
  const pictures = card.option_graphs ?? [];      // №13: варианты — рисунки, в ответ — номер рисунка
  const choices = options.length ? options : pictures;
  return (
    <>
      {choices.length > 0 && (
        <ol aria-label="Варианты" className="mb-3 space-y-2">
          {choices.map((o, i) => {
            const picked = value.trim() === String(i + 1);
            return (
              <li key={i}>
                <button type="button" onClick={() => onChange(String(i + 1))} aria-pressed={picked} disabled={busy}
                        className={`focus-ring flex w-full items-center gap-3 rounded-lg border px-4 py-2.5 text-left text-sm text-ink hover:bg-paper ${picked ? "border-2 border-indigo" : "border-hairline"}`}>
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-raised text-xs font-semibold">{i + 1}</span>
                  {typeof o === "string" ? <MathText text={o} /> : <span className="min-w-0 flex-1"><PracticeVisual spec={o} /></span>}
                </button>
              </li>
            );
          })}
        </ol>
      )}
      <AnswerKeys question={card.statement} answerType={card.answer_type} inputId={inputId} value={value} onChange={onChange} />
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
        <input id={inputId} value={value} onChange={(e) => onChange(e.target.value)} autoComplete="off"
               aria-label="Ответ" placeholder={PLACEHOLDER[card.answer_type] ?? "Твой ответ"}
               className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink" />
        <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : submitLabel}</Button>
      </form>
      {card.unit_help && <p className="mt-1.5 text-sm text-muted"><MathText text={card.unit_help} /></p>}
    </>
  );
}

/** Правило навыка, шаги и пример из её движка. Контрольной группе сервер их не присылает. */
export function Theory({ theory }: { theory: PracticeLesson }) {
  return (
    <div className="mt-4 rounded-lg bg-paper p-4 text-sm text-ink">
      {theory.title && <p className="text-xs font-medium uppercase tracking-wide text-muted">{theory.title}</p>}
      {theory.rule && <p className="mt-2 leading-relaxed"><MathText text={theory.rule} /></p>}
      {theory.steps.length > 0 && (
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          {theory.steps.map((s, i) => (
            <li key={i} className="leading-relaxed"><MathText text={s.detail ? `${s.action} ${s.detail}` : s.action} /></li>
          ))}
        </ol>
      )}
      {theory.example.map((x, i) => <p key={i} className="mt-2 leading-relaxed"><MathText text={typeof x === "string" ? x : `${x.top} ${x.operator} ${x.bottom} = ${x.result}`} /></p>)}
    </div>
  );
}

/** Разбор неверного ответа: шаги подсказки и правило. Нечего показать (контрольная группа) — ничего. */
export function CardExplanation({ hint, lesson }: { hint?: string | null; lesson?: PracticeLesson | null }) {
  const steps = hintSteps(hint ?? "", lesson ?? null);
  return (
    <>
      {steps.length > 0 && (
        <ol className="list-decimal space-y-1 pl-5 text-sm text-ink">
          {steps.map((s, i) => <li key={i} className="leading-relaxed"><MathText text={s} /></li>)}
        </ol>
      )}
      {lesson && (lesson.rule || lesson.example.length > 0) && <Theory theory={{ ...lesson, steps: [] }} />}
    </>
  );
}
