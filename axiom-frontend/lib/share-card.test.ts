import { afterEach, expect, it, vi } from "vitest";
import { GET } from "../app/s/[kind]/[value]/card.png/route";

afterEach(() => vi.unstubAllGlobals());

// Не хватает буквы – next/og молча идёт за шрифтом в Google. Когда сеть не отвечает, на картинке остаются пустые квадраты,
// и ВКонтакте запоминает её такой. Поэтому все буквы должны быть в наших файлах Inter.
it.each([["n", "15"], ["m", "0-9"], ["m", "18-31"]])("картинка /s/%s/%s рисуется без обращения в интернет", async (kind, value) => {
  const asked: string[] = [];
  const real = globalThis.fetch;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input instanceof Request ? input.url : input);
    if (!url.startsWith("http")) return real(input, init);
    asked.push(url);
    return Promise.reject(new Error("сети нет"));
  });
  const image = await GET(new Request("http://localhost/"), { params: Promise.resolve({ kind, value }) });
  const bytes = Buffer.from(await image.arrayBuffer());
  expect(asked).toEqual([]);
  expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([1200, 630]);
});
