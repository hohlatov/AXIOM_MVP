"use client";

import { useState } from "react";
import Link from "next/link";
import { AnswerKeys, needsIntervalKeys } from "@/components/AnswerKeys";
import { MathText } from "@/components/MathText";
import { Shell } from "@/components/Shell";
import { OgeTableView } from "@/components/oge/OgeContextBlock";
import { TaskVisual } from "@/components/oge/TaskVisual";
import { PracticeVisual } from "@/components/practice/PracticeVisual";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { clarification } from "@/lib/answerNotation";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { taskTable } from "@/lib/oge";
import {
  lessonHref, type PlacementNumber, type PlacementNumberStatus, type PlacementQuestion, type PlacementResult, type PlacementStep,
} from "@/lib/learning";

/**
 * Входная диагностика (шаги 04–05). Не контрольная: верность по ходу не показываем, «не знаю» — нормальный ответ.
 * С 22.11.2026 — по номерам 6–19 ОГЭ на движке Валентины (axiom-backend/app/core/placement_oge.py): задание ОГЭ,
 * затем второе задание номера или более простая карточка. Если её сервис недоступен, сервер отдаёт прежнюю диагностику
 * по темам пути (step.task) — она показывается так же, как раньше.
 */
export default function PlacementPage() {
  const { user, loading } = useRequireAuth();
  const [step, setStep] = useState<PlacementStep | null>(null);
  const [result, setResult] = useState<PlacementResult | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmFinish, setConfirmFinish] = useState(false);

  /** Начать или продолжить с того места, которое помнит сервер. Все ответы уже там – сразу итог. */
  async function start(resync = false) {
    setBusy(true);
    setError(null);
    setAnswer("");      // от прошлого вопроса или закрытой проверки ничего не остаётся
    setConfirmFinish(false);
    try {
      const s = await apiFetch<PlacementStep>("/api/v1/placement", { method: "POST" });
      if (!resync && !s.done) track("placement_started", { resumed: s.answered > 0, engine: s.question ? "oge" : "path" });
      setStep(s);
      if (s.done) await finish(s.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось начать диагностику");
    } finally {
      setBusy(false);
    }
  }

  async function finish(id: string) {
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<PlacementResult>(`/api/v1/placement/${id}/finish`, { method: "POST" });
      track("placement_completed", { strong: r.strong.length, growth: r.growth.length, level: r.oge?.level ?? null });
      setResult(r);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? err.message
        : "Не получилось подвести итог. Ответы сохранены, попробуй ещё раз");
      if (err instanceof ApiError && err.status === 409) setStep(null);
    } finally {
      setBusy(false);
    }
  }

  async function submit(value: string | null) {
    if (!step || (!step.task && !step.question)) return;
    if (value !== null && !value.trim()) {
      setError("Введи ответ или нажми «Не знаю»");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = step.question ? { question_id: step.question.id, answer: value } : { task_id: step.task!.id, answer: value };
      const next = await apiFetch<PlacementStep>(`/api/v1/placement/${step.id}/answer`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setAnswer("");
      setConfirmFinish(false);
      setStep(next);
      if (next.done) await finish(next.id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && /обновилась/.test(err.message)) {
        setStep(null);      // версия её диагностики сменилась — начинаем заново с экрана «Поехали»
        setError(err.message);
      } else if (err instanceof ApiError && err.status === 409 && /не выдано/.test(err.message)) {
        await start(true);      // ответ сохранился ещё в прошлый раз, до нас не дошло только подтверждение
      } else if (err instanceof ApiError && err.status === 409 && /уже завершена/.test(err.message)) {
        await finish(step.id);      // завершена раньше или в другой вкладке: повторный запрос отдаёт тот же итог
      } else {
        setError(clarification(err, "placement")
          ?? (err instanceof ApiError && err.status === 503 ? err.message : "Не получилось отправить ответ. Проверь соединение"));
      }
    } finally {
      setBusy(false);
    }
  }

  if (loading || !user) return null;

  return (
    <Shell>
      <div className="max-w-xl">
        {result ? (
          result.oge ? <OgeResult result={result} /> : <Result result={result} />
        ) : !step ? (
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Проверка уровня</p>
            <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">Узнаем, что ты уже умеешь</h1>
            <p className="mt-3 text-base text-ink">Номера 6–19 первой части ОГЭ · ~20–25 минут · без оценок</p>
            <p className="mt-1 text-base text-muted">
              По одному-два задания на номер. Получилось — дадим ещё одно того же номера, нет — попроще, чтобы понять,
              с чего начать. Не знаешь ответ — жми «Не знаю»: это точнее, чем угадывать. Можно прерваться и продолжить позже.
            </p>
            {error && <p className="mt-3 text-sm text-brick">{error}</p>}
            <div className="mt-5 flex gap-3">
              <Button onClick={() => start()} disabled={busy}>
                {busy ? "Подбираем задания…" : "Поехали"}
              </Button>
              <Link
                href="/path"
                className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper"
              >
                Назад
              </Link>
            </div>
          </div>
        ) : step.done ? (
          <div>
            <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">Все ответы сохранены</h1>
            <p className="mt-3 text-base text-muted">Осталось подвести итог.</p>
            {error && <p role="alert" className="mt-3 text-sm text-brick">{error}</p>}
            <div className="mt-5">
              <Button onClick={() => finish(step.id)} disabled={busy}>{busy ? "Подводим итог…" : "Показать итог"}</Button>
            </div>
          </div>
        ) : step.question ? (
          <div>
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-muted">
                Номер <span className="font-mono text-ink">{step.question.number_index}</span> из {step.question.numbers_total}
                {" · "}ответов: {step.answered}
              </p>
              <Link href="/path" className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Прервать
              </Link>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-hairline" role="progressbar"
                 aria-valuemin={0} aria-valuemax={step.question.numbers_total} aria-valuenow={step.question.number_index - 1}
                 aria-label={`Проверено номеров: ${step.question.number_index - 1} из ${step.question.numbers_total}`}>
              <div className="h-full rounded-full bg-indigo"
                   style={{ width: `${((step.question.number_index - 1) / step.question.numbers_total) * 100}%` }} />
            </div>
            <QuestionCard key={step.question.id} q={step.question} answer={answer} setAnswer={setAnswer} busy={busy}
                          error={error} onSubmit={submit} />
            <div className="mt-4 text-sm">
              {confirmFinish ? (
                <div className="rounded-lg border border-hairline bg-card p-4">
                  <p className="text-ink">Завершить сейчас? Номера, которые не проверены до конца, будут отмечены как «Не проверено».</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button onClick={() => void finish(step.id)} disabled={busy}>Показать результат</Button>
                    <Button variant="secondary" onClick={() => setConfirmFinish(false)}>Продолжить проверку</Button>
                  </div>
                </div>
              ) : step.question.number_index > 1 && (      // пока не закончен первый номер, подводить нечего: есть «Прервать»
                <button onClick={() => setConfirmFinish(true)} className="focus-ring font-medium text-muted hover:text-ink">
                  Завершить досрочно
                </button>
              )}
            </div>
          </div>
        ) : (
          <div>
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-muted">
                Задание <span className="font-mono text-ink">{step.answered + 1}</span> из {step.total} · осталось
                примерно {step.remaining_minutes} мин
              </p>
              <Link href="/path" className="focus-ring text-sm font-medium text-muted hover:text-ink">
                Прервать
              </Link>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-hairline">
              <div className="h-full rounded-full bg-indigo" style={{ width: `${(step.answered / step.total) * 100}%` }} />
            </div>

            {step.comment && (
              <p className="mt-4 rounded-lg border border-indigo/30 bg-indigo-soft px-4 py-3 text-sm text-ink">{step.comment}</p>
            )}

            {step.task && (
              <div className="mt-5 rounded-card border border-hairline bg-card p-6">
                <p className="text-xs font-medium uppercase tracking-wide text-sigtext">{step.task.topic}</p>
                <p className="mt-3 text-base text-ink leading-relaxed"><MathText text={step.task.question} /></p>
                {step.task.options ? (
                  <div className="mt-5 flex flex-col gap-2">
                    {step.task.options.map((o) => (
                      <button
                        key={o}
                        disabled={busy}
                        onClick={() => submit(o)}
                        className="focus-ring rounded-lg border border-hairline px-4 py-2.5 text-left text-sm text-ink hover:bg-paper"
                      >
                        <MathText text={o} />
                      </button>
                    ))}
                  </div>
                ) : (
                  <>
                    <div className="mt-5">
                      <AnswerKeys question={step.task.question} inputId="placement-answer" value={answer} onChange={setAnswer} />
                    </div>
                    <AnswerForm answer={answer} setAnswer={setAnswer} busy={busy} onSubmit={submit} />
                  </>
                )}
                <button
                  onClick={() => submit(null)}
                  disabled={busy}
                  className="focus-ring mt-3 text-sm font-medium text-muted hover:text-ink"
                >
                  Не знаю
                </button>
                {error && <p className="mt-2 text-sm text-brick">{error}</p>}
              </div>
            )}
          </div>
        )}
      </div>
    </Shell>
  );
}

