"use client";

import { useEffect, useRef, useState } from "react";
import { Shell } from "@/components/Shell";
import { useHelpEnabled, useRequireAuth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { MathText } from "@/components/MathText";
import { VisualSpec } from "@/components/VisualSpec";
import { ReportProblem } from "@/components/ReportProblem";
import { SUBJECT_LABELS } from "@/lib/progress";
import { ENABLED_SUBJECTS, HAS_SUBJECT_CHOICE, Subject } from "@/lib/subjects";
import type { Catalogue } from "@/lib/skills";

type Source = { kind: string; title: string };
type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  visual_spec?: Record<string, unknown> | null;
};
type ChatResponse = {
  session_id: string;
  answer: string;
  sources: Source[];
  visual_spec: Record<string, unknown> | null;
  ai_used: boolean;
  diagnosis?: { id: string; step: number } | null;
};

type Known = { weak_topics: string[]; recent_mistakes: string[]; ai_enabled: boolean };

const SOURCE_KIND: Record<string, string> = { knowledge: "Тема", textbook: "Учебник" };
// Методические карточки — подсказка модели, как объяснять; ученику их названия ни о чём не говорят.
const studentSources = (sources?: Source[]) => (sources ?? []).filter((s) => s.kind !== "pedagogy");

// Стартовые вопросы — как у репетитора Валентины: с ними легче начать разговор по выбранной теме.
const STARTERS = [
  "Объясни эту тему простыми словами",
  "Покажи алгоритм решения по шагам",
  "Какие ошибки здесь встречаются чаще всего?",
  "Задай мне вопрос для проверки понимания",
];

const WELCOME = "Привет! Я AI-репетитор AXIOM. Могу объяснить тему, разобрать непонятный шаг или задать вопрос для проверки понимания. Напиши свой вопрос, разберёмся вместе.";

/** «AI-помощник» — экран Валентины (AITutorPage.jsx). Контрольной группе эксперимента его нет (docs/product/experiment-groups.md): в меню пункта нет,
 * сервер отвечает 404 — по прямой ссылке ученик видит, что раздела нет, а не ошибку. */
export default function AssistantPage() {
  const help = useHelpEnabled();
  if (!help) {
    return (
      <Shell>
        <div className="aiTutorShell"><p className="errorBox">Этот раздел недоступен.</p></div>
      </Shell>
    );
  }
  return <AssistantChat />;
}

