"use client";

import { MathText } from "@/components/MathText";
import { MasteryBar, StateBadge } from "@/components/progress";
import { SkillMapTopic } from "@/lib/progress";

export type LastError = { title: string | null; hint: string | null };

/**
 * Панель «Что видит система» (концепция B «Пульт», docs/design/06-design-concepts.md):
 * показывает ученику ровно тот контекст, на который опираются подсказки и выбор заданий.
 * Это не чат и не ИИ: все поля — реальные данные занятия и карты навыков, ничего не додумывается.
 */
export function TutorContext({
  topic, skill, baseAbility, phaseLabel, done, target, difficulty, correct, wrong, lastError,
}: {
  topic: string;
  skill: SkillMapTopic | null;
  baseAbility: number | null;
  phaseLabel: string;
  done: number;
  target: number;
  difficulty: number | null;
  correct: number;
  wrong: number;
  lastError: LastError | null;
}) {
  const percent = skill?.ability_score == null ? null : Math.round(skill.ability_score * 100);
  const delta = percent !== null && baseAbility !== null ? percent - Math.round(baseAbility * 100) : 0;
  return (
    <aside aria-label="Что видит система" className="rounded-card border border-hairline bg-card">
      <details className="group lg:[&>summary]:pointer-events-none" open>
        <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium text-ink">
          <span className="flex items-center gap-2">
            <span className="inline-block h-2 w-2 rounded-[2px] bg-ai" aria-hidden="true" />
            Что видит система
          </span>
          <span className="text-xs text-muted lg:hidden group-open:hidden">показать</span>
        </summary>
        <dl className="space-y-3 px-4 pb-4 text-sm">
          <div>
            <dt className="font-mono text-xs text-muted">Тема</dt>
            <dd className="text-ink">{topic}</dd>
          </div>
          <div>
            <dt className="font-mono text-xs text-muted">Уровень</dt>
            <dd className="mt-1 space-y-1.5">
              {skill ? (
                <>
                  <StateBadge state={skill.state} />
                  <div className="flex items-center gap-2">
                    <div className="flex-1"><MasteryBar ability={skill.ability_score} /></div>
                    <span className="font-mono text-[13px] tabular-nums text-ink">{percent === null ? "—" : `${percent}%`}</span>
                    {delta !== 0 && (
                      <span key={delta} className={`delta-pop font-mono text-[13px] ${delta > 0 ? "text-sigtext" : "text-amber"}`}>
                        {delta > 0 ? `+${delta}` : delta}
                      </span>
                    )}
                  </div>
                </>
              ) : (
                <span className="text-muted">загружаю…</span>
              )}
            </dd>
          </div>
          <div>
            <dt className="font-mono text-xs text-muted">Этап</dt>
            <dd className="text-ink">{phaseLabel} <span className="font-mono">{done}/{target}</span></dd>
          </div>
          {difficulty !== null && (
            <div>
              <dt className="font-mono text-xs text-muted">Сложность задания</dt>
              <dd className="font-mono text-ink">{difficulty}</dd>
            </div>
          )}
          {correct + wrong > 0 && (
            <div>
              <dt className="font-mono text-xs text-muted">В этом занятии</dt>
              <dd className="text-ink">верно <span className="font-mono">{correct}</span> · не сошлось <span className="font-mono">{wrong}</span></dd>
            </div>
          )}
          {lastError && (lastError.title || lastError.hint) && (
            <div>
              <dt className="font-mono text-xs text-muted">Последняя типовая ошибка</dt>
              <dd className="text-amber">{lastError.title ? <MathText text={lastError.title} /> : "опознана"}</dd>
            </div>
          )}
          <p className="border-t border-hairline pt-3 text-xs leading-relaxed text-muted">
            Подсказки и подбор заданий опираются только на это: тему, твои ответы и карту навыков. Ничего другого о тебе система здесь не использует.
          </p>
        </dl>
      </details>
    </aside>
  );
}
