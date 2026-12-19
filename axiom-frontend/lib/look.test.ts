import { describe, expect, it } from "vitest";
import { ACCENTS, THEME, accentTokens, contrast, initials, lookCss, rgb, scrimFor, wallTone } from "./look";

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

it("инициалы", () => {
  expect([initials("кот шрёдингера"), initials("Аня"), initials(""), initials("🔥")]).toEqual(["КШ", "АН", "У", "У"]);
  expect(rgb("#0a10ff")).toEqual([10, 16, 255]);
});
