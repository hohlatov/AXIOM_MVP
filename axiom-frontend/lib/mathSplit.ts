export type Part = { math: boolean; display: boolean; text: string };

/** Делит текст на обычные куски и формулы $...$ / $$...$$. Незакрытый «$» остаётся текстом. */
export function splitMath(source: string): Part[] {
  const parts: Part[] = [];
  const re = /\$\$([^$]+)\$\$|\$([^$\n]+)\$/g;
  let last = 0;
  for (const m of source.matchAll(re)) {
    const index = m.index ?? 0;
    if (index > last) parts.push({ math: false, display: false, text: source.slice(last, index) });
    parts.push({ math: true, display: m[1] !== undefined, text: (m[1] ?? m[2]).trim() });
    last = index + m[0].length;
  }
  if (last < source.length) parts.push({ math: false, display: false, text: source.slice(last) });
  return parts;
}
