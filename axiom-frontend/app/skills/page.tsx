"use client";

import { useEffect, useMemo, useState } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { SkillPractice } from "@/components/skills/SkillPractice";
import { apiFetch } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { BRIDGE, availableNumbers, topicsForNumber, type Catalogue, type Scope, type Topic } from "@/lib/skills";

const PART1 = Array.from({ length: 19 }, (_, i) => i + 1);
const PART2 = Array.from({ length: 6 }, (_, i) => i + 20);

/**
 * «Навыки» (docs/architecture/valentina-ui-migration.md, фаза 3) — отработка навыков по каталогу Валентины вместо
 * прежней «Практики»: номер ОГЭ (или «Мост к ЕГЭ») → тема → вся тема или одна подтема → тренировка.
 */
export default function SkillsPage() {
  const { user, loading } = useRequireAuth();
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [error, setError] = useState(false);
  const [number, setNumber] = useState(9);
  const [topicId, setTopicId] = useState<string | null>(null);
  const [scope, setScope] = useState<Scope | null>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch<Catalogue>("/api/v1/skills/catalogue").then(setCatalogue).catch(() => setError(true));
  }, [user]);

  const numbers = useMemo(() => (catalogue ? availableNumbers(catalogue) : new Set<number>()), [catalogue]);
  const topics = useMemo(() => (catalogue ? topicsForNumber(catalogue, number) : []), [catalogue, number]);
  const topic: Topic | undefined = topics.find((t) => t.topic.id === topicId)?.topic ?? topics[0]?.topic;

  function chooseNumber(n: number) {
    setNumber(n);
    setTopicId(null);
    setScope(null);
  }

  if (loading || !user) return null;
  return (
    <Shell>
      <div className="max-w-5xl 2xl:max-w-none">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Навыки</h1>
        <p className="mt-1 text-sm text-muted">
          Выбери номер задания ОГЭ, затем тему целиком или одну подтему. Задания — из проверенного банка, сложность растёт вместе с тобой.
        </p>
        {error && <p className="mt-4 text-sm text-brick">Не получилось загрузить каталог. Обнови страницу через минуту.</p>}
        {!catalogue && !error && <div className="mt-6"><Skeleton lines={4} /></div>}
        {catalogue && (
          <div className="mt-6 grid gap-6 lg:grid-cols-[220px_1fr]">
            <aside aria-label="Номер задания" className="lg:sticky lg:top-6 lg:self-start">
              <NumberGroup title="Часть 1" numbers={PART1} current={number} available={numbers} onPick={chooseNumber} />
              <NumberGroup title="Часть 2" numbers={PART2} current={number} available={numbers} onPick={chooseNumber} />
              {numbers.has(BRIDGE) && (
                <button onClick={() => chooseNumber(BRIDGE)} aria-pressed={number === BRIDGE}
                  className={`focus-ring mt-4 w-full rounded-lg border px-3 py-2 text-sm ${number === BRIDGE ? "border-indigo bg-indigo text-onprimary" : "border-hairline text-ink hover:bg-raised"}`}>
                  Мост к ЕГЭ
                </button>
              )}
            </aside>
            <div className="min-w-0 space-y-5">
              <section aria-label="Темы">
                <p className="text-xs text-muted">{number === BRIDGE ? "Мост к ЕГЭ — темы 10–11 класса" : `Темы задания №${number}`}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {topics.map(({ topic: t }) => (
                    <button key={t.id} onClick={() => { setTopicId(t.id); setScope(null); }} aria-pressed={t.id === topic?.id}
                      className={`focus-ring rounded-lg border px-3 py-2 text-left text-sm ${t.id === topic?.id ? "border-indigo bg-indigo-soft text-ink" : "border-hairline text-ink hover:bg-raised"}`}>
                      {t.title}
                    </button>
                  ))}
                </div>
              </section>
              {topic && (
                <section aria-label="Объём тренировки" className="rounded-card border border-hairline bg-card p-4">
                  <p className="text-xs text-muted">Что тренируем</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <ScopeButton active={scope?.kind === "topic" && scope.topic.id === topic.id}
                      onClick={() => setScope({ kind: "topic", topic })}
                      title="Вся тема" note={`${topic.subtopics.length} ${topic.subtopics.length === 1 ? "подтема" : "подтемы"} вперемешку`} />
                    {topic.subtopics.map((s) => (
                      <ScopeButton key={s.id} active={scope?.kind === "subtopic" && scope.subtopic.id === s.id}
                        onClick={() => setScope({ kind: "subtopic", topic, subtopic: s })}
                        title={s.title} note={`${s.skills.length} навык. · ${s.task_count} зад.`} />
                    ))}
                  </div>
                </section>
              )}
              {scope && <SkillPractice key={scope.kind === "topic" ? `t:${scope.topic.id}` : `s:${scope.subtopic.id}`} scope={scope} />}
            </div>
          </div>
        )}
      </div>
    </Shell>
  );
}

function NumberGroup({ title, numbers, current, available, onPick }: {
  title: string; numbers: number[]; current: number; available: Set<number>; onPick: (n: number) => void;
}) {
  return (
    <div className="mt-2 first:mt-0">
      <p className="text-xs text-muted">{title}</p>
      <div className="mt-1.5 grid grid-cols-7 gap-1.5 lg:grid-cols-5">
        {numbers.map((n) => (
          <button key={n} onClick={() => onPick(n)} disabled={!available.has(n)}
            aria-label={`Задание ${n}`} aria-pressed={n === current}
            className={`focus-ring grid h-10 place-items-center rounded-lg border font-mono text-sm disabled:opacity-30 ${
              n === current ? "border-indigo bg-indigo text-onprimary" : "border-hairline text-ink hover:bg-raised"}`}>
            {n}
          </button>
        ))}
      </div>
    </div>
  );
}

function ScopeButton({ active, onClick, title, note }: { active: boolean; onClick: () => void; title: string; note: string }) {
  return (
    <button onClick={onClick} aria-pressed={active}
      className={`focus-ring rounded-lg border px-3 py-2 text-left ${active ? "border-indigo bg-indigo-soft" : "border-hairline hover:bg-raised"}`}>
      <span className="block text-sm text-ink">{title}</span>
      <span className="block text-xs text-muted">{note}</span>
    </button>
  );
}
