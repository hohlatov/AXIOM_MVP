import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ACCENTS, FLOW, FLOW_LOOK, THEME, accentTokens, contrast, flowLookCss, flowTokens, initials, lookCss, rgb, scrimFor, wallTone } from "./look";

describe("акцент", () => {
  for (const id of Object.keys(ACCENTS)) {
    for (const theme of ["dark", "light"] as const) {
      it(`${id}, ${theme}: текст и кнопки читаются`, () => {
        const t = accentTokens(id, theme);
        expect(contrast(t["--sigtext"], THEME[theme].card)).toBeGreaterThanOrEqual(4.5);
        expect(contrast(t["--sigtext"], t["--signal-soft"])).toBeGreaterThanOrEqual(4.5);
        expect(contrast(t["--on-signal"], t["--signal"])).toBeGreaterThanOrEqual(4.5);
        expect(contrast(t["--on-signal"], t["--signal-hover"])).toBeGreaterThanOrEqual(4.5);
      });
    }
  }
  it("цвет по умолчанию ничего не переопределяет", () => {
    expect(lookCss({ accent: "accent.violet", page_wallpaper: "wall.none" }, 0)).toBe("");
  });
});

it("цвета по умолчанию в globals.css — те же, что даёт расчёт", () => {
  expect(accentTokens("accent.violet", "dark")).toEqual({ "--signal": [110, 82, 232], "--on-signal": [255, 255, 255],
    "--signal-hover": [97, 72, 204], "--signal-soft": [38, 31, 67], "--sigtext": [179, 161, 255] });
  expect(accentTokens("accent.violet", "light")["--sigtext"]).toEqual([91, 63, 214]);
});

describe("подложка обоев", () => {
  it("хватает для текста в обеих темах на любых обоях и фото", () => {
    for (const tone of [wallTone("wall.neon"), wallTone("wall.fog"), wallTone("wall.graphite"), { min: 0, max: 255 }]) {
      for (const theme of ["dark", "light"] as const) {
        const a = scrimFor(tone, theme), worst = theme === "dark" ? tone.max : tone.min;
        const bg = THEME[theme].paper.map((v) => v * a + worst * (1 - a)) as [number, number, number];
        expect(contrast(THEME[theme].muted, bg)).toBeGreaterThanOrEqual(4.45);
      }
    }
  });
  it("тёмные обои в тёмной теме видны лучше, чем светлые", () => {
    expect(scrimFor(wallTone("wall.graphite"), "dark")).toBeLessThan(scrimFor(wallTone("wall.fog"), "dark"));
  });
  it("затемнение ученика только добавляется", () => {
    const css = (dim: number) => Number(/--wall-scrim:([\d.]+)/.exec(lookCss({ accent: "accent.violet", page_wallpaper: "wall.neon" }, dim))![1]);
    expect(css(50)).toBeGreaterThan(css(0));
    expect(css(85)).toBeLessThan(1);
  });
});

describe("Flow", () => {
  type RGB = [number, number, number];
  const css = (path: string) => readFileSync(join(__dirname, "..", "styles", path), "utf8");
  /** Цвета темы из самих стилей: блоки «общий» и «свой». */
  const colors = (theme: string) => Object.fromEntries([...(css("bridge.css") + css("concepts/flow.css")).matchAll(new RegExp(`\\[data-theme="${theme}"\\] \\{([^}]*)\\}`, "g"))]
    .flatMap((b) => [...b[1].matchAll(/(--[\w-]+): (\d+ \d+ \d+);/g)].map((m) => [m[1], m[2].split(" ").map(Number) as RGB]))) as Record<string, RGB>;

  for (const theme of ["dark", "light"] as const) {
    const base = colors(theme);
    it(`цвета фона для расчёта, ${theme}: те же, что в стилях`, () => {
      expect({ paper: base["--paper"], card: base["--card"], muted: base["--muted"] }).toEqual(FLOW[theme]);
    });
    for (const id of Object.keys(ACCENTS)) it(`${id}, ${theme}: всё читается`, () => {
      const t = flowTokens(id, theme), at = (text: RGB, back: RGB, min = 4.5) => expect(contrast(text, back)).toBeGreaterThanOrEqual(min);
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
        const a = scrimFor(tone, theme, FLOW, t["--sigtext"]), worst = theme === "dark" ? tone.max : tone.min;
        const back = base["--paper"].map((v) => v * a + worst * (1 - a)) as RGB;
        for (const text of [base["--muted"], t["--sigtext"], base["--ink"]]) at(text, back, 4.45);
      }
    });
  }
  it("оформление по умолчанию ничего не переопределяет", () => expect(flowLookCss(FLOW_LOOK, 0)).toBe(""));
  it("цвет ученика сильнее цветов дизайна, тёмная подпись – тёмная галочка", () => {
    const lime = flowLookCss({ accent: "accent.lime", page_wallpaper: "wall.none" }, 0);
    expect(lime).toMatch(/^:root:root:root:root\[data-theme="dark"\]\{--signal:163 230 53;/);
    expect(lime).toContain("--tick:var(--tick-dark)");
    expect(flowLookCss({ accent: "accent.red", page_wallpaper: "wall.none" }, 0)).not.toContain("--tick");
  });
});

it("инициалы", () => {
  expect([initials("кот шрёдингера"), initials("Аня"), initials(""), initials("🔥")]).toEqual(["КШ", "АН", "У", "У"]);
  expect(rgb("#0a10ff")).toEqual([10, 16, 255]);
});
