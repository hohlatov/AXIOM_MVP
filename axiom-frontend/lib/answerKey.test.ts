import { afterEach, describe, expect, it, vi } from "vitest";
import { answerKey } from "./answerKey";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function fakeStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
    data,
  };
}

afterEach(() => vi.unstubAllGlobals());

describe("ключ повтора ответа (E3)", () => {
  it("тот же ответ на то же задание уходит с тем же ключом, другой ответ — с новым", () => {
    const k = answerKey("oge", "a1", "12");
    expect(k).toMatch(UUID);
    expect(answerKey("oge", "a1", "12")).toBe(k);
    const other = answerKey("oge", "a1", "13");
    expect(other).not.toBe(k);
    expect(answerKey("oge", "a1", "12")).not.toBe(k);    // ответ сменился и вернулся — это уже новая попытка
    expect(answerKey("oge", "a2", "13")).not.toBe(other);
  });

  it("другой вариант — другой ключ", () => {
    expect(answerKey("oge", "b1", "12", "v1")).not.toBe(answerKey("oge", "b1", "12", "v2"));
  });

  it("ключ переживает перезагрузку страницы: он в sessionStorage, а не только в памяти", () => {
    const storage = fakeStorage();
    vi.stubGlobal("sessionStorage", storage);
    const k = answerKey("oge", "c1", "12");
    expect(JSON.parse(storage.data.get("axiom:answer-key:oge:c1")!)).toMatchObject({ answer: "12", key: k });
    storage.data.set("axiom:answer-key:oge:c2", JSON.stringify({ answer: "7", variant: "", key: "saved-before-reload" }));
    expect(answerKey("oge", "c2", "7")).toBe("saved-before-reload");
  });

  it("без crypto.randomUUID (страница по http) ключ всё равно UUID v4", () => {
    vi.stubGlobal("crypto", { getRandomValues: (b: Uint8Array) => b.fill(0xab) });
    expect(answerKey("oge", "d1", "x")).toMatch(UUID);
  });
});
