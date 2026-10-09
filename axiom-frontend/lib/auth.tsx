"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "./api";
import { getUtm, track } from "./analytics";

type User = {
  id: string;
  email: string | null;
  grade: number | null;
  parental_consent_given: boolean;
};

type AuthContextValue = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, grade: number | null, parentalConsent: boolean) => Promise<void>;
  logout: () => Promise<void>;
  /** Перечитать пользователя с сервера (после входа вне формы, например через VK). */
  refreshUser: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadUser() {
    try {
      const me = await apiFetch<User>("/api/v1/auth/me");
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUser();
  }, []);

  async function login(email: string, password: string) {
    try {
      // Токены приходят в httpOnly-cookie; тело ответа (для скриптов) здесь не нужно и не сохраняется.
      await apiFetch("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      await loadUser();
      track("login", { method: "email" });
    } catch (err) {
      track("login_failed", {
        method: "email",
        error_code: err instanceof ApiError ? String(err.status) : "network_error",
      });
      throw err;
    }
  }

  async function register(email: string, password: string, grade: number | null, parentalConsent: boolean) {
    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, grade, parental_consent: parentalConsent }),
      });
    } catch (err) {
      track("signup_failed", {
        method: "email",
        error_code: err instanceof ApiError ? String(err.status) : "network_error",
      });
      throw err;
    }
    track("signup", { grade, parental_consent: parentalConsent, method: "email", ...getUtm() });
    await login(email, password);
  }

  async function logout() {
    track("logout");
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" }); // backend стирает cookie сессии
    } catch {
      // сеть недоступна: локально ученика всё равно выводим из интерфейса
    }
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser: loadUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth должен использоваться внутри AuthProvider");
  return ctx;
}

/** Редиректит на /login, если пользователь не авторизован. Использовать в защищённых страницах. */
export function useRequireAuth() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  return { user, loading };
}

export { ApiError };
