"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui";

/**
 * Приглашение в класс для учителя (growth-features A3): ссылка /join?code=…, QR для проектора или распечатки.
 * Ученик открывает ссылку — код подставляется сам, вводить его руками не нужно. QR рисуется в браузере (SVG),
 * ссылка никуда не отправляется.
 */
export function ClassInvite({ code, className }: { code: string; className: string }) {
  const [svg, setSvg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const link = typeof window === "undefined" ? "" : `${window.location.origin}/join?code=${encodeURIComponent(code)}`;

  useEffect(() => {
    if (!link) return;
    QRCode.toString(link, { type: "svg", margin: 1, errorCorrectionLevel: "M" }).then(setSvg).catch(() => setSvg(null));
  }, [link]);

  function print() {
    const w = window.open("", "_blank", "width=700,height=900");
    if (!w || !svg) return;
    // Отдельный документ для печати: крупный QR, ссылка и код — для доски или раздачи ученикам
    w.document.write(`<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Класс ${escapeHtml(className)} — AXIOM</title>
      <style>body{font-family:system-ui,sans-serif;text-align:center;padding:40px;color:#111}h1{font-size:28px;margin:0 0 8px}
      .qr{width:360px;margin:24px auto}.code{font:700 40px/1 monospace;letter-spacing:.2em;margin:16px 0}p{font-size:18px}</style>
      </head><body><h1>Подготовка к ОГЭ в AXIOM</h1><p>Класс «${escapeHtml(className)}»</p>
      <div class="qr">${svg}</div><p>Наведите камеру телефона на код или откройте ссылку:</p>
      <p><b>${escapeHtml(link)}</b></p><p>Код класса</p><div class="code">${escapeHtml(code)}</div></body></html>`);
    w.document.close();
    w.focus();
    w.print();
  }

  return (
    <div className="mt-3 flex flex-wrap items-start gap-4 rounded-card border border-hairline bg-paper p-3">
      {svg && <div className="h-28 w-28 shrink-0 bg-white p-1" aria-label="QR-код приглашения в класс" role="img"
                   dangerouslySetInnerHTML={{ __html: svg }} />}
      <div className="min-w-0 flex-1 space-y-2 text-sm">
        <p className="text-ink">Ссылка-приглашение: ученик откроет — и класс подключится без ввода кода.</p>
        <p className="break-all font-mono text-xs text-muted">{link}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => { void navigator.clipboard?.writeText(link); setCopied(true); }}>
            {copied ? "Скопировано" : "Копировать ссылку"}
          </Button>
          <Button variant="secondary" onClick={print} disabled={!svg}>Распечатать лист для класса</Button>
        </div>
      </div>
    </div>
  );
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch] ?? ch);
}
