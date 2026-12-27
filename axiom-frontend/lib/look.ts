import type { Look } from "./game";

/**
 * Как выглядит оформление: цвета акцента и затемнение обоев. Что ученику можно надеть — решает сервер.
 * Всё считается для обеих тем сразу, поэтому переключатель темы работает как раньше.
 */
type Accent = { color: string; light: string; ink: string; deep: string };
export const ACCENTS: Record<string, Accent> = {
  "accent.flow": { color: "#3d67eb", light: "#9fb8ff", ink: "#ffffff", deep: "#2f55d0" },
  "accent.violet": { color: "#6e52e8", light: "#b3a1ff", ink: "#ffffff", deep: "#5b3fd6" },
  "accent.blue": { color: "#2563eb", light: "#93c0ff", ink: "#ffffff", deep: "#1d4ed8" },
  "accent.teal": { color: "#14b8a6", light: "#6ee7d8", ink: "#06201d", deep: "#0f766e" },
  "accent.pink": { color: "#db2777", light: "#f9a8d4", ink: "#ffffff", deep: "#be185d" },
  "accent.orange": { color: "#f97316", light: "#fdba74", ink: "#1f0d02", deep: "#b03a0a" },
  "accent.red": { color: "#dc2626", light: "#fca5a5", ink: "#ffffff", deep: "#b91c1c" },
  "accent.cyan": { color: "#22d3ee", light: "#a5f3fc", ink: "#04212a", deep: "#0e7490" },
  "accent.lime": { color: "#a3e635", light: "#d9f99d", ink: "#162300", deep: "#3f6212" },
  "accent.mono": { color: "#e7e5ee", light: "#ffffff", ink: "#121018", deep: "#3f3b4d" },
  "accent.gold": { color: "#f5b301", light: "#fcd34d", ink: "#241800", deep: "#8a5207" },
};
export const DEFAULT_ACCENT = "accent.violet";      // его цвета уже стоят в app/globals.css
export const accentOf = (id: string): Accent => ACCENTS[id] ?? ACCENTS[DEFAULT_ACCENT];

