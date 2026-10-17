"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { MathText } from "@/components/MathText";
import { Button, Notice, TextField } from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";

/**
 * Новое задание (команда, шаг 3б): номер ОГЭ 6–19 или тема занятий. Создаётся черновиком (снято с выдачи): открывается
 * карточка — проверить, как видит ученик, и опубликовать. Блоки 1–5, часть 2 и задания с рисунком — через банк.
 */
export default function NewTaskPage() {
  return (
    <AdminShell title="Новое задание" permission="content.edit">
      <NewTask />
    </AdminShell>
  );
}

function NewTask() {
  const router = useRouter();
  const [kind, setKind] = useState<"oge" | "topic">("oge");
  const [number, setNumber] = useState("9");
  const [topic, setTopic] = useState("");
  const [topics, setTopics] = useState<string[]>([]);
  const [subtopic, setSubtopic] = useState("");
  const [difficulty, setDifficulty] = useState("2");
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState("");
  const [answer, setAnswer] = useState("");
  const [explanation, setExplanation] = useState("");
  const [probe, setProbe] = useState("");
  const [probeResult, setProbeResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { apiFetch<string[]>("/api/v1/admin/content/topics").then(setTopics).catch(() => {}); }, []);

  const optionList = options.split("\n").map((s) => s.trim()).filter(Boolean);

  async function check() {
    setProbeResult(null);
    try {
      const r = await apiFetch<{ correct: boolean; normalized: string; expected: string }>("/api/v1/admin/content/check-answer", {
        method: "POST", body: JSON.stringify({ correct_answer: answer, answer: probe, options: optionList.length ? optionList : null }),
      });
      setProbeResult(r.correct ? `✓ Засчитается (${r.normalized})` : `✗ Не засчитается: ученик «${r.normalized}», эталон «${r.expected}»`);
    } catch (e) {
      setProbeResult(e instanceof ApiError ? e.message : "Не получилось проверить");
    }
  }

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await apiFetch<{ id: string }>("/api/v1/admin/content/tasks", {
        method: "POST",
        body: JSON.stringify({
          oge_number: kind === "oge" ? Number(number) : null, topic: kind === "oge" ? topic || `Задание ${number}` : topic,
          subtopic_title: subtopic || null, difficulty: Number(difficulty), question, options: optionList.length ? optionList : null,
          correct_answer: answer, explanation,
        }),
      });
      router.push(`/admin/content/${r.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не получилось создать задание");
      setBusy(false);
    }
  }

  const input = "w-full rounded-md border border-hairline bg-card px-2 py-1.5 text-sm text-ink focus-ring";
  return (
    <form onSubmit={create} className="max-w-3xl space-y-4">
      <p className="text-sm"><Link href="/admin/content" className="text-sigtext hover:underline">← Все задания</Link></p>
      <Notice>Задание создаётся черновиком. Ученики его не увидят, пока вы не нажмёте «Вернуть в выдачу» в его карточке.
        Формулы пишутся в $…$, как в банке: $x^2$, $\frac{"{1}"}{"{2}"}$.</Notice>

      <fieldset className="space-y-2 text-sm">
        <legend className="font-medium text-ink">Куда</legend>
        <label className="flex items-center gap-2"><input type="radio" checked={kind === "oge"} onChange={() => setKind("oge")} /> Номер ОГЭ (6–19)</label>
        <label className="flex items-center gap-2"><input type="radio" checked={kind === "topic"} onChange={() => setKind("topic")} /> Тема занятий и тренажёра</label>
      </fieldset>
      {kind === "oge" ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm text-ink">Номер
            <select value={number} onChange={(e) => setNumber(e.target.value)} className={`mt-1 ${input}`}>
              {Array.from({ length: 14 }, (_, i) => i + 6).map((n) => <option key={n} value={n}>№{n}</option>)}
            </select>
          </label>
          <TextField label="Тема (как в банке, например «Уравнения»)" value={topic} onChange={(e) => setTopic(e.target.value)} />
        </div>
      ) : (
        <label className="block text-sm text-ink">Тема
          <select value={topic} onChange={(e) => setTopic(e.target.value)} className={`mt-1 ${input}`} required>
            <option value="">выберите</option>
            {topics.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField label="Подтема (необязательно)" value={subtopic} onChange={(e) => setSubtopic(e.target.value)} />
        <label className="text-sm text-ink">Сложность
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)} className={`mt-1 ${input}`}>
            {[1, 2, 3, 4, 5].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
      </div>

      <label className="block text-sm text-ink">Условие
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={4} className={`mt-1 font-mono ${input}`} required />
      </label>
      {question && <div className="rounded-md border border-hairline bg-card p-3 text-sm text-ink"><span className="text-xs text-muted">Как увидит ученик: </span><MathText text={question} /></div>}

      <label className="block text-sm text-ink">Варианты ответа, каждый с новой строки (пусто, если ответ вводится)
        <textarea value={options} onChange={(e) => setOptions(e.target.value)} rows={3} className={`mt-1 font-mono ${input}`} />
      </label>
      <TextField label={optionList.length ? "Правильный ответ (номер верного варианта)" : "Правильный ответ"} value={answer}
                 onChange={(e) => setAnswer(e.target.value)} />
      <div className="flex flex-wrap items-end gap-2 rounded-md border border-hairline p-3">
        <div className="min-w-0 flex-1"><TextField label="Проверить: так напишет ученик" value={probe} onChange={(e) => setProbe(e.target.value)} /></div>
        <Button type="button" variant="secondary" disabled={!answer || !probe} onClick={check}>Засчитается?</Button>
        {probeResult && <p className="w-full text-sm text-ink">{probeResult}</p>}
      </div>

      <label className="block text-sm text-ink">Разбор (виден ученику после ответа)
        <textarea value={explanation} onChange={(e) => setExplanation(e.target.value)} rows={4} className={`mt-1 font-mono ${input}`} required />
      </label>
      {error && <p className="text-sm text-brick">{error}</p>}
      <Button type="submit" disabled={busy || !question || !answer || !explanation || (kind === "topic" && !topic)}>
        {busy ? "Создаём…" : "Создать черновик"}
      </Button>
    </form>
  );
}
