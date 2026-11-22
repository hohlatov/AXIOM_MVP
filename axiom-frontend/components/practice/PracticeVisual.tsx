import { VisualSpec } from "@/components/VisualSpec";
import { PlaneFigure } from "@/components/practice/PlaneFigure";
import { PracticeLine } from "@/components/practice/PracticeLine";

/**
 * Рисунок к карточке практики. Типы её движка, которых нет в общих рисунках: №10 — диаграмма Эйлера и дерево
 * вероятностей, №15 — треугольник, №16–18 — окружность и фигуры (PlaneFigure); №7 и №13 — прямая (PracticeLine). Данные из внешнего сервиса: берём только числа
 * и короткие строки, ничего не исполняем. Размеры крупные: на телефоне рисунок ужимается вдвое.
 */
type Spec = Record<string, any>;

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const text = (v: unknown, max = 12) => (typeof v === "string" || typeof v === "number" ? String(v).slice(0, max) : "");
const list = (v: unknown): Spec[] => (Array.isArray(v) ? v.filter((x) => x && typeof x === "object").slice(0, 40) : []);

export function PracticeVisual({ spec }: { spec: Spec }) {
  const box = (node: React.ReactNode) => <div className="mt-4">{node}</div>;
  if (spec.type === "number_line") return box(<PracticeLine spec={spec} />);
  if (spec.type === "euler") return box(<Euler spec={spec} />);
  if (spec.type === "probability_tree") return box(<Tree spec={spec} />);
  if (spec.type === "triangle_practice") return box(<Triangle spec={spec} />);
  if (spec.type === "circle_practice" || spec.type === "plane_figure") return box(<PlaneFigure spec={spec} />);
  return <VisualSpec spec={spec} />;
}

/** Две окружности в прямоугольнике Ω, в каждой области число исходов. Координаты — пиксели её макета. */
function Euler({ spec }: { spec: Spec }) {
  const u = spec.universe ?? {};
  const w = num(u.width) ? u.width : 520, h = num(u.height) ? u.height : 300;
  const circles = list(spec.circles).filter((c) => num(c.cx) && num(c.cy) && num(c.r));
  const regions = Object.values(spec.regions && typeof spec.regions === "object" ? spec.regions : {})
    .filter((r): r is Spec => !!r && typeof r === "object" && num((r as Spec).x) && num((r as Spec).y)).slice(0, 8);
  return (
    <svg className="tv-svg" viewBox={`-10 -10 ${w + 20} ${h + 20}`} role="img" aria-label="Диаграмма Эйлера">
      <rect x="0" y="0" width={w} height={h} rx="10" className="tv-line" />
      <text x="16" y="34" className="tv-label" style={{ fontSize: 26 }}>{text(u.label, 4) || "Ω"}</text>
      {circles.map((c, i) => (
        <g key={i}>
          <circle cx={c.cx} cy={c.cy} r={c.r} className="tv-line" style={{ strokeWidth: 3 }} />
          <text x={c.cx + (i === 0 ? -c.r * 0.95 : c.r * 0.95)} y={c.cy - c.r * 0.9} textAnchor="middle"
                className="tv-label" style={{ fontSize: 28 }}>{text(c.label, 4)}</text>
        </g>
      ))}
      {regions.map((r, i) => (
        <text key={i} x={r.x} y={r.y + 10} textAnchor="middle" className="tv-value" style={{ fontSize: 30 }}>{text(r.value)}</text>
      ))}
    </svg>
  );
}