function AssistantChat() {
  const { user, loading: authLoading } = useRequireAuth();
  const [subject, setSubject] = useState<Subject>("math");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // null — ответов ещё не было; false — ответил демо-режим сервиса, а не модель
  const [aiUsed, setAiUsed] = useState<boolean | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  // Тема разговора из каталога навыков (необязательно): репетитор отвечает в контексте подтемы
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [topicId, setTopicId] = useState("");
  const [subtopicId, setSubtopicId] = useState("");

  useEffect(() => {
    if (!user) return;
    apiFetch<Catalogue>("/api/v1/skills/catalogue").then(setCatalogue).catch(() => setCatalogue(null));
  }, [user]);
  const topics = catalogue?.sections.flatMap((s) => s.topics.map((t) => ({ ...t, section: s.title }))) ?? [];
  const topic = topics.find((t) => t.id === topicId);
  // Что ассистент знает об ученике — тот же контекст, что уходит модели (GET /assistant/context)
  const [known, setKnown] = useState<Known | null>(null);
  useEffect(() => {
    if (!user) return;
    apiFetch<Known>(`/api/v1/assistant/context?subject=${subject}`)
      .then(setKnown).catch(() => setKnown(null));
  }, [user, subject, messages.length]);
  const subtopic = topic?.subtopics.find((s) => s.id === subtopicId);

  useEffect(() => {
    const box = logRef.current;      // листаем только переписку, страница остаётся на месте
    box?.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    if (!user) return;
    // "при реальной отрисовке страницы", не при клике
    // по ссылке в меню — поэтому событие здесь, а не в Shell/навигации.
    track("AI_opened", { subject, entry_point: document.referrer ? "nav" : "direct_url" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  function startNewChat(newSubject: Subject) {
    setSubject(newSubject);
    setSessionId(null);
    setMessages([]);
    setError(null);
    setAiUsed(null);
  }

  async function send(preset?: string) {
    const text = (preset ?? input).trim();
    if (!text || sending) return;
    if (!preset) setInput("");
    setError(null);
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setSending(true);
    try {
      const res = await apiFetch<ChatResponse>("/api/v1/assistant/chat", {
        method: "POST",
        body: JSON.stringify(
          { ...(sessionId ? { session_id: sessionId } : { subject }), message: text, subtopic_id: subtopic?.id ?? null }
        ),
      });
      setSessionId(res.session_id);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.answer, sources: res.sources, visual_spec: res.visual_spec },
      ]);
      setAiUsed(res.ai_used);
      track("AI_message", {
        chat_session_id: res.session_id,
        subject,
        subtopic_id: subtopic?.id ?? null,
        starter: preset ? STARTERS.indexOf(preset) : null,
        message_length: text.length,
        response_length: res.answer.length,
        // Сервер говорит, ответила ли настоящая модель: без этого нельзя отличить
        // фиктивные сессии от реальных в ретроспективном анализе.
        is_mock: !res.ai_used,
        // Типичная ошибка, которую распознали правила, и шаг объяснения: код из каталога, без текста ученика
        mistake_id: res.diagnosis?.id ?? null,
        mistake_step: res.diagnosis?.step ?? null,
      });
    } catch (e) {
      // 429 и 503 — дневной лимит вопросов или бюджет ассистента: сервер объясняет сам
      const limited = e instanceof ApiError && (e.status === 429 || e.status === 503);
      setError(limited ? e.message : "Не удалось получить ответ. Попробуй ещё раз.");
      track("AI_message_failed", { subject, error_code: limited ? `http_${(e as ApiError).status}` : "request_failed" });
    } finally {
      setSending(false);
    }
  }

  if (authLoading || !user) return null;

  const aiOn = aiUsed ?? known?.ai_enabled;
  return (
    <Shell>
      <div className="aiTutorShell">
        <section className="aiTutorChat">
          <header className="aiTutorHeader">
            <div><span>Персональный помощник</span><h1>AI-репетитор</h1><p>Задавай вопросы по математике и проси объяснить непонятный шаг.</p></div>
            {aiOn !== undefined && <div className={aiOn ? "aiBadge on" : "aiBadge"}>{aiOn ? "AI подключён" : "Готовые объяснения"}</div>}
            {HAS_SUBJECT_CHOICE && ENABLED_SUBJECTS.map((s) => (
              <button key={s} type="button" aria-pressed={subject === s} className="sb" onClick={() => startNewChat(s)}>{SUBJECT_LABELS[s]}</button>
            ))}
            <button type="button" className="sb" onClick={() => startNewChat(subject)}>Начать новый диалог</button>
          </header>
          <div ref={logRef} className="chatMessages" role="log" aria-live="polite" aria-label="Диалог с помощником" tabIndex={0}>
            <article className="chatBubble assistant"><div className="chatRole">AXIOM</div>{WELCOME}</article>
            {messages.map((m, i) => (
              <article key={i} className={`chatBubble ${m.role}`}>
                <div className="chatRole">{m.role === "assistant" ? "AXIOM" : "Ты"}</div>
                {m.role === "user" ? m.content : (
                  <>
                    <MathText text={m.content} />
                    <VisualSpec spec={m.visual_spec} />
                    {studentSources(m.sources).length > 0 && (
                      <p className="chatSources">Использовано: {studentSources(m.sources).map((s) => `${SOURCE_KIND[s.kind] ?? "Источник"}: ${s.title}`).join(" · ")}</p>
                    )}
                    <div><ReportProblem kind="assistant" context={{ question: messages[i - 1]?.content ?? "", answer: m.content }} /></div>
                  </>
                )}
              </article>
            ))}
            {sending && <article className="chatBubble assistant" role="status"><div className="chatRole">AXIOM</div>Думаю…</article>}
          </div>
          {messages.length === 0 && (
            <div className="tutorStarters" aria-label="Готовые вопросы">
              {STARTERS.map((q) => <button key={q} type="button" disabled={sending} onClick={() => send(q)}>{q}</button>)}
            </div>
          )}
          {error && <p role="alert" className="errorBox">{error}</p>}
          <form className="chatComposer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <textarea aria-label="Вопрос AI-репетитору" rows={3} value={input} disabled={sending} onChange={(e) => setInput(e.target.value)}
                      onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(); } }}
                      placeholder="Например: почему при переносе через знак равенства меняется знак?" />
            <div><small>Enter — отправить · Shift+Enter — новая строка</small><button type="submit" className="sb primary" disabled={sending || !input.trim()}>Отправить ↑</button></div>
          </form>
        </section>

        <details className="tutorTopic">
          <summary>{subtopic ? `Тема разговора: ${subtopic.title}` : "Выбрать тему разговора"}</summary>
          {topics.length > 0 && (
            <div>
              <label>Тема
                <select aria-label="Тема" value={topicId} onChange={(e) => { setTopicId(e.target.value); setSubtopicId(""); }}>
                  <option value="">Свободный вопрос</option>
                  {topics.map((t) => <option key={t.id} value={t.id}>{t.section} · {t.title}</option>)}
                </select>
              </label>
              {topic && (
                <label>Подтема
                  <select aria-label="Подтема" value={subtopicId} onChange={(e) => setSubtopicId(e.target.value)}>
                    <option value="">Выбери подтему</option>
                    {topic.subtopics.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                  </select>
                </label>
              )}
            </div>
          )}
          {known && known.weak_topics.length > 0 && <p>Помощник учитывает слабые темы: {known.weak_topics.join(", ")}.</p>}
          {known && known.recent_mistakes.length > 0 && <p>И неисправленные ошибки: {known.recent_mistakes.length}.</p>}
          <p>Имя, почта и аккаунт модели не передаются.</p>
        </details>
      </div>
    </Shell>
  );
}