type RGB = [number, number, number];
export const rgb = (hex: string): RGB => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as RGB;
const mix = (a: RGB, b: RGB, share: number): RGB => a.map((v, i) => Math.round(v * share + b[i] * (1 - share))) as RGB;
const WHITE: RGB = [255, 255, 255];
const luminance = (c: RGB) => {
  const [r, g, b] = c.map((v) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export function contrast(a: RGB, b: RGB): number {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

// Цвета тем из app/globals.css, на которых лежит текст
export const THEME = {
  dark: { paper: [11, 10, 18] as RGB, card: [22, 20, 31] as RGB, muted: [163, 157, 181] as RGB },
  light: { paper: [243, 242, 248] as RGB, card: [255, 255, 255] as RGB, muted: [92, 86, 110] as RGB },
};
type Theme = keyof typeof THEME;
type Palette = Record<Theme, { paper: RGB; card: RGB; muted: RGB }>;
/** То же для нового дизайна: styles/bridge.css и styles/concepts/flow.css. Его цвет и чистый фон по умолчанию. */
export const FLOW: Palette = {
  dark: { paper: [18, 22, 40], card: [27, 33, 56], muted: [170, 178, 208] },
  light: { paper: [248, 250, 255], card: [255, 255, 255], muted: [86, 92, 122] },
};
export const FLOW_LOOK = { accent: "accent.flow", page_wallpaper: "wall.none" };

/** Цвета кнопок и выделения для акцента в этой теме (имена — из app/globals.css). */
export function accentTokens(id: string, theme: Theme, palette: Palette = THEME): Record<string, RGB> {
  const a = accentOf(id);
  const [color, light, ink, deep] = [rgb(a.color), rgb(a.light), rgb(a.ink), rgb(a.deep)];
  // «Монохром» на белой карточке сливался бы с фоном — в светлой теме берём его тёмный вариант
  const fill = theme === "light" && contrast(color, palette.light.card) < 1.3 ? { bg: deep, on: [255, 255, 255] as RGB } : { bg: color, on: ink };
  const dark = contrast(fill.on, [255, 255, 255]) > 4;      // надпись на кнопке тёмная → при наведении светлеем, и наоборот
  return {
    "--signal": fill.bg, "--on-signal": fill.on,
    "--signal-hover": mix(fill.bg, dark ? [255, 255, 255] : [0, 0, 0], 0.88),
    "--signal-soft": mix(color, palette[theme].card, theme === "dark" ? 0.18 : 0.1),
    "--sigtext": theme === "dark" ? light : deep,
  };
}

/** Во Flow цвет ученика берут ещё линия пути и карточка урока. На карточке белый текст, поэтому её цвет темнеет до контраста 7 : 1. */
export function flowTokens(id: string, theme: Theme): Record<string, RGB> {
  const a = accentOf(id), tokens = accentTokens(id, theme, FLOW), light = rgb(a.light);
  let lesson = rgb(a.deep);
  while (contrast(WHITE, lesson) < 7) lesson = mix(lesson, [0, 0, 0], 0.98);
  return { ...tokens, "--signal-tint": contrast(light, FLOW[theme].card) < 1.1 ? mix(tokens["--signal"], WHITE, 0.45) : light,   // конец полосы уровня: белый на белом не виден
    "--line": contrast(tokens["--signal"], FLOW[theme].card) < 3 ? tokens["--sigtext"] : tokens["--signal"],   // лайм и золото на белом не видны
    "--lesson": lesson, "--lesson-soft": mix(light, WHITE, 0.3), "--lesson-line": light };
}

// Самое тёмное и самое светлое место обоев (0–255): от него зависит, сколько затемнения нужно тексту
const DARK_WALLS: Record<string, number> = { "wall.graphite": 60, "wall.topo": 70, "wall.formulas": 80, "wall.grid": 80, "wall.midnight": 95 };
const LIGHT_WALLS = new Set(["wall.fog", "wall.paper", "wall.dawn"]);
export type Tone = { min: number; max: number };
export const wallTone = (id: string): Tone => (LIGHT_WALLS.has(id) ? { min: 205, max: 255 } : { min: 4, max: DARK_WALLS[id] ?? 130 });

/** Наименьшая плотность подложки цвета темы, при которой серый и цветной (accent) текст прямо на обоях читается (контраст 4,5 : 1). */
export function scrimFor(tone: Tone, theme: Theme, palette: Palette = THEME, accent?: RGB): number {
  const { paper, muted } = palette[theme];
  const worst = theme === "dark" ? tone.max : tone.min;
  for (let a = 0; a < 0.96; a += 0.01) {
    const back = mix(paper, [worst, worst, worst], a);
    if ([muted, accent ?? muted].every((text) => contrast(text, back) >= 4.5)) return Math.round(a * 100) / 100;
  }
  return 0.96;
}

/** Тёмные обои по умолчанию в светлой теме заменяем на светлые: иначе их пришлось бы забелить почти целиком. */
export const wallFor = (id: string, theme: Theme): string => (theme === "light" && id === "wall.midnight" ? "wall.fog" : id);

/** Стили оформления для всей страницы: акцент и подложка обоев, отдельно для тёмной и светлой темы. */
export function lookCss(look: Pick<Look, "accent" | "page_wallpaper">, dim: number, tone?: Tone): string {
  const own = look.accent !== DEFAULT_ACCENT && look.accent in ACCENTS;
  const block = (theme: Theme) => {
    const vars = own ? Object.entries(accentTokens(look.accent, theme)).map(([k, v]) => `${k}:${v.join(" ")}`) : [];
    if (own && theme === "dark") vars.push(...Object.entries(accentVars(look.accent)).map(([k, v]) => `${k}:${v}`));
    if (look.page_wallpaper !== "wall.none") {
      const base = scrimFor(tone ?? wallTone(wallFor(look.page_wallpaper, theme)), theme);
      vars.push(theme === "dark" ? "--hairline:58 54 74" : "--hairline:194 189 210");   // рамки видны и на обоях
      vars.push(`--wall-scrim:${(base + (1 - base) * (dim / 100)).toFixed(3)}`);
    }
    return vars.join(";");
  };
  const [dark, light] = [block("dark"), block("light")];
  return dark || light ? `:root:root{${dark}}:root:root[data-theme="light"]{${light}}` : "";
}

/** То же для Flow. Рамки карточек там свои, а --c-* выводятся из этих же токенов (styles/bridge.css). Четыре :root – сильнее цветов самого дизайна. */
export function flowLookCss(look: Pick<Look, "accent" | "page_wallpaper">, dim: number, tone?: Tone): string {
  const own = look.accent !== FLOW_LOOK.accent && look.accent in ACCENTS;
  return (["dark", "light"] as const).map((theme) => {
    const tokens = flowTokens(look.accent, theme), vars: string[] = [];
    if (own) {
      vars.push(...Object.entries(tokens).map(([k, v]) => `${k}:${v.join(" ")}`));
      if (contrast(tokens["--on-signal"], WHITE) > 4) vars.push("--tick:var(--tick-dark)");
    }
    if (look.page_wallpaper !== "wall.none") {
      const base = scrimFor(tone ?? wallTone(wallFor(look.page_wallpaper, theme)), theme, FLOW, tokens["--sigtext"]);
      vars.push(`--wall-scrim:${(base + (1 - base) * (dim / 100)).toFixed(3)}`);
    }
    return vars.length ? `:root:root:root:root[data-theme="${theme}"]{${vars.join(";")}}` : "";
  }).join("");
}

/** Переменные акцента для стилей Валентины (components/game/valentina.css), как в её theme/look.jsx. */
export function accentVars(accentId: string): Record<string, string> {
  const a = accentOf(accentId), [r, g, b] = rgb(a.color);
  return { "--c-accent": a.color, "--c-accent-2": a.light, "--c-accent-deep": a.deep, "--c-accent-ink": a.ink,
    "--c-accent-soft": `rgba(${r},${g},${b},.16)`, "--c-accent-glow": `rgba(${r},${g},${b},.45)`,
    "--c-accent-grad": a.ink === "#ffffff" ? `linear-gradient(135deg,${a.color},${a.deep})` : `linear-gradient(135deg,${a.light},${a.color})` };
}

export function initials(name: string): string {
  const words = name.trim().split(/[\s_.-]+/).filter(Boolean);
  const letters = words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "У").slice(0, 2);
  return letters.toUpperCase().replace(/[^\p{L}\p{N}]/gu, "") || "У";
}
