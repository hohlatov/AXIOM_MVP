/**
 * Чертёж планиметрии её движка: №16 (circle_practice) и №17–18 (plane_figure) — окружность, точки (имена с «_» не
 * подписываются), отрезки, дуги углов с подписями, прямые углы, длины у отрезков, равные стороны, выделенные дуги
 * окружности, клетчатая сетка и заливка фигуры.
 *
 * Перенесено из сервиса Валентины (frontend/src/components/PlaneFigureVisual.jsx, коммит e64bf87): раскладка подписей —
 * её; цвета — токены AXIOM (.tv-*), поэтому чертёж читается в обеих темах. Добавлено: равные стороны и углы без
 * from_/to (у circle_practice — как в её TrianglePracticeVisual). Данные из внешнего сервиса: берём только числа и
 * короткие строки, ничего не исполняем.
 */
import { useId } from "react";

type Spec = Record<string, any>;
type Pt = [number, number];

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const pt = (v: unknown): v is Pt => Array.isArray(v) && num(v[0]) && num(v[1]);
const label = (v: unknown) => (typeof v === "string" || typeof v === "number" ? String(v).slice(0, 12) : "");
const list = (v: unknown, max = 40): Spec[] => (Array.isArray(v) ? v.filter((x) => x && typeof x === "object").slice(0, max) : []);
const LABEL = { fontSize: 22 };

