import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { LEGAL_UPDATED } from "@/lib/legal";

/** Оформление юридических страниц: читаются без входа, ссылки на них — из регистрации и подвала. */
export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-dot-grid px-4 py-10">
      <article className="mx-auto max-w-3xl rounded-card border border-hairline bg-card p-6 sm:p-10">
        <Link href="/" className="inline-block focus-ring">
          <Logo className="text-xl" />
        </Link>
        <h1 className="mt-6 text-2xl font-semibold text-ink">{title}</h1>
        <p className="mt-1 text-xs text-muted">Редакция от {LEGAL_UPDATED}</p>
        <div className="legal mt-6 space-y-4 text-sm leading-relaxed text-ink">{children}</div>
        <p className="mt-10 border-t border-hairline pt-4 text-xs text-muted">
          <Link href="/privacy" className="underline">Политика обработки персональных данных</Link>
          {" · "}
          <Link href="/consent" className="underline">Согласие на обработку персональных данных</Link>
        </p>
      </article>
    </div>
  );
}

export function H2({ children }: { children: ReactNode }) {
  return <h2 className="pt-4 text-base font-semibold text-ink">{children}</h2>;
}

export function List({ children }: { children: ReactNode }) {
  return <ul className="list-disc space-y-1 pl-5">{children}</ul>;
}
