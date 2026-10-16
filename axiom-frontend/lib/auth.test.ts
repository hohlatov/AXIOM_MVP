import { describe, expect, it } from "vitest";
import { safeNext } from "./auth";

describe("safeNext — возврат после входа только на наш сайт", () => {
  it("пропускает свои пути", () => {
    expect(safeNext("/daily")).toBe("/daily");
    expect(safeNext("/oge?number=9")).toBe("/oge?number=9");
  });
  it("не пускает на чужие адреса и по кругу", () => {
    for (const bad of ["https://evil.ru", "//evil.ru", "/\\evil.ru", "javascript:alert(1)", "/login?next=/x", "", null, undefined]) {
      expect(safeNext(bad)).toBe("/path");
    }
  });
});
