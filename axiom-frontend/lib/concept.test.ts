import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { CONCEPTS, isConcept } from "./concept";
import { contrast } from "./look";

type RGB = [number, number, number];
const css = (path: string) => readFileSync(join(__dirname, "..", "styles", path), "utf8");
/** Токены – только первый блок файла: ниже отдельные карточки могут менять их для себя. */
const tokens = (text: string) => Object.fromEntries([...text.split("}")[0].matchAll(/^\s*(--[\w-]+):\s*(.+);$/gm)].map((m) => [m[1], m[2]]));
const common = tokens(css("bridge.css"));

describe.each(CONCEPTS.map((c) => c.id))("концепция %s", (id) => {
  const own = tokens(css(`concepts/${id}.css`));
  const all: Record<string, string> = { ...common, ...own };
  const color = (name: string): RGB => {
    const value = all[name];
    const link = /^var\((--[\w-]+)\)$/.exec(value);
    return link ? color(link[1]) : (value.split(" ").map(Number) as RGB);
  };

  it("действует только при выбранной концепции и в светлой теме", () => {
    expect(css(`concepts/${id}.css`)).toContain(`:root:root[data-concept="${id}"][data-theme="light"] {`);
  });

  // WCAG AA для обычного текста
  it.each([
    ["--ink", "--paper"], ["--ink", "--card"], ["--ink", "--raised"], ["--ink", "--signal-soft"],
    ["--muted", "--paper"], ["--muted", "--card"], ["--muted", "--raised"], ["--muted", "--signal-soft"],
    ["--on-signal", "--signal"], ["--on-signal", "--signal-hover"],
    ["--sigtext", "--paper"], ["--sigtext", "--card"], ["--sigtext", "--raised"], ["--sigtext", "--signal-soft"],
    ["--good", "--card"], ["--good", "--good-soft"], ["--warn", "--card"], ["--warn", "--warn-soft"], ["--warn", "--signal-soft"],
    ["--brick", "--card"], ["--brick", "--brick-soft"], ["--ai", "--card"], ["--ai", "--paper"],
    ["--button-text", "--button"], ["--button-text", "--signal-soft"],
    ["--nav-text", "--nav"], ["--nav-text", "--nav-active"], ["--nav-text", "--nav-raised"],
    ["--nav-muted", "--nav"], ["--nav-muted", "--nav-raised"], ["--nav-accent", "--nav-active"],
  ])("%s на %s читается", (text, background) => {
    expect(contrast(color(text), color(background))).toBeGreaterThanOrEqual(4.5);
  });

  it("граница поля видна на карточке и подложке", () => {
    for (const background of ["--card", "--paper", "--raised"]) expect(contrast(color("--field-line"), color(background))).toBeGreaterThanOrEqual(3);
  });
});

it("у концепций один и тот же набор основных токенов", () => {
  const names = CONCEPTS.map((c) => Object.keys(tokens(css(`concepts/${c.id}.css`))).filter((n) => !n.startsWith("--nav")).sort());
  expect(names[1]).toEqual(names[0]);
  expect(names[2]).toEqual(names[0]);
});

it("Flow: текст и кнопки синей карточки урока читаются", () => {
  const block = /\.homeLesson\.homeLesson \{([^}]*)\}/.exec(css("concepts/flow.css"))![1];
  const own = tokens(block);
  const [card, ink, muted] = ["--card", "--ink", "--muted"].map((n) => own[n].split(" ").map(Number) as RGB);
  expect(block).toContain(`background: rgb(${own["--card"]});`);
  // белая кнопка: обычная и при наведении цвета --ink и --muted, подпись цвета карточки
  for (const light of [ink, muted]) expect(contrast(light, card)).toBeGreaterThanOrEqual(4.5);
});

it("общие стили не задевают нынешний вид и тёмную тему", () => {
  for (const file of ["components.css", "home.css", "trajectory.css", "practice.css", "result.css", "access.css", "bridge.css"]) {
    const text = css(file).replace(/\/\*[\s\S]*?\*\//g, "");
    const rules = text.replace(/\{[^{}]*\}/g, "|").split(/[|{}]/).map((s) => s.trim())
      .filter((s) => s && !s.startsWith("@") && !s.includes(".conceptSwitch"));
    expect(rules).not.toHaveLength(0);
    // части списка, кроме запятых внутри скобок
    const parts = rules.flatMap((rule) => rule.split(/,\s*(?=:root)/));
    for (const part of parts) expect(part).toMatch(/^(:root)+\[data-concept\]\[data-theme="light"\]/);
  }
});

it("чужое значение концепцией не считается", () => {
  expect(isConcept("flow")).toBe(true);
  expect(isConcept("pult")).toBe(false);
  expect(isConcept(undefined)).toBe(false);
});
