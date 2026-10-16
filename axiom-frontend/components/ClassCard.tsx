"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ChallengeBar } from "@/components/ChallengeBar";
import { RailCard } from "@/components/WithRail";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import type { MyClasses } from "@/lib/classes";

/**
 * Класс на «Пути» у ученика: вступить по коду учителя (это согласие показывать ему сводку), задания от учителя,
 * выйти из класса. И вход в кабинет учителя для тех, кто ведёт свои классы.
 */
export const PENDING_JOIN_KEY = "axiom_join_code";

function readPendingCode(): string | null {
  try {
    return localStorage.getItem(PENDING_JOIN_KEY);
  } catch {
    return null;
  }
}

function clearPendingCode() {
  try { localStorage.removeItem(PENDING_JOIN_KEY); } catch { /* приватный режим — нечего чистить */ }
}

export function ClassCard() {
  const [mine, setMine] = useState<MyClasses | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [invited, setInvited] = useState(false);

  const load = useCallback(() => {
    apiFetch<MyClasses>("/api/v1/classes").then(setMine).catch(() => setMine(null));
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {   // пришёл по ссылке-приглашению учителя (/join) — код уже известен
    const pending = readPendingCode();
    if (pending) { setCode(pending); setInvited(true); }
  }, []);

  async function join() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/api/v1/classes/join", { method: "POST", body: JSON.stringify({ code, display_name: name }) });
      track("class_joined", { via_link: invited });
      clearPendingCode();
      setInvited(false);
      setCode("");
      setName("");
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Не получилось вступить");
    } finally {
      setBusy(false);
    }
  }

  async function leave(id: string, title: string) {
    if (!confirm(`Выйти из класса «${title}»? Учитель перестанет видеть твою сводку.`)) return;
    await apiFetch(`/api/v1/classes/${id}/membership`, { method: "DELETE" }).catch(() => {});
    load();
  }

  if (!mine) return null;
  return (
    <RailCard title="Класс">
      {mine.joined.length > 0 && (
        <ul className="space-y-1 text-sm">
          {mine.joined.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-2">
              <span className="text-ink">{c.name}</span>
              <button onClick={() => leave(c.id, c.name)} className="focus-ring text-xs text-muted hover:text-brick">выйти</button>
            </li>
          ))}
        </ul>
      )}
      {mine.challenges.map((ch) => (
        <div key={ch.id} className="mt-2 rounded-lg bg-paper px-3 py-2" aria-label={`Челлендж класса ${ch.class_name}`} role="region">
          <p className="mb-1 text-xs text-muted">Челлендж · {ch.class_name}</p>
          <ChallengeBar ch={ch} />
        </div>
      ))}
      {mine.assignments.length > 0 && (
        <ul className="mt-2 space-y-1.5 text-sm" aria-label="Задания от учителя">
          {mine.assignments.map((a) => (
            <li key={a.id} className="rounded-lg bg-paper px-3 py-2">
              <span className="block text-ink">{a.title}</span>
              <span className="text-xs text-muted">
                {a.class_name}{a.due_date ? ` · до ${new Date(a.due_date).toLocaleDateString("ru-RU")}` : ""} ·{" "}
                {a.points === null ? <Link href="/oge" className="text-sigtext hover:underline">начать вариант</Link>
                  : <span className="font-mono text-ink">{a.points} из {a.max_points}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); void join(); }}>
        {invited ? (
          <p className="rounded-md bg-indigo-soft px-2 py-1.5 text-xs text-sigtext">
            Тебя пригласили в класс — напиши, как тебя показать учителю, и нажми «Вступить». Учитель увидит только сводку
            по номерам ОГЭ, без твоей почты и ответов.
          </p>
        ) : (
          <p className="text-xs text-muted">Учитель дал код? Вступи — он увидит только сводку по номерам ОГЭ, без твоей почты и ответов.</p>
        )}
        <div className="flex gap-2">
          <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} maxLength={12} placeholder="Код класса"
            aria-label="Код класса" className="focus-ring w-28 rounded-lg border border-hairline bg-card px-2 py-1.5 font-mono text-sm uppercase text-ink" />
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} placeholder="Как тебя показать"
            aria-label="Имя для учителя" className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-2 py-1.5 text-sm text-ink" />
        </div>
        <Button type="submit" variant="secondary" disabled={busy || code.length < 4 || !name.trim()}>Вступить</Button>
        {error && <p className="text-xs text-brick">{error}</p>}
      </form>
      <Link href="/teacher" className="focus-ring mt-3 inline-block text-xs text-sigtext hover:underline">
        {mine.owned.length ? `Кабинет учителя · классов: ${mine.owned.length}` : "Я учитель → кабинет"}
      </Link>
    </RailCard>
  );
}
