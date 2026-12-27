"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { AuthPage } from "@/components/AuthPage";
import { PasswordField, SubmitButton } from "@/components/ui";

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!token) {
      setError("Ссылка недействительна. Запросите новую на странице входа");
      return;
    }
    if (password.length < 8) {
      setError("Пароль должен быть не короче 8 символов");
      return;
    }
    if (password !== confirm) {
      setError("Пароли не совпадают");
      return;
    }
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token, new_password: password }),
      });
      setDone(true);
      setTimeout(() => router.replace("/login"), 2000);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Не удалось обновить пароль"
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (!token) {
    return (
      <div className="text-center">
        <p role="alert" className="text-sm text-brick">
          Ссылка недействительна. Проверьте, что перешли по полной ссылке из письма.
        </p>
        <Link
          href="/forgot-password"
          className="focus-ring mt-4 inline-block text-sm font-medium text-sigtext hover:underline"
        >
          Запросить новую ссылку
        </Link>
      </div>
    );
  }

  if (done) {
    return (
      <p role="status" className="text-sm text-teal text-center">
        Пароль обновлён! Перенаправляем на вход…
      </p>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <PasswordField
        label="Новый пароль"
        autoComplete="new-password"
        placeholder="Минимум 8 символов"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <PasswordField
        label="Повторите пароль"
        autoComplete="new-password"
        placeholder="Ещё раз"
        value={confirm}
        onChange={(e) => setConfirm(e.target.value)}
      />
      {error && <p role="alert" className="text-sm text-brick">{error}</p>}
      <SubmitButton disabled={submitting} className="w-full">
        {submitting ? "Сохраняем…" : "Сохранить новый пароль"}
      </SubmitButton>
    </form>
  );
}

export default function ResetPasswordPage() {
  return (
    <AuthPage title="Новый пароль">
      <div className="bg-card border border-hairline rounded-card p-6">
        <Suspense fallback={<p className="text-sm text-muted">Загрузка…</p>}>
          <ResetPasswordForm />
        </Suspense>
      </div>
    </AuthPage>
  );
}
