"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { MathText } from "@/components/MathText";
import { Skeleton } from "@/components/Skeleton";
import { Button, Notice, TextField } from "@/components/ui";
import { ApiError, apiDownload, apiFetch } from "@/lib/api";

/** Строка, на которую стоит посмотреть при разборе ошибок: ответ не принят или сервер упал. */
function problem(e: Entry): boolean {
  return e.title.startsWith("Ответ не принят") || /\(код 5\d\d\)/.test(e.details);
}

type Entry = {
  at: string; user_id: string | null; user: string | null; group: string | null; kind: string; title: string; details: string;
  device: string | null;
};
type UserRow = { id: string; email: string | null };

const KINDS: [string, string][] = [
  ["all", "Все"], ["answer", "Ответы"], ["practice", "Практика и занятия «Пути»"], ["action", "Действия"],
  ["event", "Переходы и события"], ["assistant", "Ассистент"],
];
const KIND_LABEL: Record<string, string> = {
  answer: "ответ", action: "действие", event: "событие", practice: "практика", assistant: "ассистент",
};

/**
 * Журнал действий учеников (только владелец и админы, docs/security/user-action-log.md): что делал ученик и когда —
 * действия на сервере, переходы по страницам, ответы в практике, вопросы ассистенту (без текста). Каждый просмотр и
 * выгрузка пишутся в журнал сотрудников.
 */
export default function ActionsPage() {
  return (
    <AdminShell title="Действия учеников" permission="actions.read">
      <Suspense fallback={<Skeleton lines={4} />}>
        <Actions />
      </Suspense>
    </AdminShell>
  );
}

function Actions() {
  const router = useRouter();
  const userId = useSearchParams().get("user") ?? "";
  const [kind, setKind] = useState("all");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [email, setEmail] = useState("");
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const query = useCallback(() => {
    const p = new URLSearchParams({ kind });
    if (userId) p.set("user_id", userId);
    if (since) p.set("since", since);
    if (until) p.set("until", until);
    return p.toString();
  }, [kind, userId, since, until]);

  useEffect(() => {
    setEntries(null);
    setError(null);
    apiFetch<Entry[]>(`/api/v1/admin/actions?${query()}`)
      .then(setEntries)
      .catch((e) => { setEntries([]); setError(e instanceof ApiError ? e.message : "Не удалось загрузить журнал"); });
  }, [query]);

  const showUser = (id: string | null) => router.replace(id ? `/admin/actions?user=${id}` : "/admin/actions");

  async function findUser(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const rows = await apiFetch<UserRow[]>(`/api/v1/admin/users?q=${encodeURIComponent(email.trim())}`).catch(() => []);
    if (rows.length) showUser(rows[0].id);
    else setError("Ученик не найден. Поиск — по точной почте, VK ID или id.");
  }

  return (
    <div className="space-y-4">
      <Notice>Видны действия, переходы, ответы в практике и факт вопроса ассистенту — без текста вопросов. Записи хранятся
        180 дней. Каждый просмотр и выгрузка пишутся в журнал сотрудников.</Notice>

      <div className="flex flex-wrap items-end gap-3">
        <form onSubmit={findUser} className="flex items-end gap-2">
          <TextField label="Ученик: точная почта, VK ID или id" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" variant="secondary" disabled={email.trim().length < 3}>Показать</Button>
        </form>
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-ink">Вид</span>
          <select value={kind} onChange={(e) => setKind(e.target.value)}
                  className="focus-ring rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink">
            {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <TextField label="С" type="date" value={since} onChange={(e) => setSince(e.target.value)} />
        <TextField label="По" type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        <Button variant="secondary" onClick={() => void apiDownload(`/api/v1/admin/actions/export.csv?${query()}`, "axiom-actions.csv")}>
          Скачать CSV
        </Button>
      </div>

      {userId && (
        <p className="text-sm text-ink">
          Только один ученик: <span className="font-mono text-xs">{userId}</span>{" "}
          <button type="button" onClick={() => showUser(null)} className="focus-ring text-teal underline">показать всех</button>
        </p>
      )}
      {error && <p role="alert" className="text-sm text-brick">{error}</p>}

      {!entries ? <Skeleton lines={6} /> : entries.length === 0 ? (
        <p className="text-sm text-muted">За выбранный период действий нет.</p>
      ) : (
        <div className="overflow-x-auto rounded-card border border-hairline bg-card">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr><th className="px-3 py-2">Когда</th><th className="px-3">Ученик</th><th className="px-3">Вид</th>
                <th className="px-3">Что</th><th className="px-3">Подробности</th>
                <th className="px-3">Устройство</th></tr>
            </thead>
            <tbody>
              {entries.map((e, i) => (
                <tr key={i} className="border-t border-hairline align-top">
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-xs">{new Date(e.at).toLocaleString("ru-RU")}</td>
                  <td className="px-3 py-2 font-mono text-xs">
                    {e.user_id && !userId ? (
                      <button type="button" onClick={() => showUser(e.user_id)} className="focus-ring text-teal underline">
                        {e.user ?? e.user_id.slice(0, 8)}
                      </button>
                    ) : (e.user ?? "—")}
                    {e.group === "control" && <span className="ml-1 text-muted">· контроль</span>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-xs text-muted">{KIND_LABEL[e.kind] ?? e.kind}</td>
                  <td className={`px-3 py-2 ${problem(e) ? "text-brick" : ""}`}>{e.title}</td>
                  {/* условия заданий и ответы — с формулами: KaTeX с trust:false, остальное React экранирует сам */}
                  <td className="px-3 py-2 text-xs text-muted"><MathText text={e.details} /></td>
                  <td className="px-3 py-2 text-xs text-muted">{e.device}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
