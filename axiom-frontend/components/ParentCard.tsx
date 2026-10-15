"use client";

import { useEffect, useState } from "react";
import { RailCard } from "@/components/WithRail";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";

type Parent = { email: string | null; confirmed: boolean };

/**
 * Отчёт родителю раз в неделю (growth-features A2): ученик указывает почту, родитель подтверждает её по ссылке,
 * дальше по воскресеньям — короткое письмо с учебными числами. Без подтверждения ничего не уходит.
 */
export function ParentCard() {
  const [p, setP] = useState<Parent | null>(null);
  const [email, setEmail] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { apiFetch<Parent>("/api/v1/parent").then(setP).catch(() => setP(null)); }, []);

  async function link(address: string) {
    setBusy(true);
    setNote(null);
    try {
      setP(await apiFetch<Parent>("/api/v1/parent", { method: "POST", body: JSON.stringify({ email: address }) }));
      setEmail("");
      setNote("Письмо отправлено — попроси родителя нажать «Подтвердить».");
      track("parent_link_requested", {});
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Не получилось отправить письмо");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      setP(await apiFetch<Parent>("/api/v1/parent", { method: "DELETE" }));
      setNote(null);
    } finally {
      setBusy(false);
    }
  }

  if (!p) return null;
  return (
    <RailCard title="Отчёт родителю">
      {!p.email ? (
        <form onSubmit={(e) => { e.preventDefault(); if (email.trim()) void link(email.trim()); }} className="space-y-2">
          <p className="text-sm text-ink">Раз в неделю родитель получит короткое письмо: сколько занимался, что освоил, прогноз.</p>
          <input type="email" aria-label="Почта родителя" placeholder="почта родителя" value={email} onChange={(e) => setEmail(e.target.value)}
                 className="focus-ring w-full rounded-lg border border-hairline bg-card px-2 py-1.5 text-sm text-ink" />
          <button type="submit" disabled={busy || !email.trim()}
                  className="focus-ring text-sm font-medium text-sigtext hover:underline disabled:opacity-50">Отправить приглашение</button>
        </form>
      ) : (
        <div className="space-y-2 text-sm">
          <p className="text-ink">
            {p.confirmed ? "Отчёт уходит по воскресеньям на " : "Ждём, когда родитель подтвердит почту "}
            <span className="font-mono">{p.email}</span>
          </p>
          <div className="flex flex-wrap gap-3">
            {!p.confirmed && (
              <button type="button" disabled={busy} onClick={() => p.email && link(p.email)}
                      className="focus-ring text-sigtext hover:underline">Отправить ещё раз</button>
            )}
            <button type="button" disabled={busy} onClick={remove} className="focus-ring text-muted hover:text-ink">Убрать</button>
          </div>
        </div>
      )}
      {note && <p role="status" className="mt-2 text-xs text-muted">{note}</p>}
      <p className="mt-2 text-xs text-muted">В отчёте только учебные числа — твои ответы и сообщения ассистенту родитель не увидит.</p>
    </RailCard>
  );
}
