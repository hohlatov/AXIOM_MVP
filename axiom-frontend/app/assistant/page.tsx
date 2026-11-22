"use client";

import { useEffect, useRef, useState } from "react";
import { Shell } from "@/components/Shell";
import { useHelpEnabled, useRequireAuth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Notice } from "@/components/ui";
import { MathText } from "@/components/MathText";
import { VisualSpec } from "@/components/VisualSpec";
import { ReportProblem } from "@/components/ReportProblem";
import { SUBJECT_LABELS } from "@/lib/progress";
import { ENABLED_SUBJECTS, HAS_SUBJECT_CHOICE, Subject } from "@/lib/subjects";
import type { Catalogue } from "@/lib/skills";
import Link from "next/link";
import { RailCard, WithRail } from "@/components/WithRail";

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
};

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

/** Помощник. Контрольной группе эксперимента его нет (docs/product/experiment-groups.md): в меню пункта нет,
 * сервер отвечает 404 — по прямой ссылке ученик видит, что раздела нет, а не ошибку. */
export default function AssistantPage() {
  const help = useHelpEnabled();
  if (!help) {
    return (
      <Shell>
        <div className="max-w-xl"><Notice>Этот раздел недоступен.</Notice></div>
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
  const bottomRef = useRef<HTMLDivElement>(null);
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
  const [known, setKnown] = useState<{ weak_topics: string[]; recent_mistakes: string[] } | null>(null);
  useEffect(() => {
    if (!user) return;
    apiFetch<{ weak_topics: string[]; recent_mistakes: string[] }>(`/api/v1/assistant/context?subject=${subject}`)
      .then(setKnown).catch(() => setKnown(null));
  }, [user, subject, messages.length]);
  const subtopic = topic?.subtopics.find((s) => s.id === subtopicId);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!user) return;
    // "при реальной отрисовке страницы" (см. analytics-spec.md), не при клике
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
      });
    } catch (e) {
      // 429 и 503 — дневной лимит вопросов или бюджет ассистента: сервер объясняет сам
      const limited = e instanceof ApiError && (e.status === 429 || e.status === 503);
      setError(limited ? e.message : "Не удалось получить ответ. Попробуйте ещё раз.");
      track("AI_message_failed", { subject, error_code: limited ? `http_${(e as ApiError).status}` : "request_failed" });
    } finally {
      setSending(false);
    }
  }

  if (authLoading || !user) return null;

  return (
    <Shell>
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="font-display font-semibold tracking-tight text-2xl text-ink">ИИ-ассистент</h1>
        {HAS_SUBJECT_CHOICE && (
        <div className="flex gap-1 rounded-lg border border-hairline bg-card p-1">
          {ENABLED_SUBJECTS.map((s) => (
            <button
              key={s}
              onClick={() => startNewChat(s)}
              className={`focus-ring rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                subject === s ? "bg-indigo text-onprimary" : "text-muted hover:text-ink"
              }`}
            >
              {SUBJECT_LABELS[s]}
            </button>
          ))}
        </div>
        )}
      </div>

      {aiUsed === false && (
        <Notice className="mt-4 max-w-2xl">
          Помощник сейчас отвечает готовыми объяснениями. Тренажёр и проверка ответов работают как обычно.
        </Notice>
      )}

      <WithRail label="Контекст ассистента" mainClassName="mt-6 max-w-2xl xl:max-w-none" rail={
        <div className="xl:mt-6 space-y-4">
          <RailCard title="Что ассистент знает о тебе">
            {known && (known.weak_topics.length || known.recent_mistakes.length) ? (
              <div className="space-y-2 text-sm text-ink">
                {known.weak_topics.length > 0 && <p>Слабые темы: {known.weak_topics.join(", ")}</p>}
                {known.recent_mistakes.length > 0 && <p>Неисправленных ошибок: <span className="font-mono">{known.recent_mistakes.length}</span>, он учтёт их в объяснении</p>}
              </div>
            ) : (
              <p className="text-sm text-muted">Пока ничего: появится после первых ответов в заданиях.</p>
            )}
            <p className="mt-2 text-xs text-muted">Только это и выбранная тема. Имя, почта и аккаунт модели не передаются.</p>
          </RailCard>
          {subtopic && (
            <RailCard title="Тема разговора">
              <p className="text-sm text-ink">{subtopic.title}</p>
              <Link href="/skills" className="focus-ring mt-2 inline-block text-sm text-sigtext underline-offset-2 hover:underline">
                Потренировать в «Навыках» →
              </Link>
            </RailCard>
          )}
          <RailCard title="Как спрашивать">
            <ul className="list-disc space-y-1 pl-4 text-sm text-ink">
              <li>Вставь условие задачи целиком.</li>
              <li>Напиши, что уже получилось и где застрял.</li>
              <li>Попроси «не решай за меня, дай подсказку».</li>
            </ul>
          </RailCard>
        </div>
      }>
        {topics.length > 0 && (
          <div className="mb-3 flex flex-wrap items-end gap-2" aria-label="Тема разговора">
            <label className="min-w-0 flex-1 text-xs text-muted">
              Тема
              <select aria-label="Тема" value={topicId} onChange={(e) => { setTopicId(e.target.value); setSubtopicId(""); }}
                className="focus-ring mt-1 block w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink">
                <option value="">Свободный вопрос</option>
                {topics.map((t) => <option key={t.id} value={t.id}>{t.section} · {t.title}</option>)}
              </select>
            </label>
            {topic && (
              <label className="min-w-0 flex-1 text-xs text-muted">
                Подтема
                <select aria-label="Подтема" value={subtopicId} onChange={(e) => setSubtopicId(e.target.value)}
                  className="focus-ring mt-1 block w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink">
                  <option value="">Выбери подтему</option>
                  {topic.subtopics.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                </select>
              </label>
            )}
          </div>
        )}
        <div className="rounded-card border border-hairline bg-card flex flex-col h-[60vh] xl:h-[calc(100vh-13rem)]">
          <div className="flex-1 overflow-y-auto p-5 space-y-5" role="log" aria-live="polite" aria-label="Диалог с ассистентом">
            {messages.length === 0 && (
              <div className="mt-6 text-center">
                <p className="text-sm text-muted">
                  {subtopic ? <>Тема: «{subtopic.title}». Спроси что угодно или начни с готового вопроса.</>
                    : <>Задайте вопрос по теме «{SUBJECT_LABELS[subject]}», объясним простыми словами. Тему можно выбрать выше.</>}
                </p>
                {subtopic && (
                  <div className="mt-4 flex flex-wrap justify-center gap-2" aria-label="Готовые вопросы">
                    {STARTERS.map((q) => (
                      <button key={q} onClick={() => send(q)} disabled={sending}
                        className="focus-ring rounded-lg border border-hairline px-3 py-1.5 text-sm text-ink hover:bg-raised disabled:opacity-50">
                        {q}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {messages.map((m, i) => (
              m.role === "user" ? (
                <div key={i} className="flex justify-end">
                  <p className="max-w-[85%] rounded-lg border border-hairline bg-raised px-3.5 py-2 font-mono text-[15px] leading-relaxed text-ink">
                    {m.content}
                  </p>
                </div>
              ) : (
                <div key={i} className="border-l-2 border-ai pl-3.5 text-sm leading-relaxed text-ink">
                  <p className="font-mono text-xs text-muted flex items-center gap-2">
                    <span className="inline-block h-2 w-2 rounded-[2px] bg-ai" aria-hidden="true" />
                    ассистент
                  </p>
                  <div className="mt-1">
                    <MathText text={m.content} />
                    <VisualSpec spec={m.visual_spec} />
                  </div>
                  {studentSources(m.sources).length > 0 && (
                    <p className="mt-2 font-mono text-xs text-muted">
                      {studentSources(m.sources).map((s) => `${SOURCE_KIND[s.kind] ?? "Источник"}: ${s.title}`).join(" · ")}
                    </p>
                  )}
                  {i > 0 && (
                    <ReportProblem kind="assistant"
                                   context={{ question: messages[i - 1]?.content ?? "", answer: m.content }} />
                  )}
                </div>
              )
            ))}
            {sending && (
              <div className="border-l-2 border-ai pl-3.5 font-mono text-xs text-muted" role="status">
                ассистент печатает…
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <div className="border-t border-hairline p-3">
            {error && <p className="mb-2 text-xs text-brick px-1">{error}</p>}
            <div className="flex gap-2">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) void send(); }}
                placeholder="Введите вопрос…"
                className="focus-ring min-w-0 flex-1 rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink"
              />
              <button
                onClick={() => send()}
                disabled={sending || !input.trim()}
                className="focus-ring rounded-lg bg-indigo px-4 py-2.5 text-sm font-semibold text-onprimary hover:bg-indigo-hover disabled:opacity-50"
              >
                Отправить
              </button>
            </div>
          </div>
        </div>
      </WithRail>
    </Shell>
  );
}
