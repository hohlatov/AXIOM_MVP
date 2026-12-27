import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ACCENTS, DEFAULT_LOOK, THEME, accentTokens, contrast, initials, lookCss, rgb, scrimFor, wallTone } from "./look";

type RGB = [number, number, number];
const globals = readFileSync(join(__dirname, "..", "app", "globals.css"), "utf8");
/** Цвета темы из самих стилей. В :root – тёмная тема и общее. */
const colors = (selector: string) => Object.fromEntries([...globals.split(`\n${selector} {`)[1].split("\n}")[0].matchAll(/(--[\w-]+): (\d+ \d+ \d+);/g)]
  .map((m) => [m[1], m[2].split(" ").map(Number) as RGB])) as Record<string, RGB>;
const BASE = { dark: colors(":root"), light: { ...colors(":root"), ...colors(':root[data-theme="light"]') } };

describe("оформление ученика", () => {
  for (const theme of ["dark", "light"] as const) {
    const base = BASE[theme];
    it(`цвета фона для расчёта, ${theme}: те же, что в стилях`, () => {
      expect({ paper: base["--paper"], card: base["--card"], muted: base["--muted"] }).toEqual(THEME[theme]);
    });
    for (const id of Object.keys(ACCENTS)) it(`${id}, ${theme}: всё читается`, () => {
      const t = accentTokens(id, theme), at = (text: RGB, back: RGB, min = 4.5) => expect(contrast(text, back)).toBeGreaterThanOrEqual(min);
      for (const back of ["--paper", "--card", "--raised", "--button"]) at(t["--sigtext"], base[back]);
      for (const text of [t["--sigtext"], base["--ink"], base["--muted"], base["--warn"]]) at(text, t["--signal-soft"]);
      for (const back of ["--signal", "--signal-hover"]) at(t["--on-signal"], t[back]);
      // карточка урока: белый и светлый текст, белая кнопка с подписью цвета карточки, линия пути
      at([255, 255, 255], t["--lesson"], 7);
      at(t["--lesson-soft"], t["--lesson"]);
      at(t["--lesson-line"], t["--lesson"], 3);
      at(t["--line"], base["--card"], 3);
      at(t["--line"], base["--hairline"], 2.2);   // пройденное на дорожке: меньше 3, поэтому число всегда написано рядом
      // редакторы части 2: надпись цвета страницы на --ai и --sigtext
      for (const back of [base["--ai"], t["--sigtext"]]) at(base["--paper"], back);
      // текст прямо на обоях
      for (const tone of [wallTone("wall.neon"), wallTone("wall.fog"), wallTone("wall.graphite"), { min: 0, max: 255 }]) {
        const a = scrimFor(tone, theme, t["--sigtext"]), worst = theme === "dark" ? tone.max : tone.min;
        const back = base["--paper"].map((v) => v * a + worst * (1 - a)) as RGB;
        for (const text of [base["--muted"], t["--sigtext"], base["--ink"]]) at(text, back, 4.45);
      }
    });
  }
  it("цвета по умолчанию в globals.css – те же, что даёт расчёт", () => {
    // --line в стилях ссылается на --signal; цвет наведения и карточка урока подобраны руками, расчёт – только для остальных цветов
    for (const theme of ["dark", "light"] as const) for (const name of ["--signal", "--on-signal", "--sigtext"]) {
      expect(accentTokens(DEFAULT_LOOK.accent, theme)[name], `${name}, ${theme}`).toEqual(BASE[theme][name]);
    }
  });
  it("тёмные обои в тёмной теме видны лучше, чем светлые", () => {
    const text = accentTokens(DEFAULT_LOOK.accent, "dark")["--sigtext"];
    expect(scrimFor(wallTone("wall.graphite"), "dark", text)).toBeLessThan(scrimFor(wallTone("wall.fog"), "dark", text));
  });
  it("затемнение ученика только добавляется", () => {
    const scrim = (dim: number) => Number(/--wall-scrim:([\d.]+)/.exec(lookCss({ accent: "accent.violet", page_wallpaper: "wall.neon" }, dim))![1]);
    expect(scrim(50)).toBeGreaterThan(scrim(0));
    expect(scrim(85)).toBeLessThan(1);
  });
  it("вид по умолчанию на сайте и на сервере один и тот же", () => {
    const catalog = readFileSync(join(__dirname, "..", "..", "axiom-backend", "app", "core", "game_catalog.py"), "utf8");
    for (const [slot, id] of Object.entries(DEFAULT_LOOK)) expect(/^DEFAULT_LOOK = \{[^}]*\}/m.exec(catalog)![0]).toContain(`"${slot}": "${id}"`);
  });
  it("оформление по умолчанию ничего не переопределяет", () => expect(lookCss(DEFAULT_LOOK, 0)).toBe(""));
  it("цвет ученика сильнее цветов дизайна, тёмная подпись – тёмная галочка", () => {
    const lime = lookCss({ accent: "accent.lime", page_wallpaper: "wall.none" }, 0);
    expect(lime).toMatch(/^:root:root\[data-theme="dark"\]\{--signal:163 230 53;/);
    expect(lime).toContain("--tick:var(--tick-dark)");
    expect(lookCss({ accent: "accent.red", page_wallpaper: "wall.none" }, 0)).not.toContain("--tick");
  });
});

it("инициалы", () => {
  expect([initials("кот шрёдингера"), initials("Аня"), initials(""), initials("🔥")]).toEqual(["КШ", "АН", "У", "У"]);
  expect(rgb("#0a10ff")).toEqual([10, 16, 255]);
});
