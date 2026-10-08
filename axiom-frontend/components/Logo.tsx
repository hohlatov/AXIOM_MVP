/** Знак + слово AXIOM (концепция B). Знак — декоративный, имя читается из текста. */
export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 font-semibold tracking-wide text-ink ${className}`}>
      <span
        className="grid h-6 w-6 place-items-center rounded-md bg-indigo font-mono text-sm font-medium text-onprimary"
        aria-hidden="true"
      >
        A
      </span>
      AXIOM
    </span>
  );
}
