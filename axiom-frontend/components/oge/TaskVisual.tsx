// Данные рисунков приходят из банка Валентины в свободной форме, поэтому типы здесь нестрогие (Spec).
/**
 * Рисунки к условиям заданий ОГЭ: координатная прямая (№7, №13), график функции (№11), диаграмма Эйлера и дерево
 * вероятностей (№10), окружности и касательные (№16), четырёхугольники (№17), клетчатая решётка (№18).
 *
 * Перенесено из сервиса Валентины (frontend/src/components/TaskVisual.jsx, коммит 262d201, с её согласия;
 * docs/architecture/valentina-ui-migration.md). Геометрия расчётов — её; цвета — токены дизайна AXIOM (globals.css,
 * классы .tv-*), поэтому рисунок читается в обеих темах. Добавлено: варианты-рисунки №13 (visual_options) —
 * у неё они не отображались.
 */
import { useId, type ReactNode } from "react";

type Spec = Record<string, any>;
type Pt = { x: number; y: number };

function Svg({ viewBox, kind = "", children }: { viewBox: string; kind?: string; children: ReactNode }) {
  return (
    <svg className={`tv-svg ${kind}`} viewBox={viewBox} role="img" aria-label="Рисунок к заданию">
      {children}
    </svg>
  );
}

// --- Координатная прямая --------------------------------------------------------------------------------------------

export function NumberLine({ data, points, range, axisMarks = [] }: { data?: Spec; points?: any[]; range?: number[]; axisMarks?: number[] }) {
  const xmin = Number(data?.x_range?.[0] ?? range?.[0] ?? -5);
  const xmax = Number(data?.x_range?.[1] ?? range?.[1] ?? 5);
  const X = (x: number) => 45 + ((Number(x) - xmin) / (xmax - xmin)) * 610;
  const endpoints: Spec[] = data?.endpoints || [];
  const intervals: Spec[] = data?.intervals || [];
  const explicitLabels = (data?.labels || []).map((i: Spec) => ({ value: Number(i.value), label: String(i.label ?? i.value) }));
  const supplied = (axisMarks || []).map((v) => ({ value: Number(v), label: String(v) })).filter((x) => Number.isFinite(x.value));
  const span = Math.max(1e-9, xmax - xmin);
  // У задач на координатной прямой всегда должна быть читаемая шкала: если банк даёт только 0/1 или ничего —
  // добавляем равномерные деления (так же, как у Валентины).
  const autoStep = span <= 0.25 ? 0.01 : span <= 1.25 ? 0.1 : span <= 3.2 ? 0.5 : 1;
  const ticks: number[] = [];
  for (let v = Math.ceil((xmin - 1e-10) / autoStep) * autoStep; v <= xmax + 1e-9; v += autoStep) {
    ticks.push(Math.abs(v) < 1e-10 ? 0 : Number(v.toFixed(10)));
  }
  const fmt = (v: number) => {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    const digits = autoStep < 0.1 ? 2 : autoStep < 1 ? 1 : 0;
    return Number(v.toFixed(digits)).toString().replace(".", ",");
  };
  const labelEvery = span <= 3.2 ? 2 : 1;
  const autoLabels = ticks
    .filter((_, i) => supplied.length === 0 || supplied.length <= 2 || i % labelEvery === 0)
    .map((v) => ({ value: v, label: fmt(v) }));
  let labels = [...autoLabels, ...supplied, ...explicitLabels];
  if (data?.show_zero && !labels.some((x) => Math.abs(x.value) < 1e-9)) labels.push({ value: 0, label: "0" });
  labels = labels.filter(
    (item, index, all) =>
      Number.isFinite(item.value) && item.value >= xmin - 1e-9 && item.value <= xmax + 1e-9 &&
      all.findIndex((x) => Math.abs(x.value - item.value) < 1e-9) === index
  );
  return (
    <Svg viewBox="0 0 700 145">
      <line x1="35" y1="66" x2="665" y2="66" className="tv-line" />
      <path d="M665 66 l-10 -6 m10 6 l-10 6" className="tv-line" />
      {ticks.map((v, i) => <line key={`t${i}`} x1={X(v)} y1="62" x2={X(v)} y2="70" className="tv-tick" />)}
      {labels.map((item, i) => (
        <g key={`${item.value}-${i}`}>
          <line x1={X(item.value)} y1="59" x2={X(item.value)} y2="73" className="tv-line" />
          <text x={X(item.value)} y="94" textAnchor="middle" className="tv-mark">{item.label}</text>
        </g>
      ))}
      {(points || []).map(([v, label]: [number, string], i: number) => (
        <g key={`p${i}`}>
          <circle cx={X(v)} cy="66" r="5" className="tv-point" />
          <text x={X(v)} y="43" textAnchor="middle" className="tv-point-label">{label}</text>
        </g>
      ))}
      {intervals.map((it, i) => {
        const l = it.left == null ? xmin : Number(it.left);
        const r = it.right == null ? xmax : Number(it.right);
        return <line key={`i${i}`} x1={X(l)} y1="66" x2={X(r)} y2="66" className="tv-highlight" />;
      })}
      {endpoints.map((e, i) => <circle key={`e${i}`} cx={X(e.value)} cy="66" r="6" className={e.closed ? "tv-point" : "tv-open"} />)}
    </Svg>
  );
}

