"use client";

import { useEffect, useState } from "react";
import { RailCard } from "@/components/WithRail";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";

type Referral = {
  code: string; invited: number; rewarded: number; friend_min_answers: number;
  reward: Record<string, number>; bonus_active: Record<string, number>;
};

/**
 * «Позови друга» (growth-features A4): своя ссылка; когда друг решит 10 заданий — обоим на неделю +проверки решений
 * части 2 и +подсказки. Кто именно пришёл, не показываем — только числа.
 */
export function InviteCard() {
  const [r, setR] = useState<Referral | null>(null);
  const [copied, setCopied] = useState(false);
  useEffect(() => { apiFetch<Referral>("/api/v1/referral").then(setR).catch(() => setR(null)); }, []);
  if (!r) return null;
  const link = `${window.location.origin}/r/${r.code}`;
  const vk = `https://vk.com/share.php?url=${encodeURIComponent(link)}&title=${encodeURIComponent("Готовлюсь к ОГЭ по математике в AXIOM. Присоединяйся!")}`;
  const bonus = (r.bonus_active.oge_grade ?? 0) + (r.bonus_active.hint ?? 0) > 0;
  return (
    <RailCard title="Позови друга">
      <p className="text-sm text-ink">
        Когда друг решит {r.friend_min_answers} заданий, вам обоим на неделю: +{r.reward.oge_grade} проверок решений части 2
        и +{r.reward.hint} подсказок.
      </p>
      <p className="mt-2 break-all font-mono text-xs text-muted">{link}</p>
      <div className="mt-2 flex flex-wrap gap-3 text-sm">
        <button type="button" onClick={() => { void navigator.clipboard?.writeText(link); setCopied(true); track("invite_copied", {}); }}
                className="focus-ring font-medium text-sigtext hover:underline">{copied ? "Скопировано" : "Копировать ссылку"}</button>
        <a href={vk} target="_blank" rel="noopener noreferrer" onClick={() => track("invite_vk_shared", {})}
           className="focus-ring font-medium text-sigtext hover:underline">Поделиться ВКонтакте</a>
      </div>
      <p className="mt-2 text-xs text-muted">
        Пришло друзей: <span className="font-mono text-ink">{r.invited}</span>, решили {r.friend_min_answers} заданий:{" "}
        <span className="font-mono text-ink">{r.rewarded}</span>.
        {bonus && <> Бонус действует: +{r.bonus_active.oge_grade} проверок, +{r.bonus_active.hint} подсказок в день.</>}
      </p>
    </RailCard>
  );
}
