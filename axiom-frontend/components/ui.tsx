"use client";

import { ButtonHTMLAttributes, ChangeEvent, InputHTMLAttributes, ReactNode, RefObject, useEffect, useId, useRef, useState } from "react";

/* Вид классов ui-button* – в styles/components.css. */

/** Ненавязчивая пометка честного статуса функции — используется там, где
 * функциональность пока упрощённая версия того, что заявлено. */
export function Notice({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div
      role="note"
      className={`rounded-lg border border-amber/30 bg-amber-soft px-4 py-3 text-sm text-ink leading-relaxed ${className}`}
    >
      {children}
    </div>
  );
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const base =
    "ui-button focus-ring inline-flex items-center justify-center rounded-lg px-4 py-2.5 text-sm font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed";
  const styles = {
    primary: "ui-button-primary bg-indigo text-onprimary hover:bg-indigo-hover",
    secondary: "ui-button-secondary bg-transparent border border-hairline text-ink hover:bg-paper",
    // необратимые действия (удаление аккаунта): контур, а не заливка — читается в обеих темах
    danger: "bg-transparent border border-brick text-brick hover:bg-brick-soft",
  }[variant];
  return <button className={`${base} ${styles} ${className}`} {...props} />;
}

/** Кнопка отправки формы. До запуска скриптов неактивна: иначе нажатие или Enter перезагрузит страницу и сотрёт введённое. */
export function SubmitButton({ disabled, ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return <Button type="submit" disabled={disabled || !ready} {...props} />;
}

/** Страница приходит готовой, и ученик может заполнить поле раньше, чем запустятся скрипты. React о таком вводе не знает
 * и стирает его, поэтому при запуске передаём форме то, что уже стоит на экране. */
export function useEarlyInput<E extends HTMLInputElement | HTMLSelectElement>(
  field: RefObject<E>, state: string | boolean | undefined, onChange?: (e: ChangeEvent<E>) => void,
) {
  useEffect(() => {
    const el = field.current;
    if (!el || state === undefined) return;
    const shown = typeof state === "boolean" ? (el as HTMLInputElement).checked : el.value;
    if (shown !== state) onChange?.({ target: el, currentTarget: el } as unknown as ChangeEvent<E>);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- один раз, при запуске
  }, []);
}

export function TextField({ label, error, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  const input = useRef<HTMLInputElement>(null);
  useEarlyInput(input, props.value as string | undefined, props.onChange);
  return (
    <label className="block">
      <span className="block text-sm font-medium text-ink mb-1.5">{label}</span>
      <input
        ref={input}
        className={`focus-ring w-full rounded-lg border ${
          error ? "border-brick" : "border-hairline"
        } bg-card px-3.5 py-2.5 text-sm text-ink placeholder:text-muted ${className}`}
        {...props}
      />
      {error && <span className="mt-1 block text-xs text-brick">{error}</span>}
    </label>
  );
}

/** Пароль с кнопкой «Показать». Кнопка вне <label>, чтобы не попасть в имя поля; к какому полю она относится, говорит описание. */
export function PasswordField({ label, ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "id" | "className"> & { label: string }) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEarlyInput(input, props.value as string | undefined, props.onChange);
  useEffect(() => {
    const form = input.current?.form, hide = () => setVisible(false);     // после отправки пароль на экране не остаётся
    form?.addEventListener("submit", hide);
    return () => form?.removeEventListener("submit", hide);
  }, []);
  return (
    <div>
      <label id={`${id}-label`} htmlFor={id} className="block text-sm font-medium text-ink mb-1.5">{label}</label>
      <div className="relative">
        {/* spellCheck: браузер не должен отправлять открытый пароль на проверку правописания; ms-reveal – своя кнопка Edge */}
        <input
          {...props}
          ref={input}
          id={id}
          type={visible ? "text" : "password"}
          spellCheck={false}
          autoCapitalize="none"
          autoCorrect="off"
          className="focus-ring w-full rounded-lg border border-hairline bg-card py-2.5 pl-3.5 pr-28 text-sm text-ink placeholder:text-muted [&::-ms-reveal]:hidden"
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-describedby={`${id}-label`}
          className="focus-ring absolute inset-y-0 right-0 rounded-lg px-3.5 text-sm font-medium text-sigtext hover:underline"
        >
          {visible ? "Скрыть" : "Показать"}
        </button>
      </div>
    </div>
  );
}
