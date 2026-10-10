export type Part = { math: boolean; display: boolean; text: string };

/** Делит текст на обычные куски и формулы: $...$, $$...$$ и LaTeX-разделители \(...\), \[...\] (так записан банк
 * вариантов ОГЭ). Незакрытый «$» или «\(» остаётся текстом. */
export function splitMath(source: string): Part[] {
  const parts: Part[] = [];
  const re = /\$\$([^$]+)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$([^$\n]+)\$/g;
  let last = 0;
  for (const m of source.matchAll(re)) {
    const index = m.index ?? 0;
    if (index > last) parts.push({ math: false, display: false, text: source.slice(last, index) });
    const display = m[1] !== undefined || m[2] !== undefined;
    parts.push({ math: true, display, text: (m[1] ?? m[2] ?? m[3] ?? m[4]).trim() });
    last = index + m[0].length;
  }
  if (last < source.length) parts.push({ math: false, display: false, text: source.slice(last) });
  return parts;
}
