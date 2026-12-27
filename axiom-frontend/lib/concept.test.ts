import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { CONCEPTS, isConcept } from "./concept";
import { contrast } from "./look";

type RGB = [number, number, number];
const css = (path: string) => readFileSync(join(__dirname, "..", "styles", path), "utf8");
const tokens = (block: string) => Object.fromEntries([...block.matchAll(/^\s*(--[\w-]+):\s*(.+);$/gm)].map((m) => [m[1], m[2]]));
/** Общие токены и токены темы: блоки, где после условия сразу «{». Ниже отдельные карточки могут менять их для себя. */
const themed = (text: string, prefix: string, theme: string) => Object.assign({}, ...["[data-theme]", `[data-theme="${theme}"]`].map((t) => {
  const block = text.split(`\n${prefix}${t} {`)[1];
  expect(block, `${prefix}${t}`).toBeDefined();
  return tokens(block.split("}")[0]);
})) as Record<string, string>;

describe.each(CONCEPTS.flatMap((c) => ["light", "dark"].map((theme) => [c.id, theme])))("концепция %s, тема %s", (id, theme) => {
  const all: Record<string, string> = { ...themed(css("bridge.css"), ":root:root[data-concept]", theme), ...themed(css(`concepts/${id}.css`), `:root:root[data-concept="${id}"]`, theme) };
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

it("Flow: текст и кнопки синей карточки урока читаются", () => {
  const block = /\.homeLesson\.homeLesson \{([^}]*)\}/.exec(css("concepts/flow.css"))![1];
  const own = tokens(block);
  const [card, ink, muted] = ["--card", "--ink", "--muted"].map((n) => own[n].split(" ").map(Number) as RGB);
  expect(block).toContain(`background: rgb(${own["--card"]});`);
  // белая кнопка: обычная и при наведении цвета --ink и --muted, подпись цвета карточки
  for (const light of [ink, muted]) expect(contrast(light, card)).toBeGreaterThanOrEqual(4.5);
});

it("стили концепции не задевают нынешний вид", () => {
  for (const file of ["components.css", "home.css", "trajectory.css", "practice.css", "result.css", "access.css", "bridge.css", "concepts/flow.css"]) {
    const text = css(file).replace(/\/\*[\s\S]*?\*\//g, "");
    const rules = text.replace(/\{[^{}]*\}/g, "|").split(/[|{}]/).map((s) => s.trim())
      .filter((s) => s && !s.startsWith("@") && !s.includes(".conceptSwitch") && s !== "from" && s !== "to");
    expect(rules).not.toHaveLength(0);
    // части списка, кроме запятых внутри скобок
    const parts = rules.flatMap((rule) => rule.split(/,\s*(?=:root)/));
    for (const part of parts) expect(part).toMatch(/^(:root)+\[data-concept(="flow")?\]\[data-theme(="light"|="dark")?\]/);
  }
});

it("текст цвета акцента – sigtext: цвет кнопок (indigo) в тёмной теме как текст не читается", () => {
  const root = join(__dirname, "..");
  const files = ["app", "components"].flatMap((dir) => readdirSync(join(root, dir), { recursive: true, encoding: "utf8" }).map((f) => join(root, dir, f))).filter((f) => f.endsWith(".tsx"));
  expect(files.length).toBeGreaterThan(50);
  expect(files.filter((f) => /\btext-indigo\b/.test(readFileSync(f, "utf8")))).toEqual([]);
});

it("чужое значение концепцией не считается", () => {
  expect(isConcept("flow")).toBe(true);
  expect(isConcept("universe")).toBe(false); // снята с выбора, но могла остаться в sessionStorage вкладки
  expect(isConcept("pult")).toBe(false);
  expect(isConcept(undefined)).toBe(false);
});
