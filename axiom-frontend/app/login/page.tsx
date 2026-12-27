"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth, ApiError, safeNext } from "@/lib/auth";
import { apiFetch, API_URL } from "@/lib/api";
import { track } from "@/lib/analytics";
import { AuthPage } from "@/components/AuthPage";
import { Button, PasswordField, SubmitButton, TextField } from "@/components/ui";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email || !password) {
      setError("Заполните email и пароль");
      return;
    }
    setSubmitting(true);
    try {
      await login(email, password);
      router.replace(safeNext(new URLSearchParams(window.location.search).get("next")));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось войти");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVkLogin() {
    try {
      const { authorize_url } = await apiFetch<{ authorize_url: string }>(
        "/api/v1/auth/vk/login"
      );
      track("vk_oauth_started");
      window.location.href = authorize_url;
    } catch {
      setError("VK ID временно недоступен");
    }
  }

  return (
    <AuthPage title="Вход" hint="Адаптивная подготовка к ОГЭ по математике">
      <form
        onSubmit={handleSubmit}
        className="bg-card border border-hairline rounded-card p-6 space-y-4"
      >
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <PasswordField
          label="Пароль"
          autoComplete="current-password"
          placeholder="••••••••"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <div className="flex justify-end -mt-2">
          <Link
            href="/forgot-password"
            className="focus-ring -my-3 py-3 text-xs text-sigtext hover:underline rounded"
          >
            Забыли пароль?
          </Link>
        </div>
        {error && <p role="alert" className="text-sm text-brick">{error}</p>}
        <SubmitButton disabled={submitting} className="w-full">
          {submitting ? "Входим…" : "Войти"}
        </SubmitButton>
        <Button type="button" variant="secondary" onClick={handleVkLogin} className="w-full">
          Войти через VK ID
        </Button>
        <p className="text-center text-sm text-muted pt-1">
          <Link href="/register" className="inline-block py-2 -my-2 text-sigtext hover:underline focus-ring rounded">
            Ещё нет аккаунта? Зарегистрироваться
          </Link>
        </p>
      </form>
    </AuthPage>
  );
}