// --- Диаграмма Эйлера и дерево вероятностей (№10) --------------------------------------------------------------------

function Euler({ d }: { d: Spec }) {
  const u = d.universe || { width: 520, height: 300 };
  return (
    <Svg viewBox={`0 0 ${u.width} ${u.height}`}>
      <rect x="8" y="8" width={u.width - 16} height={u.height - 16} rx="8" className="tv-box" />
      {(d.circles || []).map((c: Spec) => (
        <g key={c.id}>
          <circle cx={c.cx} cy={c.cy} r={c.r} className="tv-line" />
          <text x={c.cx} y={c.cy - c.r + 24} textAnchor="middle" className="tv-text">{c.label}</text>
        </g>
      ))}
      {Object.entries(d.regions || {}).map(([k, r]: [string, any]) => (
        <text key={k} x={r.x} y={r.y} textAnchor="middle" className="tv-value">{r.value}</text>
      ))}
      <text x="22" y="30" className="tv-text">{u.label}</text>
    </Svg>
  );
}

function ProbabilityTree({ d }: { d: Spec }) {
  const nodes: Spec[] = d.nodes || [];
  const edges: Spec[] = d.edges || [];
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const W = Math.max(460, ...nodes.map((n) => Number(n.x || 0) + 70));
  const H = Math.max(330, ...nodes.map((n) => Number(n.y || 0) + 50));
  const fmt = (v: unknown) => (typeof v === "number" ? String(v).replace(".", ",") : String(v ?? ""));
  return (
    <Svg viewBox={`0 0 ${W} ${H}`}>
      {edges.map((e, i) => {
        const a = byId[e.from], b = byId[e.to];
        if (!a || !b) return null;
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
        return (
          <g key={i}>
            <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="tv-line" />
            <rect x={mx - 25} y={my - 15} width="50" height="24" rx="5" className="tv-badge" />
            <text x={mx} y={my + 2} textAnchor="middle" className="tv-text">{fmt(e.probability)}</text>
          </g>
        );
      })}
      {nodes.map((n) => (
        <g key={n.id}>
          <circle cx={n.x} cy={n.y} r="5" className="tv-point" />
          {n.id === "start"
            ? <text x={n.x - 14} y={n.y + 5} textAnchor="end" className="tv-label">{n.label}</text>
            : <text x={n.x + 10} y={n.y - 9} className="tv-label">{n.label}</text>}
        </g>
      ))}
    </Svg>
  );
}

// --- График функции (№11) -------------------------------------------------------------------------------------------

function evalGraph(ex: Spec, x: number): number | null {
  if (ex.family === "linear") return (ex.k ?? 1) * x + (ex.b ?? 0);
  if (ex.family === "quadratic") {
    if (ex.h !== undefined || ex.v !== undefined) return (ex.a ?? 1) * (x - (ex.h ?? 0)) ** 2 + (ex.v ?? 0);
    return (ex.a ?? 1) * x * x + (ex.b ?? 0) * x + (ex.c ?? 0);
  }
  if (ex.family === "abs") return (ex.a ?? 1) * Math.abs(x - (ex.h ?? 0)) + (ex.v ?? 0);
  if (ex.family === "sqrt") {
    const z = x - (ex.h ?? 0);
    return z < 0 ? null : (ex.a ?? 1) * Math.sqrt(z) + (ex.v ?? ex.k ?? 0);
  }
  if (ex.family === "inverse") {
    const z = x - (ex.h ?? 0);
    return Math.abs(z) < 1e-8 ? null : (ex.a ?? ex.k ?? 1) / z + (ex.v ?? 0);
  }
  return null;
}

