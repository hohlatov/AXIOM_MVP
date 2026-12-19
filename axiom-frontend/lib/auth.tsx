"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "./api";
import { getUtm, track } from "./analytics";
import { resetGame } from "./game";

type User = {
  id: string;
  email: string | null;
  grade: number | null;
  parental_consent_given: boolean;
  has_password: boolean;
  staff_role: "owner" | "team" | "viewer" | null;   // сотрудник — в шапке ссылка «Админка»
  // Эксперимент (docs/product/experiment-groups.md): control — без помощника, подсказок и пояснений
  experiment_group?: "full" | "control";
};

type AuthContextValue = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, grade: number | null, parentalConsent: boolean, parentEmail?: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Удалить аккаунт и все данные. Ошибки (неверный пароль, лимит) пробрасываются в форму.
   * Пользователя в контексте не обнуляет: страница сама уходит полной перезагрузкой, иначе защита страницы
   * успела бы увести на /login раньше, чем ученик увидит подтверждение. */
  deleteAccount: (confirm: string, password: string | null) => Promise<void>;
  /** Перечитать пользователя с сервера (после входа вне формы, например через VK). */
  refreshUser: () => Promise<void>;
};

/** Ученик вышел сам: после нового входа он попадает на главную, а не обратно в настройки, где нажал «Выйти». */
let loggedOut = false;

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

  async function register(email: string, password: string, grade: number | null, parentalConsent: boolean, parentEmail?: string) {
    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, grade, parental_consent: parentalConsent, parent_email: parentEmail || undefined }),
      });
    } catch (err) {
      track("signup_failed", {
        method: "email",
        error_code: err instanceof ApiError ? String(err.status) : "network_error",
      });
      throw err;
    }
    track("signup", { grade, parental_consent: parentalConsent, method: "email", by_parent: !!parentEmail, ...getUtm() });
    await login(email, password);
  }

  async function logout() {
    track("logout");
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" }); // backend стирает cookie сессии
    } catch {
      // сеть недоступна: локально ученика всё равно выводим из интерфейса
    }
    resetGame();
    loggedOut = true;
    setUser(null);
  }

  async function deleteAccount(confirm: string, password: string | null) {
    await apiFetch("/api/v1/auth/delete-account", { method: "POST", body: JSON.stringify({ confirm, password }) });
    // Событие уходит анонимным: аккаунта уже нет, а число удалений нужно знать.
    track("account_deleted");
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, deleteAccount, refreshUser: loadUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth должен использоваться внутри AuthProvider");
  return ctx;
}

/** Показывать ли помощь (помощник, подсказки, «Решим вместе», теорию). Контрольной группе эксперимента — нет;
 * сервер эти эндпоинты для неё и так закрывает, интерфейс просто не показывает кнопки. */
export function useHelpEnabled(): boolean {
  return useAuth().user?.experiment_group !== "control";
}

/**
 * Куда вернуть после входа (?next= у /login): только наш же путь — «/…», не «//host» и не «/\host»,
 * иначе ссылка «войти» превращается в переадресацию на чужой сайт.
 */
export function safeNext(next: string | null | undefined, fallback = "/path"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\") || next.startsWith("/login")) return fallback;
  return next;
}

/** Редиректит на /login, если пользователь не авторизован; после входа вернёт сюда же (ссылки из писем). */
export function useRequireAuth() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (user) loggedOut = false;
    if (!loading && !user) {
      const here = window.location.pathname + window.location.search;
      router.replace(loggedOut || here === "/" || here.startsWith("/path") ? "/login" : `/login?next=${encodeURIComponent(here)}`);
    }
  }, [loading, user, router]);

  return { user, loading };
}

export { ApiError };
