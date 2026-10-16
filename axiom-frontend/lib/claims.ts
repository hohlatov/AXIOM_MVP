import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { QUIZ_KEY, REF_KEY } from "@/lib/quiz";

/**
 * После регистрации — один раз на первом открытии главной (раньше это делала карточка плана):
 * ответы теста «прогноз за 10 минут» переносятся в аккаунт (A1), код друга из /r/<код> привязывается (A4).
 * Ошибки не страшны: устаревший тест или неверный код просто пропускаем.
 */
export async function claimPending(): Promise<void> {
  let quizId: string | null = null;
  try { quizId = localStorage.getItem(QUIZ_KEY); } catch { /* без хранилища — переносить нечего */ }
  if (quizId) {
    try {
      const r = await apiFetch<{ claimed: number }>(`/api/v1/quiz/${quizId}/claim`, { method: "POST" });
      if (r.claimed) track("quiz_claimed", { answers: r.claimed });
    } catch { /* тест устарел */ }
    try { localStorage.removeItem(QUIZ_KEY); } catch { /* — */ }
  }
  let ref: string | null = null;
  try { ref = localStorage.getItem(REF_KEY); } catch { /* — */ }
  if (ref) {
    try {
      const r = await apiFetch<{ linked: boolean }>("/api/v1/referral/claim", { method: "POST", body: JSON.stringify({ code: ref }) });
      if (r.linked) track("referral_linked", {});
    } catch { /* неверный код */ }
    try { localStorage.removeItem(REF_KEY); } catch { /* — */ }
  }
}