function FunctionGraph({ g }: { g: Spec }) {
  const clipId = useId(); // кривая за пределами диапазона не должна вылезать из рамки рисунка
  const W = 560, H = 330, xRange = g.x_range || [-6, 6], yRange = g.y_range || [-5, 5];
  const left = 34, right = W - 22, top = 18, bottom = H - 28;
  const X = (x: number) => left + ((x - xRange[0]) / (xRange[1] - xRange[0])) * (right - left);
  const Y = (y: number) => bottom - ((y - yRange[0]) / (yRange[1] - yRange[0])) * (bottom - top);
  const ex = g.expression || {};
  const paths: string[][] = [];
  let current: string[] = [];
  const step = (xRange[1] - xRange[0]) / 320;
  for (let x = xRange[0]; x <= xRange[1] + step / 2; x += step) {
    const y = evalGraph(ex, x);
    if (y === null || !Number.isFinite(y) || y < yRange[0] - 2 || y > yRange[1] + 2) {
      if (current.length) paths.push(current);
      current = [];
      continue;
    }
    current.push(`${X(x)},${Y(y)}`);
  }
  if (current.length) paths.push(current);
  const minimal = g.render_mode === "signs_minimal";
  const showGrid = !minimal && g.show_grid !== false;
  const gridStep = Number(g.grid_step || 1);
  const grid: ReactNode[] = [];
  if (showGrid) {
    for (let x = Math.ceil(xRange[0] / gridStep) * gridStep; x <= xRange[1] + 1e-9; x += gridStep)
      if (Math.abs(x) > 1e-9) grid.push(<line key={`gx${x}`} x1={X(x)} y1={top} x2={X(x)} y2={bottom} className="tv-grid" />);
    for (let y = Math.ceil(yRange[0] / gridStep) * gridStep; y <= yRange[1] + 1e-9; y += gridStep)
      if (Math.abs(y) > 1e-9) grid.push(<line key={`gy${y}`} x1={left} y1={Y(y)} x2={right} y2={Y(y)} className="tv-grid" />);
  }
  const xAxisY = Y(0), yAxisX = X(0);
  return (
    <Svg viewBox={`0 0 ${W} ${H}`}>
      {grid}
      <line x1={left} y1={xAxisY} x2={right} y2={xAxisY} className="tv-line" />
      <line x1={yAxisX} y1={bottom} x2={yAxisX} y2={top} className="tv-line" />
      <path d={`M ${right} ${xAxisY} l-9 -5 m9 5 l-9 5`} className="tv-line" />
      <path d={`M ${yAxisX} ${top} l-5 9 m5 -9 l5 9`} className="tv-line" />
      <text x={right - 4} y={xAxisY - 9} className="tv-text">x</text>
      <text x={yAxisX + 8} y={top + 10} className="tv-text">y</text>
      {g.show_origin_label !== false && <text x={yAxisX - 15} y={xAxisY + 18} className="tv-text">0</text>}
      {!minimal && g.show_unit_x !== false && xRange[0] <= 1 && xRange[1] >= 1 && (
        <g>
          <line x1={X(1)} y1={xAxisY - 5} x2={X(1)} y2={xAxisY + 5} className="tv-line" />
          <text x={X(1)} y={xAxisY + 18} textAnchor="middle" className="tv-text">1</text>
        </g>
      )}
      <clipPath id={clipId}><rect x={left} y={top} width={right - left} height={bottom - top} /></clipPath>
      <g clipPath={`url(#${clipId})`}>
        {paths.map((p, i) => <polyline key={i} points={p.join(" ")} className="tv-curve" />)}
      </g>
    </Svg>
  );
}

// --- Геометрия (№16–18) ---------------------------------------------------------------------------------------------

function PointMark({ x, y, label, dx = 0, dy = 0 }: { x: number; y: number; label: string; dx?: number; dy?: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r="3.8" className="tv-point" />
      <text x={x + dx} y={y + dy} className="tv-geo-label">{label}</text>
    </g>
  );
}

function ArcMark({ cx, cy, r, a1, a2 }: { cx: number; cy: number; r: number; a1: number; a2: number }) {
  const p1 = { x: cx + r * Math.cos(a1), y: cy + r * Math.sin(a1) };
  const p2 = { x: cx + r * Math.cos(a2), y: cy + r * Math.sin(a2) };
  let d = a2 - a1;
  while (d < 0) d += Math.PI * 2;
  return <path d={`M ${p1.x} ${p1.y} A ${r} ${r} 0 ${d > Math.PI ? 1 : 0} 1 ${p2.x} ${p2.y}`} className="tv-guide" />;
}

