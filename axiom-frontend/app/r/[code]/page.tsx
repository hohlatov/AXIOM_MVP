"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { REF_KEY } from "@/lib/quiz";

/** Ссылка-приглашение друга /r/<код> (growth-features A4): запоминаем код и ведём на регистрацию (вошедшего — на путь). */
export default function ReferralLanding() {
  const { code } = useParams<{ code: string }>();
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    const clean = (code ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);
    if (clean) {
      try { localStorage.setItem(REF_KEY, clean); } catch { /* без хранилища приглашение не засчитается — не страшно */ }
    }
    if (!loading) router.replace(user ? "/path" : "/register");
  }, [code, loading, user, router]);

  return <p className="p-8 text-center text-sm text-muted">Открываем приглашение…</p>;
}