function AnswerForm({ answer, setAnswer, busy, onSubmit, placeholder = "Твой ответ" }: {
  answer: string; setAnswer: (v: string) => void; busy: boolean; onSubmit: (v: string | null) => void; placeholder?: string;
}) {
  return (
    <form className="mt-1 flex gap-2" onSubmit={(e) => { e.preventDefault(); onSubmit(answer); }}>
      <input
        id="placement-answer"
        value={answer}
        onChange={(e) => setAnswer(e.target.value)}
        placeholder={placeholder}
        aria-label="Ответ"
        autoComplete="off"
        maxLength={255}
        className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
      />
      <Button type="submit" disabled={busy}>{busy ? "Проверяем…" : "Ответить"}</Button>
    </form>
  );
}

const PLACEHOLDER: Record<string, string> = { number_set: "Например: -2; 3", interval: "Например: (-∞; 5]" };

/** Вопрос диагностики по номерам: задание ОГЭ (как в «Вариантах ОГЭ») или карточка-проба из её банка. */
function QuestionCard({ q, answer, setAnswer, busy, error, onSubmit }: {
  q: PlacementQuestion; answer: string; setAnswer: (v: string) => void; busy: boolean; error: string | null;
  onSubmit: (v: string | null) => void;
}) {
  const oge = q.oge;
  const card = q.card;
  const statement = oge?.question ?? card?.statement ?? "";
  const options = oge?.options ?? (card?.options?.length ? card.options : null);
  const table = oge ? taskTable(oge) : null;
  const hint = oge?.answer_format ?? card?.unit_help ?? null;
  // у заданий на промежутки формат записи ОГЭ показывают «Знаки» вместо своего примера
  const hintInKeys = !!oge?.answer_format && needsIntervalKeys(statement, q.number, card?.answer_type);
  return (
    <div className="mt-5 rounded-card border border-hairline bg-card p-6">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Номер {q.number} · {q.number_title}</p>
      <p className="mt-1 text-sm text-muted">{q.reason}</p>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={statement} /></p>
      {table && <OgeTableView table={table} />}
      {oge && <TaskVisual number={oge.number} visual={oge.visual} taskId={oge.id} />}
      {card?.graph_spec && <PracticeVisual spec={card.graph_spec} />}
      {card?.diagram && <PracticeVisual spec={card.diagram} />}

      <div className="mt-5">
        {options && (
          // ответ — номер варианта, как в бланке ОГЭ
          <ol aria-label="Варианты ответа" className="mb-3 space-y-2">
            {options.map((o, i) => {
              const picked = answer.trim() === String(i + 1);
              return (
                <li key={i}>
                  <button type="button" onClick={() => setAnswer(String(i + 1))} aria-pressed={picked} disabled={busy}
                          className={`focus-ring flex w-full items-center gap-3 rounded-lg border px-4 py-2.5 text-left text-sm text-ink hover:bg-paper ${picked ? "border-2 border-indigo" : "border-hairline"}`}>
                    <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-raised text-xs font-semibold">{i + 1}</span>
                    <MathText text={o} />
                  </button>
                </li>
              );
            })}
          </ol>
        )}
        <AnswerKeys question={statement} ogeNumber={q.number} answerType={card?.answer_type} inputId="placement-answer"
                    value={answer} onChange={setAnswer} example={oge?.answer_format ?? null} />
        <AnswerForm answer={answer} setAnswer={setAnswer} busy={busy} onSubmit={onSubmit}
                    placeholder={options ? "Номер варианта" : PLACEHOLDER[card?.answer_type ?? ""] ?? "Твой ответ"} />
        {hint && !hintInKeys && <p className="mt-1.5 text-sm text-muted"><MathText text={hint} /></p>}
        <button onClick={() => onSubmit(null)} disabled={busy} className="focus-ring mt-3 text-sm font-medium text-muted hover:text-ink">
          Не знаю
        </button>
        {error && <p role="alert" className="mt-2 text-sm text-brick">{error}</p>}
      </div>
    </div>
  );
}

