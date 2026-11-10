"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { track } from "@/lib/analytics";
import { Button } from "@/components/ui";
import { ConsentText } from "@/components/ConsentText";

type VkPayload = { code?: string; state?: string; device_id?: string };

function parsePayload(raw: string | null): VkPayload {
  if (!raw) return {};
  try {
    const data = JSON.parse(raw) as unknown;
    return data && typeof data === "object" ? (data as VkPayload) : {};
  } catch {
    return {};
  }
}

function VkCallbackInner() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const searchParams = useSearchParams();
  // VK ID возвращает code, state, device_id в адресе; одна из страниц его документации — одним JSON в «payload»
  const payload = parsePayload(searchParams.get("payload"));
  const code = searchParams.get("code") ?? payload.code ?? null;
  const state = searchParams.get("state") ?? payload.state ?? null;
  const deviceId = searchParams.get("device_id") ?? payload.device_id ?? null;
  const errorParam = searchParams.get("error");

  const [consent, setConsent] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (errorParam) {
      setError("VK не подтвердил авторизацию. Попробуйте войти ещё раз.");
      track("vk_oauth_failed", { error_code: errorParam });
    } else if (!code || !state || !deviceId) {
      setError("Отсутствует код авторизации от VK. Попробуйте войти ещё раз.");
      track("vk_oauth_failed", { error_code: "missing_code_or_state" });
    }
  }, [code, state, deviceId, errorParam]);

  async function finish() {
    if (!code || !state || !deviceId) return;
    if (!consent) {
      setError("Нужно согласие родителя/законного представителя, чтобы продолжить");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const params = new URLSearchParams({ code, state, device_id: deviceId, parental_consent: "true" });
      // Сессия приходит в httpOnly-cookie, тело ответа не нужно
      await apiFetch(`/api/v1/auth/vk/callback?${params.toString()}`);
      await refreshUser(); // иначе провайдер остался бы с «пользователя нет», и /path вернул бы на /login
      track("login", { method: "vk" });
      router.replace("/path");
    } catch (err) {
      track("vk_oauth_failed", { error_code: err instanceof Error ? err.message : "unknown" });
      setError(err instanceof Error ? err.message : "Не удалось войти через VK");
      setSubmitting(false);
    }
  }

  if (error) {
    return (
      <div className="text-center">
        <p className="text-sm text-brick">{error}</p>
        <a href="/login" className="focus-ring mt-4 inline-block text-sm font-medium text-sigtext hover:underline">
          Вернуться ко входу
        </a>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-ink leading-relaxed">
        Почти готово. Осталось подтвердить согласие на обработку персональных данных.
      </p>
      <label className="flex items-start gap-2.5 text-sm text-ink cursor-pointer">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          className="mt-0.5 focus-ring"
        />
        <ConsentText />
      </label>
      <Button onClick={finish} disabled={!consent || submitting} className="w-full">
        {submitting ? "Входим…" : "Продолжить"}
      </Button>
    </div>
  );
}

export default function VkCallbackPage() {
  return (
    <div className="min-h-screen bg-dot-grid flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <span className="font-display font-semibold tracking-tight text-2xl tracking-tight text-sigtext">
            AXIOM
          </span>
          <p className="mt-2 text-sm text-muted">Вход через VK ID</p>
        </div>
        <div className="bg-card border border-hairline rounded-card p-6">
          <Suspense fallback={<p className="text-sm text-muted">Загрузка…</p>}>
            <VkCallbackInner />
          </Suspense>
        </div>
      </div>
    </div>
  );
}
