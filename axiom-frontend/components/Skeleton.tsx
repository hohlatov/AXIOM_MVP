/**
 * Скелетон вместо «Загрузка…»: серые плашки по форме будущего содержимого — экран выглядит готовым сразу,
 * а не пустым. Для скринридера — одна понятная надпись (role="status").
 */
export function Skeleton({ lines = 3, card = true, label = "Загрузка" }: { lines?: number; card?: boolean; label?: string }) {
  const widths = ["w-3/4", "w-full", "w-5/6", "w-2/3", "w-1/2"];
  return (
    <div role="status" aria-label={label} className={card ? "rounded-card border border-hairline bg-card p-5" : ""}>
      <div className="animate-pulse space-y-3 motion-reduce:animate-none">
        <div className="h-3 w-1/3 rounded bg-raised" />
        {Array.from({ length: lines }, (_, i) => (
          <div key={i} className={`h-3 rounded bg-raised ${widths[i % widths.length]}`} />
        ))}
      </div>
      <span className="sr-only">{label}…</span>
    </div>
  );
}
