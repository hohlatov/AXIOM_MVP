import { MathText } from "@/components/MathText";
import type { OgeContext, OgeTable } from "@/lib/oge";

export function OgeTableView({ table }: { table: OgeTable }) {
  return (
    <div className="mt-4 overflow-x-auto rounded-lg border border-hairline">
      <table className="w-full text-sm">
        <thead className="bg-raised">
          <tr>{table.headers.map((h, i) => <th key={i} className="px-3 py-2 text-left font-medium text-ink">{h}</th>)}</tr>
        </thead>
        <tbody>
          {table.rows.map((row, r) => (
            <tr key={r} className="border-t border-hairline">
              {row.map((v, c) => <td key={c} className="px-3 py-2 font-mono text-ink">{String(v)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {table.caption && <p className="px-3 py-2 text-xs text-muted">{table.caption}</p>}
    </div>
  );
}

/** Общее условие заданий 1–5: текст с метками [IMAGE]/[MAP] (картинка) и [PRICE_TABLE] (таблица) — как у Валентины. */
export function OgeContextBlock({ context }: { context: OgeContext }) {
  return (
    <section aria-label="Общее условие заданий 1–5" className="rounded-card border border-hairline bg-card p-5">
      <p className="text-xs font-medium uppercase tracking-wide text-sigtext">Общее условие · задания 1–5</p>
      {context.subtopic && <h2 className="mt-1 font-display text-lg font-semibold text-ink">{context.subtopic}</h2>}
      <OgeConditionText context={context} />
    </section>
  );
}

/** Текст условия с картинкой и таблицей на своих местах; без рамки — для тренажёра. */
export function OgeConditionText({ context }: {
  context: { text: string; images: { url: string; caption?: string }[] | null; table: OgeTable | null };
}) {
  const image = context.images?.[0];
  const chunks = context.text.split(/(\[MAP\]|\[PRICE_TABLE\]|\[IMAGE\])/g);
  const usesTableMark = chunks.includes("[PRICE_TABLE]");
  const usesImageMark = chunks.some((c) => c === "[MAP]" || c === "[IMAGE]");
  return (
      <div className="mt-3 space-y-3 text-sm leading-relaxed text-ink">
        {chunks.map((chunk, i) => {
          if (chunk === "[MAP]" || chunk === "[IMAGE]") {
            return image ? <Figure key={i} url={image.url} caption={image.caption} /> : null;
          }
          if (chunk === "[PRICE_TABLE]") return context.table ? <OgeTableView key={i} table={context.table} /> : null;
          return chunk.trim() ? <p key={i}><MathText text={chunk} /></p> : null;
        })}
        {!usesImageMark && image && <Figure url={image.url} caption={image.caption} />}
        {!usesTableMark && context.table && <OgeTableView table={context.table} />}
      </div>
  );
}

function Figure({ url, caption }: { url: string; caption?: string }) {
  return (
    <figure className="text-center">
      {/* eslint-disable-next-line @next/next/no-img-element -- статичные картинки банка из /public, без оптимизации Next */}
      <img src={url} alt={caption || "Иллюстрация к условию"} className="mx-auto max-h-[420px] max-w-full rounded-lg bg-white" />
      {caption && <figcaption className="mt-1 text-xs text-muted">{caption}</figcaption>}
    </figure>
  );
}