/** Дерево: узлы с подписями, на ветках вероятности. Координаты — пиксели её макета. */
function Tree({ spec }: { spec: Spec }) {
  const nodes = list(spec.nodes).filter((n) => typeof n.id === "string" && num(n.x) && num(n.y));
  const at = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const edges = list(spec.edges).filter((e) => at[e.from] && at[e.to]);
  if (!nodes.length) return null;
  const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y);
  const half = (label: unknown) => text(label, 10).length * 7 + 10;
  const x0 = Math.min(...xs) - 90, x1 = Math.max(...xs) + 80, y0 = Math.min(...ys) - 30, y1 = Math.max(...ys) + 30;
  return (
    <svg className="tv-svg" viewBox={`${x0} ${y0} ${x1 - x0} ${y1 - y0}`} role="img" aria-label="Дерево вероятностей">
      {edges.map((e, i) => {
        const a = at[e.from], b = at[e.to];
        // ветка от края подписи до края подписи: ширина слова примерно 13 px на букву при шрифте 24
        const x1 = a.x + half(a.label), x2 = b.x - half(b.label), y = (a.y + b.y) / 2;
        return (
          <g key={i}>
            <line x1={x1} y1={a.y} x2={x2} y2={b.y} className="tv-line" style={{ strokeWidth: 2.5 }} />
            <text x={(x1 + x2) / 2} y={y + (b.y < a.y ? -14 : 30)} textAnchor="middle" className="tv-measure" style={{ fontSize: 24 }}>
              {text(e.probability)}
            </text>
          </g>
        );
      })}
      {nodes.map((n) => (
        <text key={n.id} x={n.x} y={n.y + 9} textAnchor="middle" className="tv-label" style={{ fontSize: 24 }}>{text(n.label, 10)}</text>
      ))}
    </svg>
  );
}

