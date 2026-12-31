"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { trackLanding } from "@/lib/analytics";
import { useAuth } from "@/lib/auth";

/**
 * Гостю и поисковому роботу главная видна сразу, без JavaScript. У кого есть cookie входа (`session`), тот до ответа
 * сервера видит «Загрузка…» и уходит на «Путь»: главная перед ним не мелькает.
 */
export function LandingGate({ session, children }: { session: boolean; children: ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (user) router.replace("/path");
    else trackLanding();
  }, [user, loading, router]);

  if (user || (loading && session)) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper">
        <p className="text-sm text-muted">Загрузка…</p>
      </div>
    );
  }
  return children;
}
