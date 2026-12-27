import { readFile } from "node:fs/promises";
import path from "node:path";
import { ImageResponse } from "next/og";
import { MAX_POINTS, parseShare } from "@/lib/share";

export const runtime = "nodejs";

// Inter с кириллицей (@fontsource/inter): встроенный в next/og шрифт кириллицы не знает. Satori читает woff, не woff2.
// Латиница и кириллица – под разными именами: при одном имени берётся только первый файл, а за остальными буквами next/og
// идёт в Google, и без сети на их месте пустые квадраты (lib/share-card.test.ts).
// Знака «→» в этих файлах нет, поэтому стрелку рисуем SVG.
const FONT_DIR = path.join(process.cwd(), "node_modules", "@fontsource", "inter", "files");
let fonts: Promise<{ name: string; data: Buffer; weight: 400 | 700; style: "normal" }[]> | null = null;
function loadFonts() {
  fonts ??= Promise.all(
    (["latin", "cyrillic"] as const).flatMap((subset) => ([400, 700] as const).map(async (weight) => ({
      name: subset === "latin" ? "Inter" : "Inter Cyrillic", weight, style: "normal" as const,
      data: await readFile(path.join(FONT_DIR, `inter-${subset}-${weight}-normal.woff`)),
    }))),
  );
  return fonts;
}

// Цвета карточки «Урок на сегодня»: --lesson* в app/globals.css. Числами, потому что картинку рисует сервер без стилей сайта
const C = { paper: "#2F3FA6", ink: "#FFFFFF", muted: "#E0E7FF", hairline: "#5566C4", line: "#9DB4FF" };

function Arrow() {
  return (
    <svg width="120" height="80" viewBox="0 0 120 80">
      <path d="M8 40 H104 M80 14 L108 40 L80 66" stroke={C.line} strokeWidth="10" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Линия пути: пройденное сплошное, дальше точки. На карточке с баллами её нет: там путь показывает стрелка, и линия легла бы на текст. */
function PathLine() {
  return (
    <svg width="560" height="400" viewBox="0 0 560 400" style={{ position: "absolute", right: 0, top: 120 }}>
      <path d="M40 360 C150 350 190 270 270 230" stroke={C.line} strokeWidth="9" fill="none" strokeLinecap="round" />
      <path d="M270 230 C370 180 410 90 540 50" stroke={C.line} strokeWidth="9" fill="none" strokeLinecap="round" strokeDasharray="1 24" />
      <circle cx="40" cy="360" r="12" fill={C.line} />
      <circle cx="270" cy="230" r="26" fill={C.ink} />
      <circle cx="430" cy="112" r="18" fill={C.paper} stroke={C.line} strokeWidth="8" />
    </svg>
  );
}

/** Картинка 1200×630 для ВКонтакте и мессенджеров (og:image). Без личных данных — только числа из адреса. */
export async function GET(_req: Request, { params }: { params: Promise<{ kind: string; value: string }> }) {
  const { kind, value } = await params;
  const card = parseShare(kind, value);
  if (!card) return new Response("Not found", { status: 404 });

  const big = card.number !== undefined ? (
    <div style={{ display: "flex", alignItems: "baseline", gap: 24 }}>
      <span style={{ fontSize: 64, color: C.muted }}>Задание</span>
      <span style={{ fontSize: 220, fontWeight: 700, color: C.ink, lineHeight: 1 }}>{card.number}</span>
    </div>
  ) : (
    <div style={{ display: "flex", alignItems: "center", gap: 36 }}>
      <span style={{ fontSize: 200, fontWeight: 700, color: C.muted, lineHeight: 1 }}>{card.from}</span>
      <Arrow />
      <span style={{ fontSize: 200, fontWeight: 700, color: C.ink, lineHeight: 1 }}>{card.to}</span>
      <span style={{ fontSize: 48, color: C.muted, alignSelf: "flex-end", marginBottom: 20 }}>из {MAX_POINTS}</span>
    </div>
  );
  const line = card.number !== undefined ? "освоено · ОГЭ по математике" : "баллов на пробнике ОГЭ по математике";

  return new ImageResponse(
    (
      <div style={{ position: "relative", width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between",
                    background: C.paper, color: C.ink, fontFamily: "Inter, Inter Cyrillic", padding: "56px 72px" }}>
        {card.number !== undefined && <PathLine />}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            <div style={{ display: "flex", width: 56, height: 56, borderRadius: 12, background: C.ink, color: C.paper,
                          alignItems: "center", justifyContent: "center", fontSize: 34, fontWeight: 700 }}>A</div>
            <span style={{ fontSize: 38, fontWeight: 700, letterSpacing: 3 }}>AXIOM</span>
          </div>
          <span style={{ fontSize: 30, color: C.muted, border: `2px solid ${C.hairline}`, borderRadius: 999, padding: "8px 24px" }}>
            {card.kicker}
          </span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {big}
          <span style={{ fontSize: 44, fontWeight: 700 }}>{line}</span>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 28, color: C.muted,
                      borderTop: `2px solid ${C.hairline}`, paddingTop: 24 }}>
          <span>Узнай свой прогноз ОГЭ за 10 минут</span>
          <span style={{ color: C.ink }}>goaxiom.ru</span>
        </div>
      </div>
    ),
    { width: 1200, height: 630, fonts: await loadFonts(), headers: { "Cache-Control": "public, max-age=86400, immutable" } },
  );
}