function CircleAngles({ v }: { v: Spec }) {
  const mode = v.mode || "inscribed_to_central";
  const O = { x: 250, y: 160 }, R = 118, A = { x: 154, y: 92 }, B = { x: 346, y: 92 }, C = { x: 185, y: 258 };
  const angleAt = (vertex: Pt, p1: Pt, p2: Pt, r = 27) => {
    const a1 = Math.atan2(p1.y - vertex.y, p1.x - vertex.x), a2 = Math.atan2(p2.y - vertex.y, p2.x - vertex.x);
    let d = a2 - a1;
    while (d <= -Math.PI) d += 2 * Math.PI;
    while (d > Math.PI) d -= 2 * Math.PI;
    const mid = a1 + d / 2;
    return { a1, a2, label: { x: vertex.x + Math.cos(mid) * (r + 21), y: vertex.y + Math.sin(mid) * (r + 21) + 5 } };
  };
  const ins = angleAt(C, A, B, 28), cen = angleAt(O, A, B, 32);
  const arcA = Math.atan2(A.y - O.y, A.x - O.x), arcB = Math.atan2(B.y - O.y, B.x - O.x);
  return (
    <Svg viewBox="0 0 500 340" kind="tv-geometry">
      <circle cx={O.x} cy={O.y} r={R} className="tv-line" />
      <line x1={C.x} y1={C.y} x2={A.x} y2={A.y} className="tv-line" />
      <line x1={C.x} y1={C.y} x2={B.x} y2={B.y} className="tv-line" />
      {(mode === "inscribed_to_central" || mode === "central_to_inscribed") && (
        <>
          <line x1={O.x} y1={O.y} x2={A.x} y2={A.y} className="tv-dash" />
          <line x1={O.x} y1={O.y} x2={B.x} y2={B.y} className="tv-dash" />
        </>
      )}
      {mode === "inscribed_to_central" && (
        <>
          <ArcMark cx={C.x} cy={C.y} r={28} a1={ins.a1} a2={ins.a2} />
          <text x={ins.label.x - 9} y={ins.label.y} textAnchor="middle" className="tv-measure">{v.inscribed_angle} °</text>
        </>
      )}
      {mode === "central_to_inscribed" && (
        <>
          <ArcMark cx={O.x} cy={O.y} r={32} a1={cen.a1} a2={cen.a2} />
          <text x={cen.label.x - 7} y={cen.label.y} textAnchor="middle" className="tv-measure">{v.central_angle} °</text>
        </>
      )}
      {mode === "arc_to_inscribed" && (
        <>
          <ArcMark cx={O.x} cy={O.y} r={R} a1={arcA} a2={arcB} />
          <text x={O.x} y="35" textAnchor="middle" className="tv-measure">дуга AB = {v.arc_deg} °</text>
        </>
      )}
      <PointMark x={A.x} y={A.y} label="A" dx={-22} dy={-10} />
      <PointMark x={B.x} y={B.y} label="B" dx={12} dy={-10} />
      <PointMark x={C.x} y={C.y} label="C" dx={-22} dy={22} />
      <PointMark x={O.x} y={O.y} label="O" dx={12} dy={5} />
    </Svg>
  );
}

function Dimension({ x1, y1, x2, y2, label }: { x1: number; y1: number; x2: number; y2: number; label: string }) {
  return (
    <g>
      <line x1={x1} y1={y1} x2={x2} y2={y2} className="tv-dimension" />
      <text x={(x1 + x2) / 2} y={(y1 + y2) / 2} textAnchor="middle" dominantBaseline="middle" className="tv-measure">{label}</text>
    </g>
  );
}

const POLYGONS: Record<string, number[][]> = {
  rhombus: [[90, 170], [230, 65], [390, 170], [250, 275]],
  rectangle: [[105, 80], [395, 80], [395, 255], [105, 255]],
  parallelogram: [[145, 80], [410, 80], [365, 255], [100, 255]],
  trapezoid: [[155, 80], [345, 80], [415, 255], [85, 255]],
};

