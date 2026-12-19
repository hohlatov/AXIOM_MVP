"use client";

import { createPortal } from "react-dom";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { track } from "@/lib/analytics";
import { Button } from "./ui";

/** Канал обратной связи (P1, docs/roadmap/90-day-plan.md) — доступен из любого
 * защищённого экрана через Shell. Качественный сигнал (текст сообщения) —
 * в дополнение к количественной событийной аналитике, не вместо неё. */
export function FeedbackButton() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [status, setStatus] = useState<"idle" | "sent" | "error">("idle");

  function close() {
    setOpen(false);
    setStatus("idle");
    setMessage("");
  }

  async function submit() {
    if (!message.trim() || submitting) return;
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/feedback", {
        method: "POST",
        body: JSON.stringify({ message: message.trim(), page: pathname ?? undefined }),
      });
      track("feedback_submitted", { page: pathname, message_length: message.trim().length });
      setStatus("sent");
    } catch {
      setStatus("error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="focus-ring text-sm font-medium text-muted hover:text-ink"
      >
        Сообщить о проблеме
      </button>

      {open && createPortal(
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Сообщить о проблеме"
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 px-4"
          onClick={close}
        >
          <div
            className="w-full max-w-sm rounded-card border border-hairline bg-card p-6"
            onClick={(e) => e.stopPropagation()}
          >
            {status === "sent" ? (
              <>
                <p className="text-sm text-ink">Спасибо! Мы получили ваше сообщение.</p>
                <Button variant="secondary" onClick={close} className="mt-4 w-full">
                  Закрыть
                </Button>
              </>
            ) : (
              <>
                <p className="text-sm font-medium text-ink">Сообщить о проблеме</p>
                <p className="mt-1 text-xs text-muted">
                  Опишите, что пошло не так.
                </p>
                <textarea
                  autoFocus
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  rows={4}
                  placeholder="Что случилось?"
                  className="focus-ring mt-3 w-full rounded-lg border border-hairline bg-card px-3.5 py-2.5 text-sm text-ink placeholder:text-muted"
                />
                {status === "error" && (
                  <p className="mt-2 text-xs text-brick">Не удалось отправить. Попробуйте ещё раз.</p>
                )}
                <div className="mt-3 flex gap-2">
                  <Button onClick={submit} disabled={submitting || !message.trim()} className="flex-1">
                    {submitting ? "Отправляем…" : "Отправить"}
                  </Button>
                  <Button variant="secondary" onClick={close}>
                    Отмена
                  </Button>
                </div>
              </>
            )}
          </div>
        </div>,
        document.body,   // вне стеклянной карточки: внутри неё position: fixed считался бы от карточки
      )}
    </>
  );
}
