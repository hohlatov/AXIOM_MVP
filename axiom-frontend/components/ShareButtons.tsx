"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";

// Код приглашения (A4) — один на ученика: запрашиваем один раз за загрузку страницы
let refCode: Promise<string | null> | null = null;
const myRefCode = () => (refCode ??= apiFetch<{ code: string }>("/api/v1/referral").then((r) => r.code).catch(() => null));

/**
 * «Поделиться» карточкой /s/… (growth-features R6 + A6): ВКонтакте, системное меню телефона, ссылка, картинка.
 * В ссылке — только числа карточки и код приглашения: друг, пришедший по ней, засчитается как приглашённый.
 */
export function ShareButtons({ path, text, what, onShare }: { path: string; text: string; what: string; onShare?: () => void }) {
  const [code, setCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [canShare, setCanShare] = useState(false);
  const [origin, setOrigin] = useState("");
  useEffect(() => {
    void myRefCode().then(setCode);
    setCanShare(typeof navigator.share === "function");
    setOrigin(window.location.origin);
  }, []);

  const link = `${origin}${path}${code ? `?r=${code}` : ""}`;
  const vk = `https://vk.com/share.php?url=${encodeURIComponent(link)}&title=${encodeURIComponent(text)}`;
  const btn = "focus-ring font-medium text-sigtext hover:underline";
  const report = (to: string) => { track("share_clicked", { what, to }); onShare?.(); };
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
      <a href={vk} target="_blank" rel="noopener noreferrer" className={btn} onClick={() => report("vk")}>
        ВКонтакте
      </a>
      {canShare && (
        <button type="button" className={btn} onClick={() => {
          report("system");
          navigator.share({ title: "AXIOM", text, url: link }).catch(() => { /* закрыли меню — не ошибка */ });
        }}>Поделиться…</button>
      )}
      <button type="button" className={btn} onClick={() => {
        void navigator.clipboard?.writeText(link);
        setCopied(true);
        report("copy");
      }}>{copied ? "Скопировано" : "Копировать ссылку"}</button>
      <a href={`${path}/card.png`} download className={btn} onClick={() => report("image")}>
        Картинка
      </a>
    </div>
  );
}