function GenericPolygon({ type, v }: { type: string; v: Spec }) {
  const p = POLYGONS[type] || POLYGONS.rectangle;
  const [A, B, C, D] = p;
  const mode = v.mode || "";
  const midpoint = (a: number[], b: number[]) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const center = [(A[0] + C[0]) / 2, (A[1] + C[1]) / 2];
  const showFirstDiagonal = v.show_diagonals || v.show_diagonal || ["diagonal_side", "diagonal_angle", "diagonals_intersection"].includes(mode);
  const showSecondDiagonal = v.show_diagonals || ["diagonal_angle", "diagonals_intersection"].includes(mode) || type === "rhombus";
  const height = () => {
    const foot = type === "parallelogram" ? [A[0] - 45, C[1]] : [B[0], C[1]];
    const topPt = type === "parallelogram" ? A : B;
    return (
      <>
        <line x1={topPt[0]} y1={topPt[1]} x2={foot[0]} y2={foot[1]} className="tv-dash" />
        <path d={`M ${foot[0]} ${foot[1] - 13} h 13 v 13`} className="tv-guide" />
        {v.height != null && <text x={foot[0] - 14} y={(topPt[1] + foot[1]) / 2} textAnchor="end" className="tv-measure">{v.height}</text>}
      </>
    );
  };
  return (
    <Svg viewBox="0 0 500 340" kind="tv-geometry">
      <polygon points={p.map((x) => x.join(",")).join(" ")} className="tv-line" />
      <text x={A[0] - 22} y={A[1] + 8} className="tv-geo-label">A</text>
      <text x={B[0] - 2} y={B[1] - 15} className="tv-geo-label">B</text>
      <text x={C[0] + 12} y={C[1] + 8} className="tv-geo-label">C</text>
      <text x={D[0] - 7} y={D[1] + 25} className="tv-geo-label">D</text>
      {showFirstDiagonal && (
        <>
          <line x1={A[0]} y1={A[1]} x2={C[0]} y2={C[1]} className="tv-dash" />
          {showSecondDiagonal && <line x1={B[0]} y1={B[1]} x2={D[0]} y2={D[1]} className="tv-dash" />}
        </>
      )}
      {(v.show_height || mode === "base_height" || mode === "area") && height()}
      {(v.show_midline || mode === "midline") && (
        <>
          <line x1={(A[0] + D[0]) / 2} y1={(A[1] + D[1]) / 2} x2={(B[0] + C[0]) / 2} y2={(B[1] + C[1]) / 2} className="tv-dash" />
          <text x={center[0]} y={center[1] - 9} textAnchor="middle" className="tv-hint">средняя линия</text>
        </>
      )}
      {mode === "midpoint_trapezoid" && (() => {
        const E = midpoint(C, D);
        return (
          <>
            <circle cx={E[0]} cy={E[1]} r="4" className="tv-point" />
            <text x={E[0] + 8} y={E[1] + 21} className="tv-geo-label">E</text>
          </>
        );
      })()}
      {v.side != null && <Dimension x1={A[0] - 27} y1={A[1]} x2={D[0] - 27} y2={D[1]} label={`AD = ${v.side}`} />}
      {v.base != null && <Dimension x1={D[0]} y1={D[1] + 28} x2={C[0]} y2={C[1] + 28} label={`DC = ${v.base}`} />}
      {Array.isArray(v.bases) && (
        <>
          <Dimension x1={A[0]} y1={A[1] - 25} x2={B[0]} y2={B[1] - 25} label={`AB = ${v.bases[0]}`} />
          <Dimension x1={D[0]} y1={D[1] + 28} x2={C[0]} y2={C[1] + 28} label={`DC = ${v.bases[1]}`} />
        </>
      )}
      {v.perimeter != null && <text x="250" y="322" textAnchor="middle" className="tv-measure">P = {v.perimeter}</text>}
      {v.diagonal != null && (() => {
        const m = midpoint(A, C);
        return <text x={m[0] + 18} y={m[1] - 12} textAnchor="middle" className="tv-measure">AC = {v.diagonal}</text>;
      })()}
      {v.d1 != null && <text x={center[0] + 58} y={center[1] - 18} className="tv-measure">AC = {v.d1}</text>}
      {v.d2 != null && <text x={center[0] - 72} y={center[1] + 28} className="tv-measure">BD = {v.d2}</text>}
      {v.AC != null && <text x={center[0] + 56} y={center[1] - 17} className="tv-measure">AC = {v.AC}</text>}
      {v.BD != null && <text x={center[0] - 64} y={center[1] + 29} className="tv-measure">BD = {v.BD}</text>}
      {v.angle != null && (
        <>
          <path d={`M ${A[0] + 25} ${A[1]} A 25 25 0 0 0 ${A[0] + 18} ${A[1] - 17}`} className="tv-guide" />
          <text x={A[0] + 41} y={A[1] - 15} className="tv-measure">{v.angle}°</text>
        </>
      )}
      {v.sum_base_angles != null && <text x="250" y="322" textAnchor="middle" className="tv-measure">∠A + ∠D = {v.sum_base_angles}°</text>}
      {v.area != null && <text x="250" y="322" textAnchor="middle" className="tv-measure">S = {v.area}</text>}
    </Svg>
  );
}

function extendLinePast(a: Pt, b: Pt, amount = 80): Pt {
  const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
  return { x: b.x + (dx / len) * amount, y: b.y + (dy / len) * amount };
}

function lineCircleIntersections(P: Pt, Q: Pt, O: Pt, R: number) {
  const dx = Q.x - P.x, dy = Q.y - P.y, fx = P.x - O.x, fy = P.y - O.y;
  const qa = dx * dx + dy * dy, qb = 2 * (fx * dx + fy * dy), qc = fx * fx + fy * fy - R * R;
  const disc = qb * qb - 4 * qa * qc;
  if (disc < 0) return [];
  const root = Math.sqrt(disc);
  return [(-qb - root) / (2 * qa), (-qb + root) / (2 * qa)].sort((a, b) => a - b).map((t) => ({ x: P.x + t * dx, y: P.y + t * dy, t }));
}