export function PlaneFigure({ spec }: { spec: Spec }) {
  const id = useId();
  const raw: Record<string, Pt> = {};
  for (const [name, p] of Object.entries(spec.points && typeof spec.points === "object" ? spec.points : {}).slice(0, 30)) {
    if (pt(p)) raw[name.slice(0, 4)] = p;
  }
  const entries = Object.entries(raw);
  if (!entries.length) return null;
  const known = (n: unknown): n is string => typeof n === "string" && n in raw;

  const circle = spec.circle && pt(spec.circle.center) && num(spec.circle.radius) && spec.circle.radius > 0
    ? { center: spec.circle.center as Pt, radius: spec.circle.radius as number } : null;
  const grid = spec.grid && pt(spec.grid.x) && pt(spec.grid.y) && spec.grid.x[1] - spec.grid.x[0] <= 40 && spec.grid.y[1] - spec.grid.y[0] <= 40
    ? { x: spec.grid.x as Pt, y: spec.grid.y as Pt } : null;

  const all: Pt[] = entries.map(([, p]) => p);
  if (circle) all.push([circle.center[0] - circle.radius, circle.center[1] - circle.radius], [circle.center[0] + circle.radius, circle.center[1] + circle.radius]);
  if (grid) all.push([grid.x[0], grid.y[0]], [grid.x[1], grid.y[1]]);
  const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
  const xmin = Math.min(...xs), xmax = Math.max(...xs), ymin = Math.min(...ys), ymax = Math.max(...ys);
  const scale = Math.min(480 / Math.max(1e-6, xmax - xmin), 250 / Math.max(1e-6, ymax - ymin));
  const P = (p: Pt): Pt => [300 + (p[0] - (xmin + xmax) / 2) * scale, 165 - (p[1] - (ymin + ymax) / 2) * scale];
  const pts: Record<string, Pt> = Object.fromEntries(entries.map(([k, p]) => [k, P(p)]));
  const shown = entries.filter(([k]) => !k.startsWith("_"));
  const mid: Pt = circle ? P(circle.center)
    : shown.reduce<Pt>((v, [k]) => [v[0] + pts[k][0] / shown.length, v[1] + pts[k][1] / shown.length], [0, 0]);

  const segments = (Array.isArray(spec.segments) ? spec.segments.slice(0, 40) : [])
    .filter((s: unknown): s is [string, string] => Array.isArray(s) && known(s[0]) && known(s[1]));
  const neighbours = (v: string) => segments.flatMap(([a, b]: [string, string]) => (a === v ? [b] : b === v ? [a] : []));
  // угол без from_/to: две другие вершины треугольника ABC (как у неё), иначе — соседи по отрезкам
  const angles = list(spec.angles).filter((a) => known(a.vertex)).map((a) => {
    let rays: string[] = known(a.from_) && known(a.to) ? [a.from_, a.to] : ["A", "B", "C"].filter((k) => k !== a.vertex && known(k));
    if (rays.length !== 2) rays = neighbours(a.vertex).slice(0, 2);
    return rays.length === 2 ? { vertex: a.vertex as string, from_: rays[0], to: rays[1], label: label(a.label) } : null;
  }).filter((a): a is { vertex: string; from_: string; to: string; label: string } => a !== null);

  const away = (p: Pt, dist: number): Pt => {
    const dx = p[0] - mid[0], dy = p[1] - mid[1], d = Math.hypot(dx, dy);
    return d < 2 ? [p[0] - dist * 0.75, p[1] + dist * 0.75] : [p[0] + (dx / d) * dist, p[1] + (dy / d) * dist];
  };
  // Точки внутри окружности (центр, пересечение хорд) подписываем в самом широком свободном секторе между отрезками и углами.
  const labelAt = (name: string, dist: number): Pt => {
    const p = pts[name];
    if (!circle || Math.hypot(p[0] - mid[0], p[1] - mid[1]) > circle.radius * scale * 0.9) return away(p, dist);
    const rays: number[] = [];
    const push = (q: Pt) => { const dx = q[0] - p[0], dy = q[1] - p[1]; if (Math.hypot(dx, dy) > 1) rays.push(Math.atan2(dy, dx)); };
    segments.forEach(([a, b]: [string, string]) => {
      const A = pts[a], B = pts[b];
      if (a === name) push(B);
      else if (b === name) push(A);
      else {
        const len = Math.hypot(B[0] - A[0], B[1] - A[1]) || 1;
        const t = ((p[0] - A[0]) * (B[0] - A[0]) + (p[1] - A[1]) * (B[1] - A[1])) / len / len;
        if (t > 0 && t < 1 && Math.abs((B[0] - A[0]) * (A[1] - p[1]) - (A[0] - p[0]) * (B[1] - A[1])) / len < 1.5) { push(A); push(B); }
      }
    });
    angles.filter((m) => m.vertex === name).forEach((m) => {
      const a = Math.atan2(pts[m.from_][1] - p[1], pts[m.from_][0] - p[0]);
      let d = Math.atan2(pts[m.to][1] - p[1], pts[m.to][0] - p[0]) - a;
      while (d > Math.PI) d -= 2 * Math.PI;
      while (d < -Math.PI) d += 2 * Math.PI;
      rays.push(a + d / 2);
    });
    if (!rays.length) return Math.hypot(p[0] - mid[0], p[1] - mid[1]) < 2 ? [p[0] - dist * 0.75, p[1] - dist * 0.75] : away(p, dist);
    const sorted = rays.map((r) => (r + 2 * Math.PI) % (2 * Math.PI)).sort((x, y) => x - y);
    let best = 0, dir = 0;
    sorted.forEach((r, i) => {
      const next = i + 1 < sorted.length ? sorted[i + 1] : sorted[0] + 2 * Math.PI, gap = next - r;
      if (gap > best) { best = gap; dir = r + gap / 2; }
    });
    return [p[0] + dist * Math.cos(dir), p[1] + dist * Math.sin(dir)];
  };

  // Сначала углы и буквы точек; подпись длины, попавшая на занятое место, уходит на другую сторону отрезка.
  const angleMarks = angles.map((angle, i) => {
    const p = pts[angle.vertex], a = pts[angle.from_], b = pts[angle.to];
    const k = angles.slice(0, i).filter((m) => m.vertex === angle.vertex).length;
    const start = Math.atan2(a[1] - p[1], a[0] - p[0]);
    let delta = Math.atan2(b[1] - p[1], b[0] - p[0]) - start;
    while (delta > Math.PI) delta -= 2 * Math.PI;
    while (delta < -Math.PI) delta += 2 * Math.PI;
    const end = start + delta, half = start + delta / 2, r = 20 + 13 * k, lr = r + 20 + Math.max(0, (0.6 - Math.abs(delta)) * 40);
    return {
      label: angle.label, at: [p[0] + lr * Math.cos(half), p[1] + lr * Math.sin(half)] as Pt,
      path: `M${p[0] + r * Math.cos(start)} ${p[1] + r * Math.sin(start)} A${r} ${r} 0 0 ${delta > 0 ? 1 : 0} ${p[0] + r * Math.cos(end)} ${p[1] + r * Math.sin(end)}`,
    };
  });
  const pointLabels: Record<string, Pt> = Object.fromEntries(shown.map(([name]) => [name, labelAt(name, 19)]));
  const taken: Pt[] = [...Object.values(pointLabels), ...angleMarks.filter((m) => m.label).map((m) => m.at)];
  const measureMarks = list(spec.measures).filter((m) => known(m.from_) && known(m.to)).map((m) => {
    const a = pts[m.from_], b = pts[m.to], c: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    let n: Pt = [-(b[1] - a[1]) / len, (b[0] - a[0]) / len];
    if (n[0] * (c[0] - mid[0]) + n[1] * (c[1] - mid[1]) < 0) n = [-n[0], -n[1]];
    const near = (q: Pt) => taken.some((t) => Math.hypot(t[0] - q[0], t[1] - q[1]) < 24);
    const crowded = shown.some(([k]) => Math.hypot(pts[k][0] - c[0], pts[k][1] - c[1]) < 4), order = crowded ? [0.27, 0.73, 0.5] : [0.5, 0.3, 0.7];
    const spots = [1, -1].flatMap((side) => order.map((t) => [a[0] + (b[0] - a[0]) * t + side * n[0] * 18, a[1] + (b[1] - a[1]) * t + side * n[1] * 18] as Pt));
    const at = spots.find((q) => !near(q)) || spots[0];
    taken.push(at);
    return { label: label(m.label), at };
  });
  const equal = (Array.isArray(spec.equal_sides) ? spec.equal_sides.slice(0, 12) : [])
    .filter((s: unknown): s is [string, string] => Array.isArray(s) && known(s[0]) && known(s[1]));
  const onCircle = (deg: number): Pt => {
    const c = P(circle!.center);
    return [c[0] + circle!.radius * scale * Math.cos((deg * Math.PI) / 180), c[1] - circle!.radius * scale * Math.sin((deg * Math.PI) / 180)];
  };
  const fill = (Array.isArray(spec.fill) ? spec.fill.slice(0, 20) : []).filter(known);
  const description = typeof spec.description === "string" ? spec.description.slice(0, 300) : "Чертёж к задаче";

  return (
    <svg className="tv-svg" viewBox="0 0 600 330" role="img" aria-labelledby={id}>
      <title id={id}>{description}</title>
      {grid && (
        <g>
          {Array.from({ length: grid.x[1] - grid.x[0] + 1 }, (_, i) => grid.x[0] + i).map((x) => {
            const [x1, y1] = P([x, grid.y[0]]), [x2, y2] = P([x, grid.y[1]]);
            return <line key={`gx${x}`} x1={x1} y1={y1} x2={x2} y2={y2} className="tv-grid" />;
          })}
          {Array.from({ length: grid.y[1] - grid.y[0] + 1 }, (_, i) => grid.y[0] + i).map((y) => {
            const [x1, y1] = P([grid.x[0], y]), [x2, y2] = P([grid.x[1], y]);
            return <line key={`gy${y}`} x1={x1} y1={y1} x2={x2} y2={y2} className="tv-grid" />;
          })}
        </g>
      )}
      {fill.length > 2 && <polygon points={fill.map((k: string) => pts[k].join(",")).join(" ")} style={{ fill: "rgb(var(--ai))", fillOpacity: 0.15, stroke: "none" }} />}
      {circle && <circle cx={P(circle.center)[0]} cy={P(circle.center)[1]} r={circle.radius * scale} className="tv-line" />}
      {circle && list(spec.arcs, 12).filter((arc) => num(arc.start) && num(arc.end)).map((arc, i) => {
        const sweep = (((arc.end - arc.start) % 360) + 360) % 360, a = onCircle(arc.start), b = onCircle(arc.end), m = ((arc.start + sweep / 2) * Math.PI) / 180;
        const c = P(circle.center), rr = circle.radius * scale + 20, r = circle.radius * scale;
        return (
          <g key={`arc${i}`}>
            <path d={`M${a[0]} ${a[1]} A${r} ${r} 0 ${sweep > 180 ? 1 : 0} 0 ${b[0]} ${b[1]}`} className="tv-line" style={{ strokeWidth: 3.5 }} />
            {label(arc.label) && <text x={c[0] + rr * Math.cos(m)} y={c[1] - rr * Math.sin(m) + 6} textAnchor="middle" className="tv-measure" style={LABEL}>{label(arc.label)}</text>}
          </g>
        );
      })}
      {segments.map(([a, b]: [string, string], i: number) => <line key={`s${i}`} x1={pts[a][0]} y1={pts[a][1]} x2={pts[b][0]} y2={pts[b][1]} className="tv-line" />)}
      {equal.map(([a, b]: [string, string], i: number) => {
        const p = pts[a], q = pts[b], len = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, nx = -(q[1] - p[1]) / len, ny = (q[0] - p[0]) / len;
        const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2;
        return <line key={`e${i}`} x1={mx - nx * 7} y1={my - ny * 7} x2={mx + nx * 7} y2={my + ny * 7} className="tv-line" />;
      })}
      {list(spec.right_angles).filter((r) => known(r.vertex) && known(r.from_) && known(r.to)).map((angle, i) => {
        const p = pts[angle.vertex], a = pts[angle.from_], b = pts[angle.to];
        const unit = (q: Pt): Pt => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1; return [((q[0] - p[0]) / d) * 11, ((q[1] - p[1]) / d) * 11]; };
        const u = unit(a), v = unit(b);
        return <polyline key={`r${i}`} points={`${p[0] + u[0]},${p[1] + u[1]} ${p[0] + u[0] + v[0]},${p[1] + u[1] + v[1]} ${p[0] + v[0]},${p[1] + v[1]}`} className="tv-line" />;
      })}
      {angleMarks.map((m, i) => (
        <g key={`a${i}`}>
          <path d={m.path} className="tv-line" />
          {m.label && <text x={m.at[0]} y={m.at[1] + 6} textAnchor="middle" className="tv-measure" style={LABEL}>{m.label}</text>}
        </g>
      ))}
      {measureMarks.map((m, i) => <text key={`m${i}`} x={m.at[0]} y={m.at[1] + 6} textAnchor="middle" className="tv-measure" style={LABEL}>{m.label}</text>)}
      {shown.map(([name]) => {
        const p = pts[name], l = pointLabels[name];
        return (
          <g key={name}>
            <circle cx={p[0]} cy={p[1]} r="3" className="tv-point" />
            <text x={l[0]} y={l[1] + 7} textAnchor="middle" className="tv-geo-label" style={LABEL}>{name}</text>
          </g>
        );
      })}
    </svg>
  );
}
