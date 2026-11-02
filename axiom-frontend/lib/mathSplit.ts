export type Part = { math: boolean; display: boolean; text: string };

// Модель (ассистент, подсказки, проверка) иногда экранирует обратную косую дважды: «\\frac{2}{3}\cdot…». KaTeX
// читает «\\» как перенос строки и рисует буквы «frac23». Двойную косую перед известной командой сводим к одной —
// так же, как canonical() в сервисе Валентины. Настоящий перенос «\\» (перед пробелом, цифрой, скобкой) не трогаем.
const COMMANDS = [
  "frac", "dfrac", "tfrac", "sqrt", "cdot", "times", "div", "pm", "mp", "le", "leq", "ge", "geq", "ne", "neq",
  "approx", "left", "right", "text", "mathrm", "infty", "pi", "alpha", "beta", "gamma", "Delta", "angle", "circ",
  "overline", "vec", "sin", "cos", "tg", "ctg", "log", "ln", "in", "cup", "cap", "varnothing", "emptyset",
  "Rightarrow", "Leftrightarrow", "to",
];
const DOUBLED = new RegExp(`\\\\\\\\(?=(?:${COMMANDS.join("|")})(?![A-Za-z]))`, "g");

export function normalizeTex(tex: string): string {
  return tex.replace(DOUBLED, "\\");
}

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
    parts.push({ math: true, display, text: normalizeTex((m[1] ?? m[2] ?? m[3] ?? m[4]).trim()) });
    last = index + m[0].length;
  }
  if (last < source.length) parts.push({ math: false, display: false, text: source.slice(last) });
  return parts;
}