/** Устойчивый выбор компоновки по id задания: у одной задачи рисунок всегда один и тот же. */
function stableVariant(key: string, count: number) {
  let h = 2166136261;
  for (let i = 0; i < key.length; i++) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) % count;
}

function tangentPoints(O: Pt, R: number, P: Pt): Pt[] {
  const ux = P.x - O.x, uy = P.y - O.y, d2 = ux * ux + uy * uy;
  if (d2 <= R * R) return [];
  const base = (R * R) / d2, off = (R * Math.sqrt(d2 - R * R)) / d2;
  const bx = O.x + ux * base, by = O.y + uy * base, ox = -uy * off, oy = ux * off;
  return [{ x: bx + ox, y: by + oy }, { x: bx - ox, y: by - oy }];
}

function labelOffset(O: Pt, p: Pt, extra = 14) {
  const dx = p.x - O.x, dy = p.y - O.y, len = Math.hypot(dx, dy) || 1;
  return { dx: (dx / len) * extra, dy: (dy / len) * extra + 5 };
}

const TANGENT_LAYOUTS = [
  { P: { x: 455, y: 160 }, sec: 35 }, { P: { x: 45, y: 160 }, sec: -35 },
  { P: { x: 250, y: 305 }, sec: 34 }, { P: { x: 250, y: 15 }, sec: -34 },
  { P: { x: 430, y: 285 }, sec: 30 }, { P: { x: 70, y: 285 }, sec: -30 },
  { P: { x: 430, y: 35 }, sec: -30 }, { P: { x: 70, y: 35 }, sec: 30 },
];

function CircleTangent({ v, secant = false, layoutKey }: { v: Spec; secant?: boolean; layoutKey: string }) {
  const O = { x: 250, y: 160 }, R = 82;
  const variant = stableVariant(layoutKey || JSON.stringify(v), TANGENT_LAYOUTS.length);
  const cfg = TANGENT_LAYOUTS[variant], P = cfg.P;
  const tangencies = tangentPoints(O, R, P);
  if (v.mode === "radius_perpendicular_tangent" || tangencies.length < 2) return null;
  const pLabel = { dx: P.x < O.x ? -20 : 10, dy: P.y < O.y ? -8 : 18 };

  if (v.mode === "two_tangents_from_point") {
    const [A, B] = tangencies;
    const Aext = extendLinePast(P, A, 90), Bext = extendLinePast(P, B, 90);
    const ao = labelOffset(O, A), bo = labelOffset(O, B);
    return (
      <Svg viewBox="0 0 500 320" kind="tv-geometry">
        <circle cx={O.x} cy={O.y} r={R} className="tv-line" />
        <line x1={P.x} y1={P.y} x2={Aext.x} y2={Aext.y} className="tv-line" />
        <line x1={P.x} y1={P.y} x2={Bext.x} y2={Bext.y} className="tv-line" />
        <PointMark x={O.x} y={O.y} label="O" dx={10} dy={5} />
        <PointMark x={P.x} y={P.y} label="P" {...pLabel} />
        <PointMark x={A.x} y={A.y} label="A" {...ao} />
        <PointMark x={B.x} y={B.y} label="B" {...bo} />
        <text x={(P.x + A.x) / 2} y={(P.y + A.y) / 2 - 13} textAnchor="middle" className="tv-measure">PA = {v.PA}</text>
      </Svg>
    );
  }
  if (!secant) return null;
  // Секущая намеренно не проходит через центр, чтобы рисунок не подсказывал «диаметр».
  const T = tangencies[variant % 2];
  const px = P.x - O.x, py = P.y - O.y, plen = Math.hypot(px, py) || 1;
  const guide = { x: O.x + (-py / plen) * cfg.sec, y: O.y + (px / plen) * cfg.sec };
  const hits = lineCircleIntersections(P, guide, O, R).filter((h) => h.t > 0);
  if (hits.length < 2) return null;
  const [Asec, Bsec] = hits;
  const Text = extendLinePast(P, T, 90), SecExt = extendLinePast(P, Bsec, 75);
  return (
    <Svg viewBox="0 0 500 320" kind="tv-geometry">
      <circle cx={O.x} cy={O.y} r={R} className="tv-line" />
      <line x1={P.x} y1={P.y} x2={Text.x} y2={Text.y} className="tv-line" />
      <line x1={P.x} y1={P.y} x2={SecExt.x} y2={SecExt.y} className="tv-line" />
      <PointMark x={O.x} y={O.y} label="O" dx={10} dy={5} />
      <PointMark x={P.x} y={P.y} label="P" {...pLabel} />
      <PointMark x={T.x} y={T.y} label="T" {...labelOffset(O, T)} />
      <PointMark x={Asec.x} y={Asec.y} label="A" {...labelOffset(O, Asec)} />
      <PointMark x={Bsec.x} y={Bsec.y} label="B" {...labelOffset(O, Bsec)} />
      <text x={(P.x + Asec.x) / 2} y={(P.y + Asec.y) / 2 - 14} textAnchor="middle" className="tv-measure">PA = {v.PA}</text>
      <text x={(P.x + Bsec.x) / 2} y={(P.y + Bsec.y) / 2 + 22} textAnchor="middle" className="tv-measure">PB = {v.PB}</text>
    </Svg>
  );
}