const STATUS_STYLE: Record<PlacementNumberStatus, string> = {
  strong: "bg-teal-soft text-teal",
  basic: "bg-amber-soft text-ink",
  partial: "bg-amber-soft text-ink",
  gap: "bg-brick-soft text-brick",
  not_checked: "bg-raised text-muted",
};

function numberAction(n: PlacementNumber): { href: string; label: string } {
  if (n.topic) return { href: lessonHref(n.topic), label: `Занятие «${n.topic}»` };
  if (n.practice) return { href: `/practice?number=${n.number}`, label: `Тренировать №${n.number}` };
  return { href: `/oge?number=${n.number}`, label: `Задания №${n.number}` };
}

/** Итог диагностики по номерам: уровень, ожидаемые баллы, геометрия, маршрут, отметки по каждому номеру. */
function OgeResult({ result }: { result: PlacementResult }) {
  const oge = result.oge!;
  // завершили досрочно: о номерах, которые не проверяли, ничего не утверждаем
  const partial = oge.numbers.some((n) => n.status === "not_checked");
  const geometry = oge.numbers.filter((n) => n.number >= 15);
  const geometryChecked = geometry.filter((n) => n.status !== "not_checked").length;
  const legend = (["strong", "basic", "partial", "gap", "not_checked"] as const)
    .map((s) => oge.numbers.find((n) => n.status === s)).filter((n): n is PlacementNumber => !!n && !!n.note);
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">{partial ? "Проверка завершена досрочно" : "Проверка пройдена"}</p>
      <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">Твой стартовый уровень</h1>

      <section className="mt-5 grid gap-3 sm:grid-cols-3">
        <div className="rounded-card border border-hairline bg-card p-4">
          <p className="text-xs text-muted">Предварительный уровень</p>
          <p className="mt-1 text-lg font-semibold text-ink">{oge.level}</p>
        </div>
        <div className="rounded-card border border-hairline bg-card p-4">
          <p className="text-xs text-muted">Ожидаемо в заданиях 6–19</p>
          <p className="mt-1 text-lg font-semibold text-ink">≈ {Math.round(oge.expected_points)} из {oge.max_points}</p>
        </div>
        <div className={`rounded-card border p-4 ${oge.geometry_risk ? "border-brick/40 bg-brick-soft" : "border-hairline bg-card"}`}>
          <p className="text-xs text-muted">Геометрия (15–19)</p>
          <p className={`mt-1 text-lg font-semibold ${oge.geometry_risk ? "text-brick" : "text-ink"}`}>
            {!geometryChecked ? "Не проверена" : geometryChecked < geometry.length ? `Проверено ${geometryChecked} из ${geometry.length}`
              : oge.geometry_risk ? "В зоне риска" : "Без явного риска"}
          </p>
        </div>
      </section>
      <p className="mt-4 text-sm leading-relaxed text-ink">{oge.summary}</p>

      {oge.route.length > 0 ? (
        <section className="mt-5 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">С чего начать</p>
          <ol className="mt-3 space-y-3">
            {oge.route.map((n) => {
              const action = numberAction(n);
              return (
                <li key={n.number} className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm text-ink">
                    <span className="font-semibold">№{n.number}.</span> {n.title}{" "}
                    <span className={`ml-1 rounded px-1.5 py-0.5 text-xs ${STATUS_STYLE[n.status] ?? STATUS_STYLE.not_checked}`}>{n.status_title}</span>
                  </span>
                  <Link href={action.href} className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-3 py-1.5 text-sm font-medium text-ink hover:bg-paper">
                    {action.label}
                  </Link>
                </li>
              );
            })}
          </ol>
        </section>
      ) : (
        <section className="mt-5 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">
            {partial ? "Проверенные номера решены уверенно, остальные пока не проверены" : "Первая часть решается уверенно"}
          </p>
          <p className="mt-1 text-sm text-muted">
            {partial ? "Остальные можно проверить на вариантах ОГЭ." : "Закрепи результат на вариантах ОГЭ и переходи ко второй части."}
          </p>
        </section>
      )}

      <section aria-label="Результат по номерам" className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {oge.numbers.map((n) => (
          <div key={n.number} className={`rounded-lg p-3 ${STATUS_STYLE[n.status] ?? STATUS_STYLE.not_checked}`}>
            <p className="font-mono text-sm font-semibold">№{n.number}</p>
            <p className="text-xs leading-snug">{n.title}</p>
            <p className="mt-1 text-xs font-medium">{n.status_title}</p>
          </div>
        ))}
      </section>
      {legend.length > 0 && (
        <details className="mt-3 text-sm text-muted">
          <summary className="cursor-pointer">Что означают отметки</summary>
          <ul className="mt-2 space-y-1">
            {legend.map((n) => <li key={n.status}><span className="font-medium text-ink">{n.status_title}:</span> {n.note}</li>)}
          </ul>
        </details>
      )}
      {result.xp_awarded > 0 && <p className="mt-3 font-mono text-sm text-muted">+{result.xp_awarded} XP</p>}

      <div className="mt-6 flex flex-wrap gap-3">
        <Link href="/path" className="ui-button ui-button-primary focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover">
          На главную
        </Link>
      </div>
    </div>
  );
}

