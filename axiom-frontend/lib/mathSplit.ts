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

// Эти записи KaTeX рисует только отдельной строкой, внутри фразы показал бы ошибку
const DISPLAY_ONLY = /\\tag\b|\\begin\{(align|alignat|gather|equation|CD)\*?\}/;
// После комментария % или такого конца приклеенный знак пропал бы или стал индексом
const NO_SIGN = /(^|[^\\])%|[\\_^]$/;

/** Делит текст на обычные куски и формулы: $...$, $$...$$ и LaTeX-разделители \(...\), \[...\] (так записан банк
 * вариантов ОГЭ). Незакрытый «$» или «\(» остаётся текстом.
 *
 * $$...$$ и \[...\] выносятся на отдельную строку, только если формула стоит сама по себе: одна в строке или после
 * законченной фразы (примеры уроков: «Диаметр вдвое больше радиуса. $$d=14.$$»). В банке ОГЭ так записаны и формулы
 * внутри фраз («искомый радиус $$R$$.»). Внутри фразы формула остаётся в строке, но с крупными дробями
 * (\displaystyle). Знак препинания сразу после формулы входит в неё, иначе он может оказаться на новой строке один. */
export function splitMath(source: string): Part[] {
  const parts: Part[] = [];
  const re = /\$\$([^$]+)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$([^$\n]+)\$/g;
  let last = 0;
  for (const m of source.matchAll(re)) {
    const index = m.index ?? 0;
    if (index > last) parts.push({ math: false, display: false, text: source.slice(last, index) });
    const tex = normalizeTex((m[1] ?? m[2] ?? m[3] ?? m[4]).trim());
    last = index + m[0].length;
    if (m[1] === undefined && m[2] === undefined) {
      parts.push({ math: true, display: false, text: tex });
      continue;
    }
    const rest = source.slice(last);
    const starts = /(^|\n|[^\d\s][.!?])[^\S\n]*$/.test(source.slice(0, index));     // «2. $$…$$» — номер шага, а не конец фразы
    const ends = tex.endsWith(".") || /^[^\S\n]*[.,;:!?]*[^\S\n]*(\n|$)/.test(rest);
    const display = (starts && ends) || DISPLAY_ONLY.test(tex);
    const sign = NO_SIGN.test(tex) ? null : (display ? /^[^\S\n]*([.,;:!?]+)/ : /^([.,;:!?)]+)/).exec(rest);
    parts.push({ math: true, display, text: `${display ? "" : "\\displaystyle "}${tex}${sign ? `\\text{${sign[1]}}` : ""}` });
    if (sign) last += sign[0].length;
  }
  if (last < source.length) parts.push({ math: false, display: false, text: source.slice(last) });
  return parts;
}