function GridGeometry({ v }: { v: Spec }) {
  const W = 520, H = 430, pad = 38, kind = v.kind || "";
  let points: Record<string, number[]> = { ...(v.points || {}) };
  let segments: string[][] = [];
  let circles: { x: number; y: number; r: number; label: string }[] = [];
  const cells: number[][] = v.cells || [];
  if (kind === "point_to_line" && v.line) segments.push(v.line);
  if (kind === "triangle_midline") segments.push(["A", "B"], ["B", "C"], ["C", "A"]);
  if (kind === "point_to_midpoint" && points.B && points.C) segments.push(["B", "C"]);
  if (kind === "two_points_distance" && v.show_target_segment) segments.push(["A", "B"]);
  if (kind === "trapezoid_midline") {
    const [a, b] = v.bases || [4, 8], h = v.height || 5;
    points = { A: [0, 0], B: [b, 0], C: [(b + a) / 2, h], D: [(b - a) / 2, h] };
    segments = [["A", "B"], ["B", "C"], ["C", "D"], ["D", "A"]];
  }
  if (kind === "right_triangle") {
    const [a, b] = v.legs || [3, 4];
    points = { A: [0, 0], B: [a, 0], C: [0, b] };
    segments = [["A", "B"], ["A", "C"], ["B", "C"]];
  }
  if (kind === "rectangle_diagonal") {
    const w = v.width || 3, h = v.height || 4;
    points = { A: [0, 0], B: [w, 0], C: [w, h], D: [0, h] };
    segments = [["A", "B"], ["B", "C"], ["C", "D"], ["D", "A"]];
    if (v.show_diagonal) segments.push(["A", "C"]);
  }
  if (kind === "slanted_segment") {
    const [dx, dy] = v.delta || [3, 4], labels = v.labels || ["A", "B"];
    points = { [labels[0]]: [0, 0], [labels[1]]: [dx, dy] };
    segments = [[labels[0], labels[1]]];
  }
  if (kind === "axis_aligned_segment") {
    const L = v.length || 3, labels = v.labels || ["A", "B"];
    points = v.orientation === "vertical" ? { [labels[0]]: [0, 0], [labels[1]]: [0, L] } : { [labels[0]]: [0, 0], [labels[1]]: [L, 0] };
    segments = [[labels[0], labels[1]]];
  }
  if (kind === "figure_side_length" || kind === "area_standard") {
    const w = v.width || 6, h = v.height || 4;
    if (v.shape === "triangle") {
      points = { A: [0, 0], B: [w, 0], C: [w * 0.35, h] };
      segments = [["A", "B"], ["B", "C"], ["C", "A"]];
    } else {
      points = { A: [0, 0], B: [w, 0], C: [w, h], D: [0, h] };
      segments = [["A", "B"], ["B", "C"], ["C", "D"], ["D", "A"]];
    }
  }
  if (kind === "irregular_polygon_area") {
    const verts: number[][] = v.vertices || [];
    points = Object.fromEntries(verts.map((p, i) => [String.fromCharCode(65 + i), p]));
    const names = Object.keys(points);
    segments = names.map((n, i) => [n, names[(i + 1) % names.length]]);
  }
  if (kind === "two_circles_area_ratio") {
    const [r1, r2] = v.radii || [2, 4];
    circles = [{ x: r2, y: r2, r: r1, label: `r=${r1}` }, { x: r2 * 3.2, y: r2, r: r2, label: `r=${r2}` }];
  }
  const raw: number[][] = [...Object.values(points)];
  for (const [x, y] of cells) raw.push([x, y], [x + 1, y + 1]);
  for (const c of circles) raw.push([c.x - c.r, c.y - c.r], [c.x + c.r, c.y + c.r]);
  if (!raw.length) raw.push([0, 0], [10, 10]);
  const minX = Math.floor(Math.min(...raw.map((p) => p[0]))) - 1, maxX = Math.ceil(Math.max(...raw.map((p) => p[0]))) + 1;
  const minY = Math.floor(Math.min(...raw.map((p) => p[1]))) - 1, maxY = Math.ceil(Math.max(...raw.map((p) => p[1]))) + 1;
  const spanX = Math.max(1, maxX - minX), spanY = Math.max(1, maxY - minY);
  const scale = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY);
  const ox = (W - spanX * scale) / 2 - minX * scale, oy = (H + spanY * scale) / 2 + minY * scale;
  const P = ([x, y]: number[]) => [ox + x * scale, oy - y * scale];
  const grid: ReactNode[] = [];
  for (let x = Math.ceil(minX); x <= Math.floor(maxX); x++) {
    const a = P([x, minY]), b = P([x, maxY]);
    grid.push(<line key={`gx${x}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className="tv-grid" />);
  }
  for (let y = Math.ceil(minY); y <= Math.floor(maxY); y++) {
    const a = P([minX, y]), b = P([maxX, y]);
    grid.push(<line key={`gy${y}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className="tv-grid" />);
  }
  return (
    <Svg viewBox={`0 0 ${W} ${H}`}>
      {grid}
      {cells.map(([x, y], i) => {
        const a = P([x, y + 1]), b = P([x + 1, y]);
        return <rect key={i} x={a[0]} y={a[1]} width={b[0] - a[0]} height={b[1] - a[1]} className="tv-cell" />;
      })}
      {segments.map(([a, b], i) => {
        if (!points[a] || !points[b]) return null;
        const p = P(points[a]), q = P(points[b]);
        return <line key={i} x1={p[0]} y1={p[1]} x2={q[0]} y2={q[1]} className="tv-line" />;
      })}
      {circles.map((c, i) => {
        const p = P([c.x, c.y]);
        return (
          <g key={i}>
            <circle cx={p[0]} cy={p[1]} r={c.r * scale} className="tv-line" />
            <text x={p[0]} y={p[1] + 4} textAnchor="middle" className="tv-text">{c.label}</text>
          </g>
        );
      })}
      {Object.entries(points).map(([n, p]) => {
        const q = P(p);
        return (
          <g key={n}>
            <circle cx={q[0]} cy={q[1]} r="5" className="tv-point" />
            <text x={q[0] + 9} y={q[1] - 9} className="tv-label">{n}</text>
          </g>
        );
      })}
    </Svg>
  );
}

