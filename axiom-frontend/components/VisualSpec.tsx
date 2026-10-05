"use client";

import { compileExpr } from "@/lib/safeExpr";

/**
 * График или чертёж от ассистента. Спецификация приходит от модели через внешний
 * сервис и считается недоверенной: рисуем только известные элементы, числа проверяем
 * на конечность, выражения считает lib/safeExpr (без eval). Что не распознано — молча
 * пропускается, а если рисовать нечего — компонент ничего не выводит.
 */
type Spec = Record<string, unknown>;
const W = 360;
const H = 260;
const PAD = 28;
const MAX_ELEMENTS = 40;
const COLORS = ["#4f46e5", "#0f766e", "#b45309", "#be123c"];

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const pair = (v: unknown): [number, number] | null =>
  Array.isArray(v) && v.length === 2 && num(v[0]) && num(v[1]) ? [v[0], v[1]] : null;
const label = (v: unknown): string => (typeof v === "string" ? v.replace(/\$/g, "").slice(0, 40) : "");
const items = (v: unknown): Spec[] =>
  Array.isArray(v) ? v.filter((e): e is Spec => !!e && typeof e === "object").slice(0, MAX_ELEMENTS) : [];

function Frame({ children, title }: { children: React.ReactNode; title: string }) {
  return (
    <svg role="img" aria-label={title} viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full max-w-sm rounded-lg border border-hairline bg-white">
      {children}
    </svg>
  );
}

function Cartesian({ spec }: { spec: Spec }) {
  const xr = pair(spec.x_range) ?? [-6, 6];
  const [x0, x1] = xr[0] < xr[1] ? xr : [-6, 6];
  const elements = items(spec.elements);

  const curves = elements.flatMap((e) => {
    if (e.kind !== "function") return [];
    const f = compileExpr(e.expr);
    if (!f) return [];
    const dom = pair(e.domain);
    const [a, b] = dom && dom[0] < dom[1] ? [Math.max(dom[0], x0), Math.min(dom[1], x1)] : [x0, x1];
    const pts: Array<[number, number] | null> = [];
    for (let i = 0; i <= 200; i++) {
      const x = a + ((b - a) * i) / 200;
      const y = f(x);
      pts.push(Number.isFinite(y) ? [x, y] : null);
    }
    return [{ pts, name: label(e.label) }];
  });
  const marks = elements.flatMap((e) => (e.kind === "point" && num(e.x) && num(e.y) ? [{ x: e.x, y: e.y, name: label(e.label) }] : []));
  if (!curves.length && !marks.length) return null;

  const yr = pair(spec.y_range);
  let [y0, y1] = yr && yr[0] < yr[1] ? yr : [Infinity, -Infinity];
  if (!yr) {
    for (const c of curves) for (const p of c.pts) if (p) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
    for (const m of marks) { y0 = Math.min(y0, m.y); y1 = Math.max(y1, m.y); }
    y0 = Math.max(Math.min(y0, -1), -50);
    y1 = Math.min(Math.max(y1, 1), 50);
  }
  const sx = (x: number) => PAD + ((x - x0) / (x1 - x0)) * (W - 2 * PAD);
  const sy = (y: number) => H - PAD - ((y - y0) / (y1 - y0)) * (H - 2 * PAD);
  const inside = (y: number) => y >= y0 - (y1 - y0) && y <= y1 + (y1 - y0);

  const ticks = (a: number, b: number) => {
    const step = Math.max(1, Math.round((b - a) / 8));
    const out: number[] = [];
    for (let v = Math.ceil(a / step) * step; v <= b; v += step) out.push(v);
    return out;
  };

  return (
    <Frame title="График">
      {spec.grid !== false && ticks(x0, x1).map((v) => <line key={`gx${v}`} x1={sx(v)} x2={sx(v)} y1={PAD} y2={H - PAD} stroke="#e5e7eb" />)}
      {spec.grid !== false && ticks(y0, y1).map((v) => <line key={`gy${v}`} y1={sy(v)} y2={sy(v)} x1={PAD} x2={W - PAD} stroke="#e5e7eb" />)}
      {x0 <= 0 && x1 >= 0 && <line x1={sx(0)} x2={sx(0)} y1={PAD} y2={H - PAD} stroke="#6b7280" />}
      {y0 <= 0 && y1 >= 0 && <line y1={sy(0)} y2={sy(0)} x1={PAD} x2={W - PAD} stroke="#6b7280" />}
      {ticks(x0, x1).map((v) => <text key={`tx${v}`} x={sx(v)} y={H - 10} fontSize="9" textAnchor="middle" fill="#6b7280">{v}</text>)}
      {ticks(y0, y1).map((v) => <text key={`ty${v}`} x={PAD - 4} y={sy(v) + 3} fontSize="9" textAnchor="end" fill="#6b7280">{v}</text>)}
      {curves.map((c, i) => {
        let d = "";
        let pen = false;
        for (const p of c.pts) {
          if (!p || !inside(p[1])) { pen = false; continue; }
          d += `${pen ? "L" : "M"}${sx(p[0]).toFixed(1)} ${sy(p[1]).toFixed(1)} `;
          pen = true;
        }
        return d ? <path key={i} d={d} fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="2" /> : null;
      })}
      {marks.map((m, i) => (
        <g key={`m${i}`}>
          <circle cx={sx(m.x)} cy={sy(m.y)} r="3.5" fill="#be123c" />
          {m.name && <text x={sx(m.x) + 6} y={sy(m.y) - 6} fontSize="11" fill="#111827">{m.name}</text>}
        </g>
      ))}
    </Frame>
  );
}

