"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth, ApiError } from "@/lib/auth";
import { AuthPage } from "@/components/AuthPage";
import { PasswordField, SubmitButton, TextField, useEarlyInput } from "@/components/ui";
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

  // галочки и класс, выбранные до запуска скриптов (для полей ввода это делают сами TextField и PasswordField)
  const parentBox = useRef<HTMLInputElement>(null), consentBox = useRef<HTMLInputElement>(null), gradeList = useRef<HTMLSelectElement>(null);
  useEarlyInput(parentBox, asParent, (e) => setAsParent(e.target.checked));
  useEarlyInput(consentBox, consent, (e) => setConsent(e.target.checked));
  useEarlyInput(gradeList, grade, (e) => setGrade(e.target.value));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email || password.length < 8) {
      setError("Укажите почту и пароль от 8 символов");
      return;
    }
    if (asParent && !parentEmail.trim()) {
      setError("Укажите свою почту для еженедельного отчёта");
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
    <AuthPage title="Регистрация ученика">
      <form
        onSubmit={handleSubmit}
        className="bg-card border border-hairline rounded-card p-6 space-y-4"
      >
        <label className="flex items-center gap-2.5 text-sm text-ink cursor-pointer">
          <input ref={parentBox} type="checkbox" checked={asParent} onChange={(e) => setAsParent(e.target.checked)} className="focus-ring" />
          Я родитель, регистрирую ребёнка
        </label>
        {asParent && (
          <p className="text-xs text-muted leading-relaxed">
            Почта ребёнка будет его логином, пароль придумайте сами. На вашу почту придёт письмо с подтверждением,
            потом по воскресеньям отчёт о подготовке.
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
        <PasswordField
          label={asParent ? "Пароль для ребёнка" : "Пароль"}
          autoComplete="new-password"
          placeholder="Минимум 8 символов"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {asParent && (
          <TextField
            label="Ваша почта для еженедельного отчёта"
            type="email"
            autoComplete="off"
            value={parentEmail}
            onChange={(e) => setParentEmail(e.target.value)}
          />
        )}
        <label className="block">
          <span className="block text-sm font-medium text-ink mb-1.5">Класс</span>
          <select
            ref={gradeList}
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
            ref={consentBox}
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 focus-ring"
          />
          <ConsentText />
        </label>
        {error && <p role="alert" className="text-sm text-brick">{error}</p>}
        <SubmitButton disabled={submitting} className="w-full">
          {submitting ? "Создаём аккаунт…" : "Создать аккаунт"}
        </SubmitButton>
        <p className="text-center text-sm text-muted pt-1">
          <Link href="/login" className="inline-block py-2 -my-2 text-sigtext hover:underline focus-ring rounded">
            Уже есть аккаунт? Войти
          </Link>
        </p>
      </form>
    </AuthPage>
  );
}
