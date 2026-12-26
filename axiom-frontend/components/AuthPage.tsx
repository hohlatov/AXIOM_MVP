import type { ReactNode } from "react";

import { Logo } from "@/components/Logo";

/** Каркас страниц входа, регистрации и восстановления пароля. hint – подпись вместо видимого заголовка:
 * тогда title слышит только экранный диктор. */
export function AuthPage({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <main className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <Logo className="text-2xl" />
          <h1 className={hint ? "sr-only" : "mt-2 text-sm text-muted"}>{title}</h1>
          {hint && <p className="mt-2 text-sm text-muted">{hint}</p>}
        </div>
        {children}
      </div>
    </main>
  );
}
