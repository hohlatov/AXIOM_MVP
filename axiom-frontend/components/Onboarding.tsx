"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { track } from "@/lib/analytics";
import { Button } from "./ui";

type Step = { title: string; body: string };

const STEPS: Step[] = [
  {
    title: "Коротко об AXIOM",
    body: "Подготовка к ОГЭ по математике и русскому. Сессии, карта навыков и журнал ошибок работают полностью; диагностика и ИИ-ассистент пока в упрощённой версии — мы их дорабатываем.",
  },
  {
    title: "Как заниматься",
    body: "Три сессии по 30–40 минут в неделю: разминка, одна тема в фокусе, работа над ошибками. Цель недели можно поменять, а на каникулы — поставить паузу.",
  },
  {
    title: "Что считается прогрессом",
    body: "Карта навыков меняется после каждого ответа. Ошибка — не штраф: разбери её, через день реши похожее задание — и она закроется. Это даёт больше XP, чем лёгкий верный ответ.",
  },
];

const storageKey = (userId: string) => `axiom_onboarding_seen_${userId}`;

/** Честный онбординг (P1, docs/roadmap/90-day-plan.md) — раньше после
 * регистрации пользователь сразу попадал на дашборд без единого объяснения
 * (docs/product/02-ux-ui-audit.md, п.2). Состояние "видел/не видел" — в
 * localStorage по user.id: отдельного поля в БД под это заводить не стали
 * (не критично, если один и тот же человек увидит онбординг дважды на
 * разных устройствах — docs/PRINCIPLES.md, не усложнять сверх необходимого). */
export function Onboarding({ userId }: { userId: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);

  useEffect(() => {
    try {
      if (!localStorage.getItem(storageKey(userId))) setOpen(true);
    } catch {
      // localStorage недоступен — не показываем, не блокируем продукт
    }
  }, [userId]);

  function finish(skipped: boolean) {
    try {
      localStorage.setItem(storageKey(userId), "1");
    } catch {
      // если сохранить не удалось — просто увидит онбординг ещё раз, не страшно
    }
    track("onboarding_completed", { steps_shown: STEPS.length, steps_completed: step + 1, skipped });
    setOpen(false);
  }

  if (!open) return null;

  const isLast = step === STEPS.length - 1;
  const current = STEPS[step];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Знакомство с AXIOM"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 px-4"
    >
      <div className="w-full max-w-sm rounded-card border border-hairline bg-card p-6">
        <div className="flex items-center gap-1.5">
          {STEPS.map((_, i) => (
            <span
              key={i}
              className={`h-1.5 flex-1 rounded-full ${i <= step ? "bg-indigo" : "bg-hairline"}`}
            />
          ))}
        </div>
        <p className="mt-4 font-display font-bold text-lg text-ink">{current.title}</p>
        <p className="mt-2 text-sm text-ink leading-relaxed">{current.body}</p>

        <div className="mt-6 flex items-center justify-between gap-3">
          <button
            onClick={() => finish(true)}
            className="focus-ring text-sm font-medium text-muted hover:text-ink"
          >
            Пропустить
          </button>
          <Button
            onClick={() => {
              if (isLast) {
                finish(false);
                router.push("/session");
              } else {
                setStep((s) => s + 1);
              }
            }}
          >
            {isLast ? "Начать первую сессию" : "Далее"}
          </Button>
        </div>
      </div>
    </div>
  );
}
