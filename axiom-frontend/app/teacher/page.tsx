"use client";

import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Skeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui";
import { ClassInvite } from "@/components/ClassInvite";
import { ChallengeBar } from "@/components/ChallengeBar";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { useRequireAuth } from "@/lib/auth";
import { NUMBERS, heat, type ClassDetail, type MyClasses } from "@/lib/classes";

/**
 * Кабинет учителя: свои классы, код для вступления, тепловая карта класса по 25 номерам ОГЭ и задания классу.
 * Учитель видит только тех, кто сам вступил по коду, и только сводки — без почты, ответов и ошибок учеников.
 */
export default function TeacherPage() {
  const { user, loading } = useRequireAuth();
  const [mine, setMine] = useState<MyClasses | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const m = await apiFetch<MyClasses>("/api/v1/classes");
    setMine(m);
    setSelected((s) => s ?? m.owned[0]?.id ?? null);
  }, []);

  useEffect(() => { if (user) void load(); }, [user, load]);

  async function create() {
    if (!name.trim()) return;
    setBusy(true);
    try {
      const c = await apiFetch<{ id: string }>("/api/v1/classes", { method: "POST", body: JSON.stringify({ name }) });
      track("class_created", {});
      setName("");
      setSelected(c.id);
      await load();
    } finally {
      setBusy(false);
    }
  }

  if (loading || !user) return null;
  return (
    <Shell>
      <div className="min-w-0">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Кабинет учителя</h1>
        <p className="mt-1 text-sm text-muted">Классы, тепловая карта по номерам ОГЭ и задания классу.</p>
        <details className="mt-3 max-w-3xl rounded-card border border-hairline bg-card px-4 py-3 text-sm">
          <summary className="cursor-pointer font-medium text-ink">Как это работает и что видит учитель</summary>
          <ol className="mt-2 list-decimal space-y-1 pl-4 text-ink">
            <li>Создай класс и продиктуй ученикам код.</li>
            <li>Ученик вводит код в «Профиле» и пишет, как его показывать (например, «Аня К.»).</li>
            <li>Ты видишь долю верных по каждому номеру ОГЭ за 30 дней, прогноз, серию пятиминуток и задания.</li>
          </ol>
          <p className="mt-2 text-xs text-muted">Почту, ответы, ошибки и переписку с ассистентом учитель не видит. Ученик может выйти из класса в любой момент.</p>
        </details>
        {!mine && <div className="mt-6"><Skeleton lines={3} /></div>}
        {mine && (
          <>
            <div className="mt-5 flex flex-wrap items-center gap-2">
              {mine.owned.map((c) => (
                <button key={c.id} onClick={() => setSelected(c.id)} aria-pressed={c.id === selected}
                  className={`focus-ring rounded-lg border px-3 py-2 text-sm ${c.id === selected ? "border-indigo bg-indigo-soft text-ink" : "border-hairline text-ink hover:bg-raised"}`}>
                  {c.name} <span className="font-mono text-xs text-muted">· {c.members}</span>
                </button>
              ))}
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void create(); }}>
                <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="Новый класс, например 9А"
                  aria-label="Название класса" className="focus-ring rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink" />
                <Button type="submit" variant="secondary" disabled={busy || !name.trim()}>Создать</Button>
              </form>
            </div>
            {selected ? <ClassView key={selected} id={selected} onChanged={load} /> : (
              <p className="mt-6 text-sm text-muted">Создай первый класс — появится код, который ученики введут на «Пути».</p>
            )}
          </>
        )}
      </div>
    </Shell>
  );
}

