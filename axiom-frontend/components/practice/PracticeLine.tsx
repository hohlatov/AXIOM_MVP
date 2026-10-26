/**
 * Координатная прямая к карточке практики (№7). Её движок присылает деления со своими подписями: часть подписей
 * намеренно пустая, цену деления ученик находит сам. Поэтому рисуем ровно присланное, без автоподписей
 * (у NumberLine из components/oge они бы выдали ответ). Цвета — классы .tv-* из globals.css; размеры крупнее, чем у
 * рисунков ОГЭ: прямая на телефоне ужимается вдвое, а подписи должны читаться.
 */
type Spec = Record<string, any>;

export function PracticeLine({ spec }: { spec: Spec }) {
  const [lo, hi] = (spec.x_range ?? [0, 1]).map(Number);
  const span = Math.max(1e-9, hi - lo);
  const X = (x: number) => 45 + ((Number(x) - lo) / span) * 610;
  const ticks: Spec[] = Array.isArray(spec.ticks) ? spec.ticks : [];
  const points: Spec[] = Array.isArray(spec.points) ? spec.points : [];
  const shading: Spec[] = Array.isArray(spec.shading) ? spec.shading : [];
  return (
    <svg className="tv-svg" viewBox="0 0 700 130" role="img" aria-label={String(spec.description || "Координатная прямая")}>
      <line x1="30" y1="62" x2="670" y2="62" className="tv-line" style={{ strokeWidth: 3 }} />
      <path d="M670 62 l-14 -8 m14 8 l-14 8" className="tv-line" style={{ strokeWidth: 3 }} />
      {shading.map((s, i) => <line key={`s${i}`} x1={X(s.from)} y1="62" x2={X(s.to)} y2="62" className="tv-highlight" style={{ strokeWidth: 9 }} />)}
      {ticks.map((t, i) => (
        <g key={`t${i}`}>
          <line x1={X(t.x)} y1={t.label ? 48 : 52} x2={X(t.x)} y2={t.label ? 76 : 72} className={t.label ? "tv-line" : "tv-tick"} style={{ strokeWidth: 2.5 }} />
          {t.label ? <text x={X(t.x)} y="108" textAnchor="middle" className="tv-mark" style={{ fontSize: 26 }}>{String(t.label)}</text> : null}
        </g>
      ))}
      {points.map((p, i) => (
        <g key={`p${i}`}>
          <circle cx={X(p.x)} cy="62" r="9" className={p.filled === false ? "tv-open" : "tv-point"} />
          {p.label ? <text x={X(p.x)} y="34" textAnchor="middle" className="tv-point-label" style={{ fontSize: 28 }}>{String(p.label)}</text> : null}
        </g>
      ))}
    </svg>
  );
}