function Result({ result }: { result: PlacementResult }) {
  const start = result.growth[0] ?? null;
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Проверка пройдена</p>
      <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">Вот что мы узнали</h1>

      {result.strong.length > 0 && (
        <section className="mt-5 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Уже умеешь</p>
          <ul className="mt-2 space-y-1 text-sm text-ink">
            {result.strong.map((t) => (
              <li key={t}>✓ {t}</li>
            ))}
          </ul>
        </section>
      )}
      {result.growth.length > 0 && (
        <section className="mt-3 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Подтянуть</p>
          <ul className="mt-2 space-y-1 text-sm text-ink">
            {result.growth.map((t) => (
              <li key={t}>→ {t}</li>
            ))}
          </ul>
        </section>
      )}
      {result.xp_awarded > 0 && <p className="mt-2 font-mono text-sm text-muted">+{result.xp_awarded} XP</p>}

      <div className="mt-6 flex flex-wrap gap-3">
        {start && (
          <Link
            href={lessonHref(start)}
            className="ui-button ui-button-primary focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover"
          >
            Начать с темы «{start}»
          </Link>
        )}
        <Link
          href="/path"
          className="ui-button ui-button-secondary focus-ring rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper"
        >
          На главную
        </Link>
      </div>
    </div>
  );
}
