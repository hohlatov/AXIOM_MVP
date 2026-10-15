"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

/**
 * Страница родителя по ссылке из письма: подтвердить отчёты или отписаться. Действие — только по кнопке:
 * почтовые сервисы сами открывают ссылки из писем, и подтверждение не должно случиться без родителя.
 */
export function ParentTokenPage({ action, title, text, button }: {
  action: "confirm" | "unsubscribe";
  title: string;
  text: string;
  button: string;
}) {
  return (
    <div className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center"><Logo className="text-2xl" /></div>
        <div className="rounded-card border border-hairline bg-card p-6">
          <h1 className="text-lg font-semibold text-ink">{title}</h1>
          <Suspense fallback={null}><Body action={action} text={text} button={button} /></Suspense>
        </div>
      </div>
    </div>
  );
}

function Body({ action, text, button }: { action: "confirm" | "unsubscribe"; text: string; button: string }) {
  const token = useSearchParams().get("token") ?? "";
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function go() {
    setBusy(true);
    try {
      const r = await apiFetch<{ detail: string }>(`/api/v1/parent/${action}`, { method: "POST", body: JSON.stringify({ token }) });
      setResult({ ok: true, text: r.detail });
    } catch (e) {
      setResult({ ok: false, text: e instanceof ApiError ? e.message : "Не получилось — попробуйте позже" });
    } finally {
      setBusy(false);
    }
  }

  if (!token) return <p className="mt-3 text-sm text-ink">В ссылке нет кода — откройте её из письма целиком.</p>;
  if (result) {
    return (
      <div className="mt-3 space-y-3 text-sm">
        <p className={result.ok ? "text-teal" : "text-brick"}>{result.text}</p>
        <Link href="/" className="text-sigtext underline">На сайт AXIOM</Link>
      </div>
    );
  }
  return (
    <div className="mt-3 space-y-4">
      <p className="text-sm text-ink">{text}</p>
      <Button onClick={go} disabled={busy} className="w-full">{busy ? "Секунду…" : button}</Button>
      <p className="text-xs text-muted">
        <Link href="/privacy" className="underline">Политика обработки персональных данных</Link>
      </p>
    </div>
  );
}
