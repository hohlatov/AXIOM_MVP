import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { contrast } from "./look";

type RGB = [number, number, number];
const css = (path: string) => readFileSync(join(__dirname, "..", path), "utf8");
const STYLES = ["components.css", "home.css", "trajectory.css", "practice.css", "result.css", "access.css", "bridge.css", "flow.css"];
const tokens = (block: string) => Object.fromEntries([...block.matchAll(/^\s*(--[\w-]+):\s*(.+);$/gm)].map((m) => [m[1], m[2]]));
/** Токены темы из app/globals.css: в :root – тёмная и общее, светлая меняет цвета. */
const themed = (theme: string) => {
  const text = css("app/globals.css"), block = (selector: string) => {
    const found = text.split(`\n${selector} {`)[1];
    expect(found, selector).toBeDefined();
    return tokens(found.split("\n}")[0]);
  };
  return { ...block(":root"), ...(theme === "light" ? block(':root[data-theme="light"]') : {}) } as Record<string, string>;
};

it("у каждого цвета есть светлое значение, тени и карточки не остаются тёмными", () => {
  const dark = themed("dark"), light = themed("light");
  const own = Object.keys(dark).filter((k) => /^\d+ \d+ \d+$/.test(dark[k]) && !k.startsWith("--lesson") && k !== "--on-signal");
  expect(own.length).toBeGreaterThan(20);
  const lightBlock = css("app/globals.css").split('\n:root[data-theme="light"] {')[1].split("\n}")[0];
  expect([...own, "--shadow-card"].filter((k) => !lightBlock.includes(`  ${k}: `))).toEqual([]);
  expect(light["--card"]).toBe("255 255 255");
});

describe.each(["light", "dark"])("цвета, тема %s", (theme) => {
  const all = themed(theme);
  const color = (name: string): RGB => {
    const value = all[name];
    const link = /^var\((--[\w-]+)\)$/.exec(value);
    return link ? color(link[1]) : (value.split(" ").map(Number) as RGB);
  };

  // WCAG AA для обычного текста
  it.each([
    ["--ink", "--paper"], ["--ink", "--card"], ["--ink", "--raised"], ["--ink", "--signal-soft"],
    ["--muted", "--paper"], ["--muted", "--card"], ["--muted", "--raised"], ["--muted", "--signal-soft"],
    ["--on-signal", "--signal"], ["--on-signal", "--signal-hover"],
    ["--sigtext", "--paper"], ["--sigtext", "--card"], ["--sigtext", "--raised"], ["--sigtext", "--signal-soft"],
    ["--good", "--card"], ["--good", "--good-soft"], ["--warn", "--card"], ["--warn", "--warn-soft"], ["--warn", "--signal-soft"],
    ["--brick", "--card"], ["--brick", "--brick-soft"], ["--ai", "--card"], ["--ai", "--paper"], ["--ai", "--raised"], ["--ai", "--signal-soft"],
    ["--button-text", "--button"], ["--button-text", "--signal-soft"],
    ["--nav-text", "--nav"], ["--nav-text", "--nav-active"], ["--nav-text", "--nav-raised"],
    ["--streak", "--paper"], ["--streak", "--nav"], ["--ink", "--warn-soft"], ["--ink", "--good-soft"], ["--sigtext", "--button"],
    ["--nav-muted", "--nav"], ["--nav-muted", "--nav-raised"], ["--nav-accent", "--nav-active"],
  ])("%s на %s читается", (text, background) => {
    expect(contrast(color(text), color(background))).toBeGreaterThanOrEqual(4.5);
  });

  it("граница поля видна на карточке и подложке", () => {
    for (const background of ["--card", "--paper", "--raised"]) expect(contrast(color("--field-line"), color(background))).toBeGreaterThanOrEqual(3);
  });
});

it("текст и кнопки синей карточки урока читаются", () => {
  const text = css("styles/flow.css"), all = themed("light");
  const [lesson, soft, line] = ["--lesson", "--lesson-soft", "--lesson-line"].map((n) => all[n].split(" ").map(Number) as RGB);
  const block = /\.homeLesson\.homeLesson \{([^}]*)\}/.exec(text)![1];
  for (const rule of ["background: rgb(var(--lesson));", "--ink: 255 255 255;", "--muted: var(--lesson-soft);"]) expect(block).toContain(rule);
  // белая кнопка: обычная белая, при наведении --lesson-soft, подпись цвета карточки
  for (const light of [[255, 255, 255] as RGB, soft]) expect(contrast(light, lesson)).toBeGreaterThanOrEqual(4.5);
  expect(contrast(line, lesson)).toBeGreaterThanOrEqual(3);
});

it("правила styles/ сильнее стилей Валентины, где бы те ни подключились: три :root и условие темы", () => {
  for (const file of STYLES) {
    const text = css(`styles/${file}`).replace(/\/\*[\s\S]*?\*\//g, "");
    const rules = text.replace(/\{[^{}]*\}/g, "|").split(/[|{}]/).map((s) => s.trim()).filter((s) => s && !s.startsWith("@") && s !== "from" && s !== "to");
    expect(rules).not.toHaveLength(0);
    // части списка, кроме запятых внутри скобок
    for (const part of rules.flatMap((rule) => rule.split(/,\s*(?=:root)/))) {
      if (part === ":root:root[data-theme] .appShell :is(h1, h2, h3)") continue; // шрифт заголовков: на ступень слабее нарочно, чтобы блоки могли задать свой
      expect(part, file).toMatch(/^(:root){3,}\[data-theme(="light"|="dark")?\]/);
    }
  }
});

it("все стили из styles/ подключены в app/layout.tsx", () => {
  expect(readdirSync(join(__dirname, "..", "styles")).filter((f) => f.endsWith(".css")).sort()).toEqual([...STYLES].sort());
  for (const file of STYLES) expect(css("app/layout.tsx")).toContain(`import "@/styles/${file}";`);
});

it("текст цвета акцента – sigtext: цвет кнопок (indigo) в тёмной теме как текст не читается", () => {
  const root = join(__dirname, "..");
  const files = ["app", "components"].flatMap((dir) => readdirSync(join(root, dir), { recursive: true, encoding: "utf8" }).map((f) => join(root, dir, f))).filter((f) => f.endsWith(".tsx"));
  expect(files.length).toBeGreaterThan(50);
  expect(files.filter((f) => /\btext-indigo\b/.test(readFileSync(f, "utf8")))).toEqual([]);
});