function ClassView({ id, onChanged }: { id: string; onChanged: () => void }) {
  const [c, setC] = useState<ClassDetail | null>(null);
  const [error, setError] = useState(false);
  const [title, setTitle] = useState("Вариант ОГЭ");
  const [due, setDue] = useState("");
  const [goal, setGoal] = useState("");
  const [days, setDays] = useState("7");

  const load = useCallback(() => {
    apiFetch<ClassDetail>(`/api/v1/classes/${id}`).then(setC).catch(() => setError(true));
  }, [id]);
  useEffect(() => { load(); }, [load]);

  async function call(path: string, method: string, body?: unknown) {
    try {
      await apiFetch(path, { method, body: body ? JSON.stringify(body) : undefined });
    } catch {
      setError(true);
      return;
    }
    load();
    onChanged();
  }

  if (error) return <p className="mt-6 text-sm text-brick">Не получилось загрузить класс.</p>;
  if (!c) return <div className="mt-6"><Skeleton lines={5} /></div>;
  const suggested = Math.max(20, c.students.length * 15);     // ~15 верных ответов на ученика за неделю
  return (
    <section aria-label={`Класс ${c.name}`} className="mt-6 space-y-5">
      <div className="flex flex-wrap items-center gap-3 rounded-card border border-hairline bg-card p-4">
        <span className="text-sm text-muted">Код для учеников:</span>
        <span className="font-mono text-2xl tracking-widest text-ink" aria-label="Код класса">{c.code}</span>
        <Button variant="secondary" onClick={() => navigator.clipboard?.writeText(c.code)}>Копировать</Button>
        <Button variant="secondary" onClick={() => call(`/api/v1/classes/${c.id}/code`, "POST")}>Новый код</Button>
      </div>
      <ClassInvite code={c.code} className={c.name} />

      {c.students.length === 0 ? (
        <p className="rounded-card border border-dashed border-hairline px-6 py-8 text-center text-sm text-muted">
          В классе пока никого. Продиктуй код — ученики введут его в «Профиле», в карточке «Класс».
        </p>
      ) : (
        <div className="overflow-x-auto rounded-card border border-hairline bg-card">
          <table className="w-full border-collapse text-xs" aria-label="Тепловая карта класса">
            <thead>
              <tr className="text-muted">
                <th className="sticky left-0 bg-card px-3 py-2 text-left font-medium">Ученик</th>
                {NUMBERS.map((n) => <th key={n} className="px-1 py-2 font-mono font-normal">{n}</th>)}
                <th className="px-2 py-2 text-right font-medium">Прогноз</th>
                <th className="px-2 py-2 text-right font-medium">Серия</th>
                {c.assignments.map((a) => <th key={a.id} className="px-2 py-2 text-right font-medium">{a.title}</th>)}
                <th />
              </tr>
            </thead>
            <tbody>
              {c.students.map((s) => (
                <tr key={s.user_id} className="border-t border-hairline">
                  <td className="sticky left-0 whitespace-nowrap bg-card px-3 py-1.5 text-sm text-ink">
                    {s.name}
                    <span className="block text-[11px] text-muted">{s.last_active ? new Date(s.last_active).toLocaleDateString("ru-RU") : "ещё не решал"}</span>
                  </td>
                  {NUMBERS.map((n) => (
                    <td key={n} className="p-0.5">
                      <span title={s.numbers[n] === null ? "не решал" : `${Math.round((s.numbers[n] ?? 0) * 100)}% верных`}
                        className={`grid h-7 min-w-7 place-items-center rounded font-mono ${heat(s.numbers[n])}`}>
                        {s.numbers[n] === null ? "" : Math.round((s.numbers[n] ?? 0) * 100)}
                      </span>
                    </td>
                  ))}
                  <td className="px-2 text-right font-mono text-ink">{s.forecast ?? "—"}</td>
                  <td className="px-2 text-right font-mono text-ink">{s.streak}</td>
                  {c.assignments.map((a) => <td key={a.id} className="px-2 text-right font-mono text-ink">{s.assignments[a.id] ?? "—"}</td>)}
                  <td className="px-2 text-right">
                    <button onClick={() => { if (confirm(`Убрать ${s.name} из класса?`)) void call(`/api/v1/classes/${c.id}/members/${s.user_id}`, "DELETE"); }}
                      className="focus-ring text-[11px] text-muted hover:text-brick">убрать</button>
                  </td>
                </tr>
              ))}
              <tr className="border-t border-hairline text-muted">
                <td className="sticky left-0 bg-card px-3 py-1.5 font-medium">Класс</td>
                {NUMBERS.map((n) => (
                  <td key={n} className="p-0.5">
                    <span className={`grid h-7 min-w-7 place-items-center rounded font-mono ${heat(c.average[n])}`}>
                      {c.average[n] === null ? "" : Math.round((c.average[n] ?? 0) * 100)}
                    </span>
                  </td>
                ))}
                <td colSpan={3 + c.assignments.length} />
              </tr>
            </tbody>
          </table>
        </div>
      )}

      <div className="rounded-card border border-hairline bg-card p-4" aria-label="Челлендж класса" role="region">
        <p className="text-xs font-medium uppercase tracking-wide text-muted">Челлендж класса</p>
        {c.challenge ? (
          <div className="mt-2">
            <ChallengeBar ch={c.challenge} />
            {c.challenge.active && (
              <button onClick={() => { if (confirm("Остановить челлендж? Счёт пропадёт.")) void call(`/api/v1/classes/${c.id}/challenge`, "DELETE"); }}
                className="focus-ring mt-2 text-xs text-muted hover:text-brick">остановить</button>
            )}
          </div>
        ) : null}
        {!c.challenge?.active && (
          <form className="mt-2 flex flex-wrap items-center gap-2" onSubmit={(e) => {
            e.preventDefault();
            void call(`/api/v1/classes/${c.id}/challenge`, "POST", { goal: Number(goal || suggested), days: Number(days) });
            track("class_challenge_started", { goal: Number(goal || suggested), days: Number(days), students: c.students.length });
          }}>
            <span className="text-sm text-ink">Класс решает верно</span>
            <input type="number" min={10} max={5000} value={goal} placeholder={String(suggested)} onChange={(e) => setGoal(e.target.value)}
              aria-label="Цель: верных ответов" className="focus-ring w-24 rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink" />
            <span className="text-sm text-ink">заданий за</span>
            <select value={days} onChange={(e) => setDays(e.target.value)} aria-label="Срок челленджа"
              className="focus-ring rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink">
              <option value="7">неделю</option>
              <option value="14">две недели</option>
              <option value="3">три дня</option>
            </select>
            <Button type="submit">Запустить</Button>
          </form>
        )}
        <p className="mt-2 text-xs text-muted">
          Общая цель без рейтинга: ученики видят счёт класса и свой вклад, но не чужой. Считаются верные ответы в
          любых заданиях — пятиминутке, навыках, вариантах ОГЭ.
        </p>
      </div>

      <div className="rounded-card border border-hairline bg-card p-4">
        <p className="text-xs font-medium uppercase tracking-wide text-muted">Задание классу</p>
        <form className="mt-2 flex flex-wrap gap-2" onSubmit={(e) => {
          e.preventDefault();
          void call(`/api/v1/classes/${c.id}/assignments`, "POST", { title, due_date: due || null });
          track("class_assignment_created", {});
        }}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} aria-label="Название задания"
            className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink" />
          <input type="date" value={due} onChange={(e) => setDue(e.target.value)} aria-label="Срок"
            className="focus-ring rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink" />
          <Button type="submit">Выдать вариант ОГЭ</Button>
        </form>
        <p className="mt-2 text-xs text-muted">Результат — лучший вариант ОГЭ, который ученик начал после выдачи задания.</p>
      </div>

      <button onClick={() => { if (confirm(`Удалить класс «${c.name}»? Ученики останутся, но выйдут из класса.`)) void call(`/api/v1/classes/${c.id}`, "DELETE"); }}
        className="focus-ring text-sm text-muted hover:text-brick">Удалить класс</button>
    </section>
  );
}