// --- Выбор рисунка --------------------------------------------------------------------------------------------------

function Picture({ number, visual, taskId }: { number: number; visual: Spec; taskId: string }) {
  const v = visual.visualization;
  // У Валентины рисунки №17 и части №16 отключены намеренно: условие полное без них, а схема могла бы подсказать ответ.
  if (number === 17) return null;
  if (number === 16 && (v?.type === "incircle_polygon" || v?.type === "circumcircle_polygon" || v?.mode === "radius_perpendicular_tangent")) return null;
  if (visual.diagram?.type === "euler") return <Euler d={visual.diagram} />;
  if (visual.diagram?.type === "probability_tree") return <ProbabilityTree d={visual.diagram} />;
  if (visual.graph?.type === "function") return <FunctionGraph g={visual.graph} />;
  if (v?.type === "number_line") return <NumberLine data={v} />;
  if (v?.type === "circle_angles") return <CircleAngles v={v} />;
  if (["rhombus", "rectangle", "parallelogram", "trapezoid"].includes(v?.type)) return <GenericPolygon type={v.type} v={v} />;
  if (v?.type === "circle_tangent") return <CircleTangent v={v} layoutKey={taskId} />;
  if (v?.type === "circle_tangent_secant") return <CircleTangent v={v} secant layoutKey={taskId} />;
  if (v?.type === "square_grid_geometry") return <GridGeometry v={v} />;
  if (visual.points?.length && visual.range) return <NumberLine points={visual.points} range={visual.range} axisMarks={visual.axis_marks} />;
  return null;
}

/** Рисунок к условию; варианты-рисунки (№13) — пронумерованным списком «Рисунок 1…4». */
export function TaskVisual({ number, visual, taskId }: { number: number; visual: Spec | null; taskId: string }) {
  if (!visual) return null;
  const picture = Picture({ number, visual, taskId }); // функция без хуков: так видно, есть ли рисунок вообще
  const options: Spec[] | undefined = visual.visual_options;
  return (
    <>
      {picture && <div className="mt-4">{picture}</div>}
      {options?.length ? (
        <ol className="mt-4 grid gap-3">
          {options.map((o, i) => (
            <li key={i}>
              <p className="font-mono text-xs text-muted">Рисунок {i + 1}</p>
              <NumberLine data={o} />
            </li>
          ))}
        </ol>
      ) : null}
    </>
  );
}
