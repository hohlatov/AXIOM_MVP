"use client";

import { useState } from "react";
import Link from "next/link";
import { Shell } from "@/components/Shell";
import { useRequireAuth } from "@/lib/auth";
import { apiFetch, ApiError } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { lessonHref, PlacementResult, PlacementStep } from "@/lib/learning";

/**
 * Входная диагностика (шаги 04–05). Не контрольная: верность по ходу не
 * показываем, «не знаю» — нормальный ответ. Реплики — шаблоны по результату.
 */
export default function PlacementPage() {
  const { user, loading } = useRequireAuth();
  const [step, setStep] = useState<PlacementStep | null>(null);
  const [result, setResult] = useState<PlacementResult | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const s = await apiFetch<PlacementStep>("/api/v1/placement", { method: "POST" });
      track("placement_started", { resumed: s.answered > 0 });
      setStep(s);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось начать диагностику");
    } finally {
      setBusy(false);
    }
  }

  async function finish(id: string) {
    setBusy(true);
    try {
      const r = await apiFetch<PlacementResult>(`/api/v1/placement/${id}/finish`, { method: "POST" });
      track("placement_completed", { strong: r.strong.length, growth: r.growth.length });
      setResult(r);
    } catch {
      setError("Не получилось подвести итог. Ответы сохранены — попробуй ещё раз");
    } finally {
      setBusy(false);
    }
  }

  async function submit(value: string | null) {
    if (!step?.task) return;
    if (value !== null && !value.trim()) {
      setError("Введи ответ или нажми «Не знаю»");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await apiFetch<PlacementStep>(`/api/v1/placement/${step.id}/answer`, {
        method: "POST",
        body: JSON.stringify({ task_id: step.task.id, answer: value }),
      });
      setAnswer("");
      if (next.done) {
        await finish(next.id);
      } else {
        setStep(next);
      }
    } catch {
      setError("Не получилось отправить ответ. Проверь соединение");
    } finally {
      setBusy(false);
    }
  }

  if (loading || !user) return null;

  return (
    <Shell>
      <div className="max-w-xl">
        {result ? (
          <Result result={result} />
        ) : !step ? (
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Входная диагностика</p>
            <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">Разметим путь</h1>
            <div className="mt-5 rounded-card border border-hairline bg-card p-5 text-sm text-ink leading-relaxed">
              <p>Это не контрольная. Оценки не будет.</p>
              <p className="mt-2">По два задания на каждую тему пути — около 10 минут.</p>
              <p className="mt-2">Не знаешь — так и жми «Не знаю»: это честный ответ, и он экономит время 👌</p>
              <p className="mt-2 text-muted">Прерваться можно в любой момент — продолжишь с того же задания.</p>
            </div>
            {error && <p className="mt-3 text-sm text-brick">{error}</p>}
            <div className="mt-5 flex gap-3">
              <Button onClick={start} disabled={busy}>
                Поехали
              </Button>
              <Link
                href="/path"
                className="focus-ring rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper"
              >
                Назад
              </Link>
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
                <p className="mt-3 text-base text-ink leading-relaxed">{step.task.question}</p>
                {step.task.options ? (
                  <div className="mt-5 flex flex-col gap-2">
                    {step.task.options.map((o) => (
                      <button
                        key={o}
                        disabled={busy}
                        onClick={() => submit(o)}
                        className="focus-ring rounded-lg border border-hairline px-4 py-2.5 text-left text-sm text-ink hover:bg-paper"
                      >
                        {o}
                      </button>
                    ))}
                  </div>
                ) : (
                  <form
                    className="mt-5 flex gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      submit(answer);
                    }}
                  >
                    <input
                      id="placement-answer"
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      placeholder="Твой ответ"
                      autoComplete="off"
                      className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
                    />
                    <Button type="submit" disabled={busy}>
                      Ответить
                    </Button>
                  </form>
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

function Result({ result }: { result: PlacementResult }) {
  const start = result.growth[0] ?? null;
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Итог диагностики</p>
      <h1 className="mt-2 font-display font-semibold tracking-tight text-2xl text-ink">Путь размечен</h1>

      {result.strong.length > 0 && (
        <section className="mt-5 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Это у тебя есть</p>
          <ul className="mt-2 space-y-1 text-sm text-ink">
            {result.strong.map((t) => (
              <li key={t}>✓ {t}</li>
            ))}
          </ul>
        </section>
      )}
      {result.growth.length > 0 && (
        <section className="mt-3 rounded-card border border-hairline bg-card p-5">
          <p className="text-sm font-medium text-ink">Здесь быстрее всего появятся баллы</p>
          <ul className="mt-2 space-y-1 text-sm text-ink">
            {result.growth.map((t) => (
              <li key={t}>→ {t}</li>
            ))}
          </ul>
        </section>
      )}
      <p className="mt-4 rounded-lg bg-paper px-4 py-3 text-sm text-ink">{result.comment}</p>
      {result.xp_awarded > 0 && <p className="mt-2 font-mono text-sm text-muted">+{result.xp_awarded} XP</p>}

      <div className="mt-6 flex flex-wrap gap-3">
        {start && (
          <Link
            href={lessonHref(start)}
            className="focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover"
          >
            Начать с темы «{start}»
          </Link>
        )}
        <Link
          href="/path"
          className="focus-ring rounded-lg border border-hairline px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper"
        >
          Открыть путь
        </Link>
      </div>
    </div>
  );
}
