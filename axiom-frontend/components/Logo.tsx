/** Слово AXIOM вразрядку, как в интерфейсе Валентины. */
export function Logo({ className = "" }: { className?: string }) {
  return <span className={`font-extrabold tracking-[.14em] text-ink ${className || "text-lg"}`}>AXIOM</span>;
}
