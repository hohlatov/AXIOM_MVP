"use client";

import { compileExpr } from "@/lib/safeExpr";

/**
 * График, чертёж или координатная прямая — от ассистента или к заданию навыка (graph_spec из базы знаний
 * Валентины, тот же формат). Спецификация считается недоверенной: рисуем только известные элементы, числа проверяем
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
  const marks = elements.flatMap((e) => (e.kind === "point" && num(e.x) && num(e.y)
    ? [{ x: e.x, y: e.y, name: label(e.label), open: e.filled === false }] : []));
  const lines = elements.flatMap((e) => {
    if (e.kind !== "polyline" || !Array.isArray(e.points)) return [];
    const pts = e.points.map(pair).filter((p): p is [number, number] => !!p).slice(0, 60);
    return pts.length >= 2 ? [pts] : [];
  });
  if (!curves.length && !marks.length && !lines.length) return null;

  const yr = pair(spec.y_range);
  let [y0, y1] = yr && yr[0] < yr[1] ? yr : [Infinity, -Infinity];
  if (!yr) {
    for (const c of curves) for (const p of c.pts) if (p) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
    for (const m of marks) { y0 = Math.min(y0, m.y); y1 = Math.max(y1, m.y); }
    for (const l of lines) for (const p of l) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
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
        let prev: number | null = null;
        for (const p of c.pts) {
          if (!p || !inside(p[1])) { pen = false; prev = null; continue; }
          // Разрыв у асимптоты (гипербола): не соединяем точки, между которыми кривая «прыгает» через весь график
          if (prev !== null && Math.abs(sy(p[1]) - prev) > H * 0.45) pen = false;
          d += `${pen ? "L" : "M"}${sx(p[0]).toFixed(1)} ${sy(p[1]).toFixed(1)} `;
          pen = true;
          prev = sy(p[1]);
        }
        return d ? <path key={i} d={d} fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="2" /> : null;
      })}
      {lines.map((l, i) => (
        <polyline key={`l${i}`} points={l.map((p) => `${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join(" ")}
          fill="none" stroke={COLORS[(curves.length + i) % COLORS.length]} strokeWidth="2" />
      ))}
      {marks.map((m, i) => (
        <g key={`m${i}`}>
          <circle cx={sx(m.x)} cy={sy(m.y)} r="3.5" fill={m.open ? "#ffffff" : "#be123c"} stroke="#be123c" strokeWidth={m.open ? 1.5 : 0} />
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

  const elements = items(spec.elements);
  const xs = names.map((n) => pts[n][0]);
  const ys = names.map((n) => pts[n][1]);
  for (const e of elements) {   // окружность целиком должна поместиться в кадр
    if (e.kind === "circle" && typeof e.center === "string" && e.center in pts && num(e.radius)) {
      const [cx, cy] = pts[e.center];
      xs.push(cx - e.radius, cx + e.radius);
      ys.push(cy - e.radius, cy + e.radius);
    }
  }
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const span = Math.max(maxX - minX, maxY - minY, 1e-6);
  const k = Math.min((W - 2 * PAD) / span, (H - 2 * PAD) / span);
  const ox = (W - k * (maxX - minX)) / 2 - k * minX;
  const oy = (H + k * (maxY - minY)) / 2 + k * minY;
  const X = (n: string) => ox + k * pts[n][0];
  const Y = (n: string) => oy - k * pts[n][1];
  const known = (n: unknown): n is string => typeof n === "string" && n in pts;
  const sxp = (x: number) => ox + k * x;
  const syp = (y: number) => oy - k * y;

  return (
    <Frame title="Чертёж">
      {elements.map((e, i) => {
        if (e.kind === "polygon" && Array.isArray(e.vertices) && e.vertices.every(known) && e.vertices.length >= 3) {
          const v = e.vertices as string[];
          return <polygon key={i} points={v.map((n) => `${X(n)},${Y(n)}`).join(" ")} fill="#eef2ff" stroke="#4f46e5" strokeWidth="2" />;
        }
        if (e.kind === "segment" && known(e.from) && known(e.to)) {
          return <line key={i} x1={X(e.from)} y1={Y(e.from)} x2={X(e.to)} y2={Y(e.to)} stroke="#4f46e5" strokeWidth="2"
            strokeDasharray={e.style === "dashed" ? "6 4" : undefined} />;
        }
        if (e.kind === "circle" && known(e.center) && num(e.radius)) {
          return <circle key={i} cx={X(e.center)} cy={Y(e.center)} r={Math.abs(e.radius) * k} fill="none" stroke="#4f46e5" strokeWidth="2" />;
        }
        if (e.kind === "tick" && Array.isArray(e.on) && e.on.length === 2 && known(e.on[0]) && known(e.on[1])) {
          const [a, b] = e.on as [string, string];
          const mx = (X(a) + X(b)) / 2, my = (Y(a) + Y(b)) / 2, dx = X(b) - X(a), dy = Y(b) - Y(a);
          const len = Math.hypot(dx, dy) || 1, nx = (-dy / len) * 6, ny = (dx / len) * 6;
          return <line key={i} x1={mx - nx} y1={my - ny} x2={mx + nx} y2={my + ny} stroke="#4f46e5" strokeWidth="2" />;
        }
        if (e.kind === "text") {
          const at = pair(e.at);
          return at ? <text key={i} x={sxp(at[0])} y={syp(at[1])} fontSize="11" textAnchor="middle" fill="#111827">{label(e.text)}</text> : null;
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

function NumberLine({ spec }: { spec: Spec }) {
  const xr = pair(spec.x_range) ?? [-8, 8];
  const [x0, x1] = xr[0] < xr[1] && xr[1] - xr[0] <= 60 ? xr : [-8, 8];
  const NH = 90;
  const X = (x: number) => PAD + ((x - x0) / (x1 - x0)) * (W - 2 * PAD);
  const ticks: number[] = [];
  for (let x = Math.ceil(x0); x <= Math.floor(x1); x++) ticks.push(x);
  const step = Math.max(1, Math.ceil(ticks.length / 16));   // подписи не слипаются на длинной прямой
  const shading = items(spec.shading).map((s) => [num(s.from) ? s.from : x0, num(s.to) ? s.to : x1] as [number, number]);
  const points = items(spec.points).filter((p) => num(p.x));
  return (
    <svg role="img" aria-label="Координатная прямая" viewBox={`0 0 ${W} ${NH}`} className="mt-2 w-full max-w-sm rounded-lg border border-hairline bg-white">
      {shading.map(([a, b], i) => <line key={`s${i}`} x1={X(a)} x2={X(b)} y1="40" y2="40" stroke="#4f46e5" strokeWidth="6" strokeOpacity="0.35" />)}
      <line x1={PAD - 8} x2={W - PAD + 8} y1="40" y2="40" stroke="#374151" strokeWidth="1.5" />
      <path d={`M${W - PAD + 8} 40 l-8 -4 m8 4 l-8 4`} stroke="#374151" fill="none" />
      {ticks.map((x) => (
        <g key={x}>
          <line x1={X(x)} x2={X(x)} y1="35" y2="45" stroke="#374151" />
          {(x - ticks[0]) % step === 0 && <text x={X(x)} y="62" fontSize="10" textAnchor="middle" fill="#374151">{x}</text>}
        </g>
      ))}
      {points.map((p, i) => (
        <g key={`p${i}`}>
          <circle cx={X(p.x as number)} cy="40" r="4.5" fill={p.filled === false ? "#ffffff" : "#be123c"} stroke="#be123c" strokeWidth="1.5" />
          {label(p.label) && <text x={X(p.x as number)} y="24" fontSize="11" textAnchor="middle" fill="#111827">{label(p.label)}</text>}
        </g>
      ))}
    </svg>
  );
}

export function VisualSpec({ spec }: { spec: Record<string, unknown> | null | undefined }) {
  if (!spec || typeof spec !== "object") return null;
  if (spec.type === "cartesian") return <Cartesian spec={spec} />;
  if (spec.type === "figure") return <Figure spec={spec} />;
  if (spec.type === "number_line") return <NumberLine spec={spec} />;
  return null;
}