/** Треугольник по координатам точек: стороны, длины, углы, прямые углы, равные стороны, биссектриса, окружность. */
function Triangle({ spec }: { spec: Spec }) {
  const pts: Record<string, [number, number]> = {};
  for (const [name, v] of Object.entries(spec.points && typeof spec.points === "object" ? spec.points : {}).slice(0, 12)) {
    if (Array.isArray(v) && num(v[0]) && num(v[1])) pts[name.slice(0, 3)] = [v[0], v[1]];
  }
  const names = Object.keys(pts);
  if (names.length < 2) return null;
  const known = (n: unknown): n is string => typeof n === "string" && n in pts;
  const circle = spec.circle && Array.isArray(spec.circle.center) && num(spec.circle.center[0]) && num(spec.circle.center[1])
    && num(spec.circle.radius) ? { c: spec.circle.center as [number, number], r: Math.abs(spec.circle.radius) } : null;

  const xs = names.map((n) => pts[n][0]), ys = names.map((n) => pts[n][1]);
  if (circle) xs.push(circle.c[0] - circle.r, circle.c[0] + circle.r), ys.push(circle.c[1] - circle.r, circle.c[1] + circle.r);
  const W = 640, H = 420, PAD = 56;
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const k = Math.min((W - 2 * PAD) / Math.max(maxX - minX, 1e-6), (H - 2 * PAD) / Math.max(maxY - minY, 1e-6));
  const ox = (W - k * (maxX - minX)) / 2 - k * minX, oy = (H + k * (maxY - minY)) / 2 + k * minY;
  const P = (n: string): [number, number] => [ox + k * pts[n][0], oy - k * pts[n][1]];
  const cx = names.reduce((s, n) => s + P(n)[0], 0) / names.length, cy = names.reduce((s, n) => s + P(n)[1], 0) / names.length;
  const unit = (dx: number, dy: number) => { const l = Math.hypot(dx, dy) || 1; return [dx / l, dy / l]; };

  // соседи вершины по отрезкам: между ними рисуем дугу угла
  const pairs = (v: unknown): [string, string][] => (Array.isArray(v) ? v.slice(0, 20) : [])
    .filter((s): s is [string, string] => Array.isArray(s) && known(s[0]) && known(s[1]));
  const segments = pairs(spec.segments);
  const neighbours = (v: string) => segments.flatMap(([a, b]) => (a === v ? [b] : b === v ? [a] : []));
  const arc = (v: string, a: string, b: string, r: number) => {
    const [vx, vy] = P(v), [ux, uy] = unit(P(a)[0] - vx, P(a)[1] - vy), [wx, wy] = unit(P(b)[0] - vx, P(b)[1] - vy);
    const cross = ux * wy - uy * wx;
    return `M ${vx + ux * r} ${vy + uy * r} A ${r} ${r} 0 0 ${cross > 0 ? 1 : 0} ${vx + wx * r} ${vy + wy * r}`;
  };

  return (
    <svg className="tv-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={text(spec.description, 200) || "Чертёж треугольника"}>
      {circle && <circle cx={ox + k * circle.c[0]} cy={oy - k * circle.c[1]} r={circle.r * k} className="tv-line" style={{ strokeWidth: 2.5 }} />}
      {segments.map(([a, b], i) => <line key={i} x1={P(a)[0]} y1={P(a)[1]} x2={P(b)[0]} y2={P(b)[1]} className="tv-line" style={{ strokeWidth: 3 }} />)}

      {list(spec.right_angles).filter((r) => known(r.vertex) && known(r.from_) && known(r.to)).map((r, i) => {
        const [vx, vy] = P(r.vertex), [ux, uy] = unit(P(r.from_)[0] - vx, P(r.from_)[1] - vy), [wx, wy] = unit(P(r.to)[0] - vx, P(r.to)[1] - vy), s = 20;
        return <path key={i} d={`M ${vx + ux * s} ${vy + uy * s} L ${vx + (ux + wx) * s} ${vy + (uy + wy) * s} L ${vx + wx * s} ${vy + wy * s}`} className="tv-line" />;
      })}

      {list(spec.angles).filter((a) => known(a.vertex)).map((a, i) => {
        const [p, q] = neighbours(a.vertex);
        if (!p || !q) return null;
        const [vx, vy] = P(a.vertex), [ux, uy] = unit(P(p)[0] - vx + P(q)[0] - vx, P(p)[1] - vy + P(q)[1] - vy);
        const [px, py] = unit(P(p)[0] - vx, P(p)[1] - vy), [qx, qy] = unit(P(q)[0] - vx, P(q)[1] - vy);
        // тупой угол (больше 100°): внутри тесно, подпись снаружи, правее буквы вершины
        const obtuse = px * qx + py * qy < -0.17, d = obtuse ? -36 : 62, shift = obtuse ? 52 : 0;
        return (
          <g key={i}>
            <path d={arc(a.vertex, p, q, 30)} className="tv-line" />
            <text x={vx + ux * d + shift} y={vy + uy * d + 9} textAnchor="middle" className="tv-measure" style={{ fontSize: 24 }}>{text(a.label)}</text>
          </g>
        );
      })}

      {list(spec.bisectors).filter((b) => known(b.vertex) && known(b.from_) && known(b.via) && known(b.to)).map((b, i) => (
        <g key={i}><path d={arc(b.vertex, b.from_, b.via, 34)} className="tv-line" /><path d={arc(b.vertex, b.via, b.to, 40)} className="tv-line" /></g>
      ))}

      {pairs(spec.equal_sides).map(([a, b], i) => {
        const [ax, ay] = P(a), [bx, by] = P(b), [nx, ny] = unit(-(by - ay), bx - ax), mx = (ax + bx) / 2, my = (ay + by) / 2;
        return <line key={i} x1={mx - nx * 10} y1={my - ny * 10} x2={mx + nx * 10} y2={my + ny * 10} className="tv-line" style={{ strokeWidth: 3 }} />;
      })}

      {list(spec.measures).filter((m) => known(m.from_) && known(m.to)).map((m, i) => {
        const [ax, ay] = P(m.from_), [bx, by] = P(m.to), mx = (ax + bx) / 2, my = (ay + by) / 2;
        let [nx, ny] = unit(-(by - ay), bx - ax);
        if (nx * (mx - cx) + ny * (my - cy) < 0) [nx, ny] = [-nx, -ny];       // подпись снаружи фигуры
        return <text key={i} x={mx + nx * 26} y={my + ny * 26 + 9} textAnchor="middle" className="tv-measure" style={{ fontSize: 26 }}>{text(m.label)}</text>;
      })}

      {names.map((n) => {
        const [x, y] = P(n), [ux, uy] = unit(x - cx, y - cy);
        return (
          <g key={n}>
            <circle cx={x} cy={y} r="5" className="tv-point" />
            <text x={x + ux * 28} y={y + uy * 28 + 10} textAnchor="middle" className="tv-geo-label" style={{ fontSize: 28 }}>{n}</text>
          </g>
        );
      })}
    </svg>
  );
}