function Figure({ spec }: { spec: Spec }) {
  const raw = spec.points && typeof spec.points === "object" ? (spec.points as Record<string, unknown>) : {};
  const pts: Record<string, [number, number]> = {};
  for (const [name, v] of Object.entries(raw).slice(0, 30)) {
    const p = pair(v);
    if (p) pts[name.slice(0, 4)] = p;
  }
  const names = Object.keys(pts);
  if (!names.length) return null;

  const xs = names.map((n) => pts[n][0]);
  const ys = names.map((n) => pts[n][1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const span = Math.max(maxX - minX, maxY - minY, 1e-6);
  const k = Math.min((W - 2 * PAD) / span, (H - 2 * PAD) / span);
  const ox = (W - k * (maxX - minX)) / 2 - k * minX;
  const oy = (H + k * (maxY - minY)) / 2 + k * minY;
  const X = (n: string) => ox + k * pts[n][0];
  const Y = (n: string) => oy - k * pts[n][1];
  const known = (n: unknown): n is string => typeof n === "string" && n in pts;

  const elements = items(spec.elements);
  return (
    <Frame title="Чертёж">
      {elements.map((e, i) => {
        if (e.kind === "polygon" && Array.isArray(e.vertices) && e.vertices.every(known) && e.vertices.length >= 3) {
          const v = e.vertices as string[];
          return <polygon key={i} points={v.map((n) => `${X(n)},${Y(n)}`).join(" ")} fill="#eef2ff" stroke="#4f46e5" strokeWidth="2" />;
        }
        if (e.kind === "segment" && known(e.from) && known(e.to)) {
          return <line key={i} x1={X(e.from)} y1={Y(e.from)} x2={X(e.to)} y2={Y(e.to)} stroke="#4f46e5" strokeWidth="2" />;
        }
        if (e.kind === "length_label" && Array.isArray(e.on) && e.on.length === 2 && known(e.on[0]) && known(e.on[1])) {
          const [a, b] = e.on as [string, string];
          return <text key={i} x={(X(a) + X(b)) / 2 + 4} y={(Y(a) + Y(b)) / 2 - 4} fontSize="11" fill="#111827">{label(e.text)}</text>;
        }
        if (e.kind === "angle_mark" && known(e.vertex)) {
          return <text key={i} x={X(e.vertex) + 8} y={Y(e.vertex) - 8} fontSize="11" fill="#b45309">{label(e.label)}</text>;
        }
        return null;
      })}
      {spec.show_labels !== false && names.map((n) => (
        <g key={n}>
          <circle cx={X(n)} cy={Y(n)} r="3" fill="#111827" />
          <text x={X(n) + 6} y={Y(n) - 6} fontSize="12" fontWeight="600" fill="#111827">{n}</text>
        </g>
      ))}
    </Frame>
  );
}

export function VisualSpec({ spec }: { spec: Record<string, unknown> | null | undefined }) {
  if (!spec || typeof spec !== "object") return null;
  if (spec.type === "cartesian") return <Cartesian spec={spec} />;
  if (spec.type === "figure") return <Figure spec={spec} />;
  return null;
}
