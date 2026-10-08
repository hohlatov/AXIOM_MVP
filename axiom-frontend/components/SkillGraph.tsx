/** Иллюстративная карта навыков для лендинга: данные примерные, не ученика.
 * Ступени читаются по форме (пунктир → контур → заливка), а не только по цвету. */
const NODES = [
  { id: "Дроби", x: 50, y: 70, level: 4 },
  { id: "Степени", x: 50, y: 200, level: 3 },
  { id: "Выражения", x: 130, y: 135, level: 3 },
  { id: "Линейные", x: 210, y: 70, level: 3 },
  { id: "Квадр. ур.", x: 210, y: 200, level: 2 },
  { id: "Виета", x: 305, y: 135, level: 2, active: true },
  { id: "Системы", x: 300, y: 235, level: 1 },
  { id: "Неравенства", x: 300, y: 40, level: 0 },
];

const EDGES: [string, string, boolean?][] = [
  ["Дроби", "Выражения"],
  ["Степени", "Выражения"],
  ["Выражения", "Линейные"],
  ["Выражения", "Квадр. ур."],
  ["Линейные", "Неравенства"],
  ["Линейные", "Квадр. ур."],
  ["Квадр. ур.", "Системы"],
  ["Квадр. ур.", "Виета", true],
];

const LEVEL_LABEL = ["не начато", "знакомлюсь", "тренируюсь", "уверенно", "освоено"];

export function SkillGraph() {
  const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));
  const summary =
    "Пример графа тем по математике: " + NODES.map((n) => `${n.id} — ${LEVEL_LABEL[n.level]}`).join("; ") + ".";
  return (
    <svg viewBox="0 0 360 280" className="w-full" role="img" aria-label={summary}>
      <g aria-hidden="true">
        {EDGES.map(([a, b, on]) => (
          <line
            key={a + b}
            className={on ? "edge edge-on flow" : "edge"}
            x1={byId[a].x}
            y1={byId[a].y}
            x2={byId[b].x}
            y2={byId[b].y}
          />
        ))}
        {NODES.map((n) => (
          <g key={n.id}>
            {n.active && <circle className="n-ring pulse" cx={n.x} cy={n.y} r={14} />}
            <circle className={`n n-${n.level}`} cx={n.x} cy={n.y} r={14} />
            {n.level === 4 && (
              <path d={`M${n.x - 6} ${n.y}l4 4 8-8`} stroke="rgb(var(--on-signal))" strokeWidth="2.2" fill="none" strokeLinecap="round" />
            )}
            <text
              x={n.x}
              y={n.y + 30}
              textAnchor="middle"
              fontSize="14"
              fill={n.level === 0 ? "rgb(var(--muted))" : "rgb(var(--ink))"}
            >
              {n.id}
            </text>
          </g>
        ))}
      </g>
    </svg>
  );
}
