"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { MathText } from "@/components/MathText";
import { ReportProblem } from "@/components/ReportProblem";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { takeSubmission } from "@/lib/part2Preload";
import {
  EMPTY_WORK, SOLUTION_WARNING, workIsEmpty,
  type NoPoint, type OgeGrade, type OgeSolution, type OgeSubmission, type OgeTask, type OgeWork,
} from "@/lib/oge";

// Редакторы и mathlive (~1 МБ) грузятся только в браузере: при открытии 20–25 или заранее, пока ученик решает
// вариант (lib/part2Preload.ts, гипотеза E2).
const Part2Editors = dynamic(() => import("@/components/oge/editors/Part2Editors"), {
  ssr: false,
  loading: () => <p className="mt-5 text-sm text-muted">Загружаем редактор…</p>,
});

/**
 * Задание ОГЭ с развёрнутым решением (20–25, docs/architecture/valentina-ui-migration.md, фаза 2): условие, открытые
 * критерии, редакторы Валентины, проверка через её сервис. Балл ставит модель; без неё — структурная проверка
 * графика или чертежа и самопроверка по образцу. Последнее решение хранится на сервере и подгружается обратно.
 */
export function OgePart2Card({
  task, variantId, best, noPoint, onGraded, onSolution,
}: {
  task: OgeTask;
  variantId?: string;
  best?: number | null;
  noPoint?: NoPoint;        // вариант: образец открыт, балл больше не вырастет
  onGraded?: (result: OgeGrade) => void;
  onSolution?: () => void;  // вариант: ученик открыл образец
}) {
  const [work, setWork] = useState<OgeWork | null>(null);
  const [result, setResult] = useState<OgeGrade | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);
  const [openFailed, setOpenFailed] = useState(false);
  const [opened, setOpened] = useState(false);   // образец только что открыли кнопкой — показываем развёрнутым

  useEffect(() => {
    let alive = true;
    (takeSubmission(task.id) ?? apiFetch<OgeSubmission | null>(`/api/v1/oge/tasks/${task.id}/submission`))
      .then((s) => {
        if (!alive) return;
        setWork(s?.work ?? EMPTY_WORK);
        setResult(s?.result ?? null);
      })
      .catch(() => alive && setWork(EMPTY_WORK));
    return () => { alive = false; };
  }, [task.id]);

  async function check() {
    if (!work) return;
    const payload = normalize(work);
    if (workIsEmpty(payload)) {
      setError(task.number >= 22 ? "Сначала запиши решение или сделай построение." : "Сначала запиши решение.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<OgeGrade>("/api/v1/oge/grade", {
        method: "POST",
        body: JSON.stringify({ task_id: task.id, work: payload, variant_id: variantId ?? null }),
      });
      track("oge_part2_checked", {
        task_id: task.id, oge_number: task.number, ai_used: r.ai_used, score: r.score, source: variantId ? "oge_variant" : "oge_training",
      });
      setResult(r);
      onGraded?.(r);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      setError(
        status === 422 ? (e as ApiError).message
          : status === 413 ? "Решение получилось слишком большим. Убери лишние построения и попробуй ещё раз."
          : status === 503 ? "Проверка сейчас недоступна. Решение сохранено, попробуй через минуту."
          : "Не получилось отправить решение. Проверь соединение и попробуй ещё раз.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function openReference() {
    setOpening(true);
    setOpenFailed(false);
    try {
      const s = await apiFetch<OgeSolution>(`/api/v1/oge/variants/${variantId}/solution`, {
        method: "POST", body: JSON.stringify({ number: task.number }),
      });
      setResult((r) => r && { ...r, reference_solution: s.explanation, solution_hidden: false, no_point: s.no_point });
      setOpened(true);
      onSolution?.();
    } catch {
      setOpenFailed(true);
    } finally {
      setOpening(false);
    }
  }

  const c = task.criteria;
  // в варианте result может остаться от тренировки: верим только баллу варианта
  const full = ((variantId ? best : result?.score) ?? 0) >= (result?.max_score ?? c?.max_score ?? 2);
  return (
    <article aria-label={`Задание ${task.number}`} data-done={full ? "" : undefined} className="rounded-card border border-hairline bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-display text-[22px] font-bold leading-tight text-ink">
          Задание {task.number}{task.subtopic && <span className="ml-2.5 text-sm font-normal text-muted">{task.subtopic}</span>}
        </h2>
        {best != null && <span className="font-mono text-xs text-sigtext">лучший балл: {best} из {c?.max_score ?? 2}</span>}
      </div>
      <p className="mt-3 text-base leading-relaxed text-ink"><MathText text={task.question} /></p>
      {c && (
        <details className="mt-4 rounded-lg border border-hairline px-4 py-3 text-sm">
          <summary className="cursor-pointer font-medium text-ink">Критерии оценивания</summary>
          <dl className="mt-2 space-y-2 text-muted">
            {([["score_2", "2 балла"], ["score_1", "1 балл"], ["score_0", "0 баллов"]] as const).map(([k, label]) => c[k] && (
              <div key={k}>
                <dt className="inline font-medium text-ink">{label}: </dt>
                <dd className="inline"><MathText text={c[k] as string} /></dd>
              </div>
            ))}
          </dl>
        </details>
      )}

      {work ? (
        <Part2Editors key={task.id} task={task} work={work} onChange={(patch) => setWork((w) => ({ ...(w ?? EMPTY_WORK), ...patch }))} />
      ) : (
        <p className="mt-5 text-sm text-muted">Загрузка…</p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button onClick={check} disabled={busy || opening || !work}>{busy ? "Проверяем…" : result ? "Проверить ещё раз" : "Проверить решение"}</Button>
        {error && <p role="status" className="text-sm text-brick">{error}</p>}
      </div>

      {result && <GradeResult result={result} openReference={opened} />}
      {result?.solution_hidden && (variantId && best === undefined ? (   // решение осталось от тренировки или прошлого варианта
        <p className="mt-3 text-sm text-muted">Образец можно будет открыть после проверки решения в этом варианте.</p>
      ) : variantId ? (
        <div className="mt-3">
          <Button variant="secondary" onClick={() => void openReference()} disabled={opening || busy}>{opening ? "Открываем…" : "Показать образец"}</Button>
          {!noPoint && <p className="mt-2 text-xs text-muted">{SOLUTION_WARNING.replace("балл", "новый балл")}</p>}
          {openFailed && <p role="alert" className="mt-2 text-sm text-brick">Образец не загрузился. Попробуй ещё раз.</p>}
        </div>
      ) : (
        <p className="mt-3 text-sm text-muted">Это задание есть в твоём варианте. Образец можно открыть там или после завершения варианта.</p>
      ))}
      {noPoint && <p className="mt-3 text-sm text-muted">Образец уже открыт: новый балл в варианте не засчитается.</p>}
      <ReportProblem kind="task" taskId={task.id}
                     context={result ? { score: result.score === null ? "без оценки" : `${result.score} из ${result.max_score}` } : undefined} />
    </article>
  );
}

function GradeResult({ result, openReference }: { result: OgeGrade; openReference: boolean }) {
  const graded = result.score !== null;
  const full = graded && result.score === result.max_score;
  return (
    <section aria-label="Результат проверки" className="mt-5 space-y-3">
      <div className={`flex flex-wrap items-baseline justify-between gap-2 rounded-lg px-4 py-3 text-sm ${full ? "success-pop bg-teal-soft" : "bg-paper"}`}>
        <span className={full ? "font-medium text-teal" : "text-ink"}>
          {graded ? <>Предварительно: <span className="font-mono font-semibold">{result.score} из {result.max_score}</span></> : "Без оценки"}
        </span>
        {result.xp_awarded > 0 && <span className="font-mono text-teal">+{result.xp_awarded} XP</span>}
      </div>
      {result.verdict && <p className="text-sm leading-relaxed text-ink"><MathText text={result.verdict} /></p>}
      <ResultList title="Что хорошо" items={result.strengths} />
      <ResultList title="Что исправить" items={result.issues} />
      {result.structural.status !== "not_applicable" && <ResultList title="Проверка построения" items={result.structural.findings} />}
      {result.next_step && (
        <p className="text-sm text-ink"><span className="font-medium">Следующий шаг: </span><MathText text={result.next_step} /></p>
      )}
      {result.reference_solution && (
        <details className="rounded-lg border border-hairline px-4 py-3 text-sm" open={!graded || openReference}>
          <summary className="cursor-pointer font-medium text-ink">Образец решения{graded ? "" : ": сверь своё решение по критериям"}</summary>
          <div className="mt-2 whitespace-pre-line leading-relaxed text-ink"><MathText text={result.reference_solution} /></div>
        </details>
      )}
      {graded && (
        <p className="text-xs text-muted">Оценка предварительная: её ставит ИИ по критериям ОГЭ, она может ошибаться.</p>
      )}
      {result.ai_checks_left != null && (
        <p className="text-xs text-muted">Автопроверок на сегодня осталось: <span className="font-mono">{result.ai_checks_left}</span></p>
      )}
    </section>
  );
}

function ResultList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="text-sm">
      <p className="font-medium text-ink">{title}</p>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">
        {items.map((x, i) => <li key={i}><MathText text={x} /></li>)}
      </ul>
    </div>
  );
}

/** Пустой график или чертёж (редактор отдаёт их сразу при открытии) не отправляем — иначе «решение» без решения. */
function normalize(w: OgeWork): OgeWork {
  const g = w.graph as { points?: unknown[]; curves?: unknown[] } | null;
  const geo = w.geometry as { model?: { points?: Record<string, unknown> } } | null;
  return {
    steps: w.steps.filter((s) => s.latex.trim()).length ? w.steps : [],
    graph: g && (g.points?.length || g.curves?.length) ? w.graph : null,
    geometry: geo && Object.keys(geo.model?.points ?? {}).length ? w.geometry : null,
  };
}
