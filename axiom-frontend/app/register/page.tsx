"use client";

import { Logo } from "@/components/Logo";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth, ApiError } from "@/lib/auth";
import { Button, TextField } from "@/components/ui";
import { ConsentText } from "@/components/ConsentText";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [grade, setGrade] = useState("9");
  const [consent, setConsent] = useState(false);
  const [asParent, setAsParent] = useState(false);   // «Я родитель — регистрирую ребёнка» (growth-features A7)
  const [parentEmail, setParentEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email || password.length < 8) {
      setError("Email обязателен, пароль — от 8 символов");
      return;
    }
    if (asParent && !parentEmail.trim()) {
      setError("Укажите свою почту — на неё придёт еженедельный отчёт");
      return;
    }
    if (!consent) {
      setError("Нужно согласие родителя/законного представителя, чтобы продолжить");
      return;
    }
    setSubmitting(true);
    try {
      await register(email, password, grade ? Number(grade) : null, consent, asParent ? parentEmail.trim() : undefined);
      router.replace("/goal");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось зарегистрироваться");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <Logo className="text-2xl" />
          <p className="mt-2 text-sm text-muted">Регистрация ученика</p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="bg-card border border-hairline rounded-card p-6 space-y-4"
        >
          <label className="flex items-center gap-2.5 text-sm text-ink cursor-pointer">
            <input type="checkbox" checked={asParent} onChange={(e) => setAsParent(e.target.checked)} className="focus-ring" />
            Я родитель — регистрирую ребёнка
          </label>
          {asParent && (
            <p className="text-xs text-muted leading-relaxed">
              Укажите почту ребёнка — это его логин — и придумайте пароль: ребёнок будет входить с ними. На вашу почту придёт
              письмо с подтверждением, и по воскресеньям — отчёт о подготовке.
            </p>
          )}
          <TextField
            label={asParent ? "Почта ребёнка (логин)" : "Email"}
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <TextField
            label={asParent ? "Пароль для ребёнка" : "Пароль"}
            type="password"
            autoComplete="new-password"
            placeholder="Минимум 8 символов"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {asParent && (
            <TextField
              label="Ваша почта — для еженедельного отчёта"
              type="email"
              autoComplete="off"
              value={parentEmail}
              onChange={(e) => setParentEmail(e.target.value)}
            />
          )}
          <label className="block">
            <span className="block text-sm font-medium text-ink mb-1.5">Класс</span>
            <select
              value={grade}
              onChange={(e) => setGrade(e.target.value)}
              className="focus-ring w-full rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
            >
              <option value="9">9 класс</option>
              <option value="8">8 класс</option>
              <option value="10">10 класс</option>
              <option value="11">11 класс</option>
            </select>
          </label>
          <label className="flex items-start gap-2.5 text-sm text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 focus-ring"
            />
            <ConsentText />
          </label>
          {error && <p className="text-sm text-brick">{error}</p>}
          <Button type="submit" disabled={submitting} className="w-full">
            {submitting ? "Создаём аккаунт…" : "Создать аккаунт"}
          </Button>
          <p className="text-center text-sm text-muted pt-1">
            <Link href="/login" className="text-sigtext hover:underline focus-ring rounded">
              Уже есть аккаунт? Войти
            </Link>
          </p>
        </form>
      </div>
    </div>
  );
}
