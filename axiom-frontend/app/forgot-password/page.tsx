"use client";

import { useState } from "react";
import Link from "next/link";
import { apiFetch, ApiError } from "@/lib/api";
import { AuthPage } from "@/components/AuthPage";
import { SubmitButton, TextField } from "@/components/ui";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email) {
      setError("Укажите почту");
      return;
    }
    setSubmitting(true);
    try {
      // Backend всегда отвечает 202 одинаково, есть ли такой email или нет —
      // это защита от перебора. Ошибка здесь – сбой, лимит запросов или опечатка в адресе:
      // о существовании аккаунта она не говорит.
      await apiFetch("/api/v1/auth/password-reset/request", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setSubmitted(true);
    } catch (err) {
      if (!(err instanceof ApiError)) setError("Не удалось отправить. Проверьте интернет и попробуйте ещё раз");
      else setError(err.status === 422 ? "Проверьте адрес почты" : err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthPage title="Восстановление пароля">
      <div className="bg-card border border-hairline rounded-card p-6">
        {submitted ? (
          <div className="text-center">
            <p role="status" className="text-sm text-ink leading-relaxed">
              Если этот email зарегистрирован, на него отправлена ссылка для
              сброса пароля. Проверьте почту, ссылка действует 30 минут.
            </p>
            <Link
              href="/login"
              className="focus-ring mt-5 inline-block text-sm font-medium text-sigtext hover:underline"
            >
              Вернуться ко входу
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <p className="text-sm text-muted">
              Укажите почту, с которой регистрировались, и мы пришлём ссылку для
              сброса пароля.
            </p>
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            {error && <p role="alert" className="text-sm text-brick">{error}</p>}
            <SubmitButton disabled={submitting} className="w-full">
              {submitting ? "Отправляем…" : "Отправить ссылку"}
            </SubmitButton>
            <p className="text-center text-sm text-muted pt-1">
              <Link href="/login" className="inline-block py-2 -my-2 text-sigtext hover:underline focus-ring rounded">
                Вернуться ко входу
              </Link>
            </p>
          </form>
        )}
      </div>
    </AuthPage>
  );
}
