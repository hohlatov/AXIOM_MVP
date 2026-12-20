import { beforeEach, describe, expect, it, vi } from "vitest";
import { setTheme } from "./theme";
import { THEME_INIT } from "./themeInit";

let store: Map<string, string>;
let dataset: Record<string, string>;
let systemLight: boolean;
let onSystemChange: () => void;

beforeEach(() => {
  store = new Map();
  dataset = {};
  systemLight = false;
  vi.stubGlobal("document", { documentElement: { dataset } });
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => store.set(k, v),
    removeItem: (k: string) => store.delete(k),
  });
  vi.stubGlobal("window", {
    dispatchEvent: () => true,
    matchMedia: () => ({
      get matches() { return systemLight; },
      addEventListener: (_: string, fn: () => void) => { onSystemChange = fn; },
    }),
  });
});

const init = () => new Function(THEME_INIT)();
const switchSystem = (light: boolean) => { systemLight = light; onSystemChange(); };

describe("тема оформления", () => {
  it("без выбора берётся из системы и меняется вместе с ней", () => {
    systemLight = true;
    init();
    expect(dataset).toEqual({ themePref: "system", theme: "light" });
    switchSystem(false);
    expect(dataset.theme).toBe("dark");
  });

  it("сохранённый выбор сильнее системы", () => {
    store.set("axiom-theme", "dark");
    systemLight = true;
    init();
    expect(dataset.theme).toBe("dark");
    switchSystem(true);
    expect(dataset.theme).toBe("dark");
  });

  it("«как в системе» стирает выбор и снова следит за системой", () => {
    init();
    setTheme("light");
    expect(store.get("axiom-theme")).toBe("light");
    setTheme("system");
    expect(store.has("axiom-theme")).toBe(false);
    expect(dataset.theme).toBe("dark");
    switchSystem(true);
    expect(dataset.theme).toBe("light");
  });
});
