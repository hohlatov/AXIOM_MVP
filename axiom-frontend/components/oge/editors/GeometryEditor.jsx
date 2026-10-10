"use client";
import { useEffect, useMemo, useRef, useState } from 'react';
import { Eraser, RotateCcw, Save, Pencil, MousePointer2, Equal, GitCompareArrows, CornerDownRight, Type, Maximize2, Minimize2, Circle as CircleIcon } from 'lucide-react';
import {
  addEqualLengthConstraint,
  addParallelConstraint,
  addPerpendicularConstraint,
  addRecognizedSegment,
  recognizeClosedShape,
  addRecognizedShape,
  createEmptyModel,
  detectTriangles,
  getAngleAtVertex,
  recognizeLine,
  recognizeSemanticGesture,
  renamePoint,
  serializeForAI,
  setAngleMeasure,
  setRightAngle,
  setSegmentLength,
  updatePoint,
  normalizeAngleName,
  angleNameAtVertex,
  equalAngleArcCompatible,
  addEqualAngleConstraint,
  deleteSegment,
  clearPointLabel,
  deleteCircle,
  connectExistingPoints,
  addPointOnNearestSegment,
  addPointOnNearestObject,
  addFreePoint,
  deletePoint,
  getAnglesAtVertex,
  setAngleMeasureForSegments,
  setRightAngleForSegments
  ,addCircle
  ,updateCircleRadius
} from './geometry/engine.mjs';
import { interpretInk, inkBounds } from './geometry/ink.mjs';

const W = 900;
const H = 580;
const GRID = 24;
const snapToGrid = (p) => ({x:Math.round(p.x/GRID)*GRID,y:Math.round(p.y/GRID)*GRID});

function connectedPointIds(model,startId){
  if(!startId||!model.points[startId])return [];
  const found=new Set([startId]),queue=[startId];
  while(queue.length){
    const current=queue.shift();
    for(const segment of Object.values(model.segments)){
      if(segment.from!==current&&segment.to!==current)continue;
      const other=segment.from===current?segment.to:segment.from;
      if(!found.has(other)){found.add(other);queue.push(other)}
    }
  }
  return [...found];
}

function svgPoint(svg, event) {
  const rect = svg.getBoundingClientRect();
  return {
    x: ((event.clientX - rect.left) / rect.width) * W,
    y: ((event.clientY - rect.top) / rect.height) * H
  };
}

function extendedLineEndpoints(a,b,width=W,height=H){
  const dx=b.x-a.x,dy=b.y-a.y;
  if(Math.abs(dx)<1e-8)return [{x:a.x,y:0},{x:a.x,y:height}];
  const candidates=[];
  const add=(t)=>{const x=a.x+dx*t,y=a.y+dy*t;if(x>=-1&&x<=width+1&&y>=-1&&y<=height+1)candidates.push({x,y})};
  add((0-a.x)/dx);add((width-a.x)/dx);
  if(Math.abs(dy)>1e-8){add((0-a.y)/dy);add((height-a.y)/dy)}
  const uniq=[];for(const q of candidates)if(!uniq.some(r=>Math.hypot(r.x-q.x,r.y-q.y)<1))uniq.push(q);
  return uniq.length>=2?[uniq[0],uniq[1]]:[a,b];
}

function segmentMidpoint(model, segment) {
  const a = model.points[segment.from];
  const b = model.points[segment.to];
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

function segmentUnitNormal(model, segment) {
  const a = model.points[segment.from];
  const b = model.points[segment.to];
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy) || 1;
  return { x: -dy / len, y: dx / len };
}

function EqualTicks({ model, segment, count = 1 }) {
  const m = segmentMidpoint(model, segment);
  const a = model.points[segment.from];
  const b = model.points[segment.to];
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len;
  const uy = dy / len;
  const n = segmentUnitNormal(model, segment);
  const spacing = 10;
  return Array.from({ length: count }, (_, i) => {
    const shift = (i - (count - 1) / 2) * spacing;
    const cx = m.x + ux * shift;
    const cy = m.y + uy * shift;
    return <line key={i} x1={cx - n.x * 8} y1={cy - n.y * 8} x2={cx + n.x * 8} y2={cy + n.y * 8} className="constraint-mark" />;
  });
}

function ParallelMark({ model, segment, count = 1 }) {
  const m = segmentMidpoint(model, segment);
  const a = model.points[segment.from];
  const b = model.points[segment.to];
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len;
  const uy = dy / len;
  const n = segmentUnitNormal(model, segment);
  return Array.from({ length: count }, (_, i) => {
    const along = (i - (count - 1) / 2) * 16;
    const cx = m.x + ux * along;
    const cy = m.y + uy * along;
    const s = 9;
    return (
      <path key={i}
        d={`M ${cx - ux * s - n.x * 6} ${cy - uy * s - n.y * 6} L ${cx} ${cy} L ${cx - ux * s + n.x * 6} ${cy - uy * s + n.y * 6}`}
        className="constraint-mark-fill" />
    );
  });
}

function sharedPoint(segmentA, segmentB) {
  return [segmentA.from, segmentA.to].find((id) => id === segmentB.from || id === segmentB.to) || null;
}

function RightAngleMarker({ model, vertexId, segmentIds, subtle = false }) {
  if (!vertexId || !segmentIds?.length) return null;
  const vertex = model.points[vertexId];
  const vectors = segmentIds.map((id) => {
    const s = model.segments[id];
    const otherId = s.from === vertexId ? s.to : s.from;
    const other = model.points[otherId];
    const dx = other.x - vertex.x;
    const dy = other.y - vertex.y;
    const len = Math.hypot(dx, dy) || 1;
    return { x: dx / len, y: dy / len };
  });
  if (vectors.length !== 2) return null;
  const size = 20;
  const p1 = { x: vertex.x + vectors[0].x * size, y: vertex.y + vectors[0].y * size };
  const p2 = { x: vertex.x + vectors[1].x * size, y: vertex.y + vectors[1].y * size };
  const corner = { x: p1.x + vectors[1].x * size, y: p1.y + vectors[1].y * size };
  return <path d={`M ${p1.x} ${p1.y} L ${corner.x} ${corner.y} L ${p2.x} ${p2.y}`} className={subtle ? 'right-angle subtle' : 'right-angle'} />;
}

function AngleArc({ model, angle }) {
  const v = model.points[angle.vertex];
  const p1 = model.points[angle.point1];
  const p2 = model.points[angle.point2];
  if (!v || !p1 || !p2) return null;
  const radius = 34;
  const a1 = Math.atan2(p1.y - v.y, p1.x - v.x);
  const a2 = Math.atan2(p2.y - v.y, p2.x - v.x);
  let delta = a2 - a1;
  while (delta <= -Math.PI) delta += Math.PI * 2;
  while (delta > Math.PI) delta -= Math.PI * 2;
  const start = { x: v.x + Math.cos(a1) * radius, y: v.y + Math.sin(a1) * radius };
  const end = { x: v.x + Math.cos(a1 + delta) * radius, y: v.y + Math.sin(a1 + delta) * radius };
  const sweep = delta > 0 ? 1 : 0;
  const mid = a1 + delta / 2;
  const label = { x: v.x + Math.cos(mid) * 53, y: v.y + Math.sin(mid) * 53 };
  return (
    <g>
      {!angle.rightAngle && <path d={`M ${start.x} ${start.y} A ${radius} ${radius} 0 0 ${sweep} ${end.x} ${end.y}`} className="angle-arc" />}
      {angle.measure && <text x={label.x} y={label.y} className="angle-label">{angle.measure}°</text>}
    </g>
  );
}


function angleByName(model, rawName) {
  const name = normalizeAngleName(rawName);
  for (const point of Object.values(model.points)) {
    const candidate = angleNameAtVertex(model, point.id);
    if (candidate === name) return getAngleAtVertex(model, point.id);
  }
  return null;
}

function EqualAngleMarks({ model, angleName, count = 1 }) {
  const angle = angleByName(model, angleName);
  if (!angle) return null;
  const v = model.points[angle.vertex];
  const p1 = model.points[angle.point1];
  const p2 = model.points[angle.point2];
  if (!v || !p1 || !p2) return null;

  const a1 = Math.atan2(p1.y - v.y, p1.x - v.x);
  const a2 = Math.atan2(p2.y - v.y, p2.x - v.x);
  let delta = a2 - a1;
  while (delta <= -Math.PI) delta += Math.PI * 2;
  while (delta > Math.PI) delta -= Math.PI * 2;
  const sweep = delta > 0 ? 1 : 0;

  return (
    <g className="equal-angle-marks">
      {Array.from({ length: Math.max(1, Math.min(3, count)) }, (_, i) => {
        const radius = 28 + i * 8;
        const start = { x: v.x + Math.cos(a1) * radius, y: v.y + Math.sin(a1) * radius };
        const end = { x: v.x + Math.cos(a1 + delta) * radius, y: v.y + Math.sin(a1 + delta) * radius };
        return <path key={i}
          d={`M ${start.x} ${start.y} A ${radius} ${radius} 0 0 ${sweep} ${end.x} ${end.y}`}
          className="equal-angle-arc" />;
      })}
    </g>
  );
}

export default function GeometryEditor({ value, onChange }) {
  const initialModel = value?.model || createEmptyModel(W, H);
  const [model, setModel] = useState(() => structuredClone(initialModel));
  const [pendingEqualAngle, setPendingEqualAngle] = useState(null);
  const [connectDraft, setConnectDraft] = useState(null);
  const [stroke, setStroke] = useState([]);
  const [inkStrokes, setInkStrokes] = useState([]);
  const [inkConfirmation, setInkConfirmation] = useState(null);
  const [mode, setMode] = useState('draw');
  const [expanded, setExpanded] = useState(false);
  const [selectedPoint, setSelectedPoint] = useState(null);
  const [selectedAngleSegments, setSelectedAngleSegments] = useState(null);
  const [selectedSegment, setSelectedSegment] = useState(null);
  const [selectedCircle, setSelectedCircle] = useState(null);
  const [dragPoint, setDragPoint] = useState(null);
  const [dragFigure, setDragFigure] = useState(null);
  const [circleDraft, setCircleDraft] = useState(null);
  const [relationDraft, setRelationDraft] = useState(null);
  const [pendingEqualMarks, setPendingEqualMarks] = useState({});
  const [pendingParallelMarks, setPendingParallelMarks] = useState({});
  const [pendingAngleArcVertex, setPendingAngleArcVertex] = useState(null);
  const [message, setMessage] = useState('Рисуйте сторону или целую замкнутую фигуру одним жестом: треугольник, квадрат, трапецию, ромб или окружность.');
  const [historyTick, setHistoryTick] = useState(0);
  const historyRef = useRef([structuredClone(initialModel)]);
  const redoRef = useRef([]);
  const applyingHistoryRef = useRef(false);
  const dragStartModelRef = useRef(null);
  const dragFigureRef = useRef(null);
  const svgRef = useRef(null);
  const angleInputRef = useRef(null);
  const drawingRef = useRef(false);
  const tickBurstRef = useRef({ segmentId: null, count: 0, timer: null });
  const parallelBurstRef = useRef({ segmentId: null, count: 0, timer: null });
  const inkTimerRef = useRef(null);
  const inkStrokesRef = useRef([]);
  const triangles = useMemo(() => detectTriangles(model), [model]);

  const modelKey = (m) => JSON.stringify(m);
  const recordModel = (m) => {
    const last = historyRef.current.at(-1);
    if (!last || modelKey(last) !== modelKey(m)) {
      historyRef.current.push(structuredClone(m));
      if (historyRef.current.length > 120) historyRef.current.shift();
      redoRef.current = [];
      setHistoryTick((x) => x + 1);
    }
  };
  const undoEditor = () => {
    if (historyRef.current.length <= 1) return;
    redoRef.current.push(historyRef.current.pop());
    const prev = historyRef.current.at(-1);
    applyingHistoryRef.current = true;
    setModel(structuredClone(prev));
    setSelectedPoint(null); setSelectedSegment(null); setSelectedAngleSegments(null);
    setHistoryTick((x) => x + 1);
  };
  const redoEditor = () => {
    if (!redoRef.current.length) return;
    const next = redoRef.current.pop();
    historyRef.current.push(structuredClone(next));
    applyingHistoryRef.current = true;
    setModel(structuredClone(next));
    setSelectedPoint(null); setSelectedSegment(null); setSelectedAngleSegments(null);
    setHistoryTick((x) => x + 1);
  };

  useEffect(() => {
    if (applyingHistoryRef.current) applyingHistoryRef.current = false;
    else if (!dragPoint) recordModel(model);
    onChange?.({ model, ai: serializeForAI(model) });
  }, [model]);

  const equalConstraints = model.constraints.filter((c) => c.type === 'equal_length');
  const parallelConstraints = model.constraints.filter((c) => c.type === 'parallel');
  const perpendicularConstraints = model.constraints.filter((c) => c.type === 'perpendicular');
  const equalAngleConstraints = model.constraints.filter((c) => c.type === 'equal_angle');

  useEffect(() => {
    if (pendingAngleArcVertex && angleInputRef.current) {
      angleInputRef.current.focus();
      angleInputRef.current.select?.();
    }
  }, [pendingAngleArcVertex]);

  function finalizeMarkBurst(kind, segmentId, count) {
    if (!segmentId || count < 1) return;
    const safeCount = Math.min(3, count);
    if (kind === 'equal') {
      setPendingEqualMarks((current) => {
        const first = current[safeCount];
        if (!first) {
          setMessage(`${safeCount === 1 ? 'Одна засечка' : `${safeCount} засечки`} сохранены. Нарисуйте такую же группу на второй равной стороне.`);
          return { ...current, [safeCount]: segmentId };
        }
        if (first === segmentId) return current;
        setModel((m) => addEqualLengthConstraint(m, first, segmentId, safeCount));
        setMessage(`Готово: стороны объединены группой из ${safeCount} ${safeCount === 1 ? 'засечки' : 'засечек'}.`);
        const next = { ...current };
        delete next[safeCount];
        return next;
      });
    } else {
      setPendingParallelMarks((current) => {
        const first = current[safeCount];
        if (!first) {
          setMessage(`${safeCount === 1 ? 'Стрелка' : `${safeCount} стрелки`} сохранена. Нарисуйте такую же группу на второй параллельной стороне.`);
          return { ...current, [safeCount]: segmentId };
        }
        if (first === segmentId) return current;
        setModel((m) => addParallelConstraint(m, first, segmentId, safeCount));
        setMessage(`Готово: стороны отмечены параллельными группой из ${safeCount} ${safeCount === 1 ? 'стрелки' : 'стрелок'}.`);
        const next = { ...current };
        delete next[safeCount];
        return next;
      });
    }
  }

  function queueMarkBurst(kind, segmentId) {
    const ref = kind === 'equal' ? tickBurstRef : parallelBurstRef;
    const current = ref.current;
    if (current.timer) clearTimeout(current.timer);
    if (current.segmentId && current.segmentId !== segmentId) {
      finalizeMarkBurst(kind, current.segmentId, current.count);
      current.segmentId = segmentId;
      current.count = 1;
    } else {
      current.segmentId = segmentId;
      current.count = Math.min(3, (current.count || 0) + 1);
    }
    current.timer = setTimeout(() => {
      finalizeMarkBurst(kind, current.segmentId, current.count);
      ref.current = { segmentId: null, count: 0, timer: null };
    }, 520);
    setMessage(kind === 'equal' ? 'Засечка распознана — можно быстро дорисовать вторую или третью.' : 'Стрелка параллельности распознана — можно быстро дорисовать вторую.');
  }

  function targetDescription(target) {
    if (!target) return 'объект';
    if (target.type === 'point') return `вершину ${model.points[target.id]?.label || ''}`;
    if (target.type === 'segment') {
      const s = model.segments[target.id];
      return s ? `сторону ${model.points[s.from]?.label || ''}${model.points[s.to]?.label || ''}` : 'сторону';
    }
    return `угол при вершине ${model.points[target.id]?.label || ''}`;
  }

  function applyInkValue(result, textOverride = null) {
    if (!result?.target) return;
    const text = String(textOverride ?? result.text ?? '').trim().toUpperCase();
    if (!text) return;
    if (result.role === 'point_label') {
      setModel((m) => renamePoint(m, result.target.id, text));
    } else if (result.role === 'segment_length') {
      setModel((m) => setSegmentLength(m, result.target.id, text));
    } else if (result.role === 'angle_measure') {
      setModel((m) => setAngleMeasure(m, result.target.id, text.replace('°', '')));
    }
    setMessage(`Рукописная подпись «${text}» добавлена на ${targetDescription(result.target)}.`);
    setInkConfirmation(null);
    setInkStrokes([]);
    inkStrokesRef.current = [];
  }

  function finalizeInk(strokesToRead) {
    if (!strokesToRead.length) return;
    const result = interpretInk(model, strokesToRead);
    const bounds = inkBounds(strokesToRead);
    if (!result) {
      setInkConfirmation({ text: '', target: null, role: null, confidence: 0, bounds });
      setMessage('Не удалось уверенно понять подпись. Можно повторить её или подтвердить вручную.');
      return;
    }
    const autoThreshold = result.role === 'point_label' ? 0.68 : 0.82;
    if (result.valid && result.confidence >= autoThreshold) {
      applyInkValue(result);
      return;
    }
    setInkConfirmation({ ...result, bounds });
    setMessage(`Похоже на «${result.text}» для ${targetDescription(result.target)}. Подтвердите, если распознано верно.`);
  }

  function queueInkStroke(newStroke) {
    if (inkTimerRef.current) clearTimeout(inkTimerRef.current);
    const next = [...inkStrokesRef.current, newStroke];
    inkStrokesRef.current = next;
    setInkStrokes(next);
    inkTimerRef.current = setTimeout(() => finalizeInk(inkStrokesRef.current), 720);
  }

  function pointerDown(event) {
    if (mode === 'move') {
      setMessage('Нажмите на сторону, вершину или окружность нужной фигуры и потяните её. Остальные фигуры останутся на месте.');
      return;
    }
    if(mode==='circle'){
      const center=snapToGrid(svgPoint(svgRef.current,event));
      event.currentTarget.setPointerCapture?.(event.pointerId);
      setCircleDraft({center,edge:center});
      setSelectedPoint(null);setSelectedSegment(null);setSelectedCircle(null);
      setMessage('Тяните от центра наружу, чтобы задать радиус окружности.');
      return;
    }
    if (mode === 'point_on_object') {
      if (event.target.dataset.pointId) return;
      setModel((m) => addPointOnNearestObject(m, svgPoint(svgRef.current,event)));
      setMessage('Точка добавлена и привязана к ближайшей стороне или окружности.');
      return;
    }
    if (mode === 'free_point') {
      if (event.target.dataset.pointId) return;
      setModel((m) => addFreePoint(m, svgPoint(svgRef.current,event)));
      setMessage('Свободная точка добавлена.');
      return;
    }
    if (mode !== 'ink' && (event.target.dataset.pointId || event.target.dataset.segmentId || event.target.dataset.circleId)) return;
    if (mode !== 'draw' && mode !== 'ink') return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    drawingRef.current = true;
    const p = svgPoint(svgRef.current, event);
    setStroke([p]);
    setSelectedPoint(null);
    setSelectedSegment(null);
  }

  function pointerMove(event) {
    if(circleDraft){setCircleDraft(current=>({...current,edge:svgPoint(svgRef.current,event)}));return}
    if (dragFigure&&dragFigureRef.current) {
      const now=svgPoint(svgRef.current,event),origin=dragFigureRef.current;
      const dx=Math.round((now.x-origin.start.x)/GRID)*GRID,dy=Math.round((now.y-origin.start.y)/GRID)*GRID;
      const next=structuredClone(origin.model);
      for(const id of origin.pointIds||[]){const p=next.points[id];if(!p)continue;p.x=Math.max(0,Math.min(W,snapToGrid({x:p.x+dx,y:p.y+dy}).x));p.y=Math.max(0,Math.min(H,snapToGrid({x:p.x+dx,y:p.y+dy}).y))}
      for(const id of origin.circleIds||[]){const c=next.circles?.[id];if(!c)continue;c.cx=Math.max(0,Math.min(W,c.cx+dx));c.cy=Math.max(0,Math.min(H,c.cy+dy));if(c.centerPointId&&next.points[c.centerPointId]){next.points[c.centerPointId].x=c.cx;next.points[c.centerPointId].y=c.cy}}
      setModel(next);return;
    }
    if (dragPoint) {
      setModel((current) => updatePoint(current, dragPoint, snapToGrid(svgPoint(svgRef.current, event))));
      return;
    }
    if (!drawingRef.current || (mode !== 'draw' && mode !== 'ink')) return;
    const p = svgPoint(svgRef.current, event);
    setStroke((current) => [...current, p]);
  }

  function pointerUp() {
    if(circleDraft){
      const radius=Math.hypot(circleDraft.edge.x-circleDraft.center.x,circleDraft.edge.y-circleDraft.center.y);
      setModel(current=>addCircle(current,circleDraft.center,Math.max(GRID,Math.round(radius/GRID)*GRID)));
      setCircleDraft(null);setMessage('Окружность создана. Нажмите на неё, чтобы изменить радиус, или выберите «Двигать фигуру».');return;
    }
    if (dragFigure) {
      setDragFigure(null);dragFigureRef.current=null;recordModel(model);return;
    }
    if (dragPoint) {
      setDragPoint(null);
      recordModel(model);
      dragStartModelRef.current = null;
      return;
    }
    if (!drawingRef.current) return;
    drawingRef.current = false;
    if (mode === 'ink') {
      if (stroke.length > 1) queueInkStroke(stroke);
      setStroke([]);
      return;
    }
    const closedShape = recognizeClosedShape(stroke);
    if (closedShape) {
      const aligned=closedShape.type==="circle"?{...closedShape,center:snapToGrid(closedShape.center)}:{...closedShape,vertices:closedShape.vertices.map(snapToGrid)};
      setModel((current) => addRecognizedShape(current, aligned));
      setPendingAngleArcVertex(null);
      const names={triangle:"треугольник",square:"квадрат",rhombus:"ромб",trapezoid:"трапеция",quadrilateral:"четырёхугольник"};
      setMessage(closedShape.type==="circle" ? "Окружность распознана и выровнена." : `${names[closedShape.shape]||"Фигура"} распознана: вершины и стороны созданы автоматически.`);
      setStroke([]);return;
    }

    const semantic = recognizeSemanticGesture(model, stroke);
    if (semantic?.type === 'equal_tick') {
      queueMarkBurst('equal', semantic.segmentId);
      setStroke([]);
      return;
    }
    if (semantic?.type === 'parallel_arrow') {
      queueMarkBurst('parallel', semantic.segmentId);
      setStroke([]);
      return;
    }
    if (semantic?.type === 'angle_arc') {
      const angleName = angleNameAtVertex(model, semantic.pointId);
      setSelectedPoint(semantic.pointId);
      setSelectedSegment(null);
      setPendingAngleArcVertex(semantic.pointId);

      if (
        pendingEqualAngle &&
        pendingEqualAngle.angleName !== angleName &&
        equalAngleArcCompatible(pendingEqualAngle.signature, semantic)
      ) {
        setModel((current) => addEqualAngleConstraint(
          current,
          [pendingEqualAngle.angleName, angleName],
          1
        ));
        setMessage(`Готово: углы ∠${pendingEqualAngle.angleName} и ∠${angleName} отмечены равными одинаковыми дугами.`);
        setPendingEqualAngle(null);
        setPendingAngleArcVertex(null);
      } else if (pendingEqualAngle && pendingEqualAngle.angleName !== angleName) {
        setMessage(`Вторая дуга у ∠${angleName} заметно отличается от первой. Равенство не добавлено — повторите одинаковые дуги.`);
        setPendingEqualAngle(null);
      } else {
        setPendingEqualAngle({
          angleName,
          signature: {
            meanRadius: semantic.meanRadius,
            angularTravel: semantic.angularTravel
          }
        });
        setMessage(`Дуга распознана у ∠${angleName}. Нарисуйте похожую дугу у второго равного угла или введите размер угла справа.`);
      }

      setStroke([]);
      return;
    }
    if (semantic?.type === 'right_angle_box') {
      setModel((current) => setRightAngle(current, semantic.pointId, true));
      setPendingAngleArcVertex(null);
      setMessage(`Квадратик распознан: угол при вершине ${model.points[semantic.pointId]?.label || ''} отмечен как прямой.`);
      setStroke([]);
      return;
    }

    const recognized = recognizeLine(stroke);
    if (recognized) {
      setModel((current) => addRecognizedSegment(current, {...recognized,start:snapToGrid(recognized.start),end:snapToGrid(recognized.end)}));
      setPendingAngleArcVertex(null);
      setMessage('Штрих выровнен. Начните следующую сторону рядом с вершиной — она прилипнет автоматически.');
    } else if (stroke.length > 2) {
      setMessage('Жест не распознан. Для стороны проведите длинную линию; для равенства — короткую поперечную засечку; для прямого угла — маленький квадратик у вершины.');
    }
    setStroke([]);
  }

  function choosePoint(event, id) {
    event.stopPropagation();
    if(mode==='move'){startFigureDrag(event,{type:'point',id});return}
    if (mode === 'erase') {
      setModel((m)=>deletePoint(m,id));
      setSelectedPoint(null);
      setSelectedAngleSegments(null);
      setMessage('Точка удалена вместе с линиями, которые к ней были привязаны.');
      return;
    }
    if (mode === 'connect') {
      if (!connectDraft) {
        setConnectDraft(id);setSelectedPoint(id);setMessage('Первая точка выбрана. Нажмите вторую точку — AXIOM соединит их отрезком.');
      } else if (connectDraft !== id) {
        setModel((m)=>connectExistingPoints(m,connectDraft,id));
        setConnectDraft(null);setSelectedPoint(id);setMessage('Точки соединены отрезком.');
      }
      return;
    }
    setSelectedPoint(id);
    setSelectedAngleSegments(null);
    setSelectedSegment(null);
    setSelectedCircle(null);
    setRelationDraft(null);
    if (mode === 'select' || mode === 'draw') {
      dragStartModelRef.current = structuredClone(model);
      setDragPoint(id);
      svgRef.current?.setPointerCapture?.(event.pointerId);
      setMessage(`Перемещайте вершину ${model.points[id]?.label || ''}. При отпускании она останется точно на пересечении линий сетки.`);
    }
  }

  function startFigureDrag(event,target){
    event.stopPropagation();
    const start=svgPoint(svgRef.current,event);
    let pointIds=[],circleIds=[];
    if(target.type==='circle'){
      circleIds=[target.id];
      const circle=model.circles?.[target.id];
      pointIds=Object.values(model.points).filter(point=>point.id===circle?.centerPointId||point.onCircle===target.id).map(point=>point.id);
    }else{
      const startPoint=target.type==='segment'?model.segments[target.id]?.from:target.id;
      pointIds=connectedPointIds(model,startPoint);
      circleIds=Object.values(model.circles||{}).filter(circle=>pointIds.includes(circle.centerPointId)).map(circle=>circle.id);
    }
    dragFigureRef.current={start,model:structuredClone(model),pointIds,circleIds};
    setDragFigure(start);svgRef.current?.setPointerCapture?.(event.pointerId);
    setMessage('Перемещается только выбранная фигура. После отпускания её вершины привяжутся к сетке.');
  }

  function applyRelation(type, first, second) {
    const fn = type === 'equal_length' ? addEqualLengthConstraint : type === 'parallel' ? addParallelConstraint : addPerpendicularConstraint;
    setModel((m) => fn(m, first, second));
    const names = { equal_length: 'равными', parallel: 'параллельными', perpendicular: 'перпендикулярными' };
    setMessage(`Стороны отмечены ${names[type]}. Это математическое свойство сохранено отдельно от формы рисунка.`);
    setRelationDraft(null);
  }

  function chooseSegment(event, id) {
    event.stopPropagation();
    if(mode==='move'){startFigureDrag(event,{type:'segment',id});return}
    if (mode === 'erase') {
      setModel((m)=>deleteSegment(m,id));
      setSelectedSegment(null);
      setMessage('Удалена только выбранная линия. Вершины и их подписи сохранены.');
      return;
    }
    if (relationDraft && relationDraft.first !== id) {
      applyRelation(relationDraft.type, relationDraft.first, id);
      setSelectedSegment(id);
      setSelectedPoint(null);
      return;
    }
    setSelectedSegment(id);
    setSelectedPoint(null);
    setSelectedCircle(null);
  }

  function startRelation(type) {
    if (!selectedSegment) return;
    setRelationDraft({ type, first: selectedSegment });
    const labels = { equal_length: 'равной', parallel: 'параллельной', perpendicular: 'перпендикулярной' };
    setMessage(`Теперь нажмите вторую сторону, которую нужно отметить ${labels[type]}.`);
  }

  const selectedPointData = selectedPoint ? model.points[selectedPoint] : null;
  const selectedSegmentData = selectedSegment ? model.segments[selectedSegment] : null;
  const selectedCircleData = selectedCircle ? model.circles?.[selectedCircle] : null;
  const angleOptions = selectedPoint ? getAnglesAtVertex(model, selectedPoint) : [];
  const samePair = (a,b) => [...(a||[])].sort().join('|') === [...(b||[])].sort().join('|');
  const selectedAngle = angleOptions.find(a=>samePair(a.segmentIds,selectedAngleSegments)) || (angleOptions.length===1 ? angleOptions[0] : null);
  const storedAngle = selectedAngle ? Object.values(model.angles||{}).find(a=>a.vertex===selectedPoint&&samePair(a.segmentIds,selectedAngle.segmentIds)) : null;
  const pointName = (id) => model.points[id]?.label || id;

  return (
    <div className={`geometry-shell ${expanded?'expandedGeometry':''}`}>
      <header className="geometry-header">
        <div>
          <div className="eyebrow">AXIOM Geometry · semantic prototype</div>
          <h1>Постройте чертёж на клетчатом поле</h1>
          <p>{message}</p>
        </div>
        <div className="status-pill">△ {triangles.length} · ◯ {Object.keys(model.circles || {}).length} · ● {Object.values(model.points).filter(p=>!p.hidden).length} · ╱ {Object.keys(model.segments).length} · ƒ {model.constraints.length}</div>
      </header>

      <div className="toolbar">
        <button className={mode === 'draw' ? 'active' : ''} onClick={() => { setMode('draw'); setRelationDraft(null); }}><Pencil size={17}/> Рисовать</button>
        <button className={mode === 'circle' ? 'active' : ''} onClick={() => { setMode('circle'); setRelationDraft(null); setMessage('Нажмите в точке центра и потяните наружу, чтобы нарисовать окружность нужного размера.'); }}><CircleIcon size={17}/> Окружность</button>
        <button className={mode === 'select' ? 'active' : ''} onClick={() => { setMode('select'); setRelationDraft(null); }}><MousePointer2 size={17}/> Править</button>
        <button className={mode === 'move' ? 'active' : ''} onClick={() => { setMode('move'); setRelationDraft(null); setMessage('Потяните за нужную фигуру. Другие несвязанные фигуры останутся на месте.'); }}><MousePointer2 size={17}/> Двигать фигуру</button>
        <button className={mode === 'ink' ? 'active' : ''} onClick={() => { setMode('ink'); setRelationDraft(null); setMessage('Пишите A–F у вершины или число рядом со стороной/углом. Несколько быстрых штрихов объединятся в одну подпись.'); }}><Type size={17}/> Подписи</button>
        <button className={mode === 'connect' ? 'active' : ''} onClick={() => { setMode('connect'); setConnectDraft(null); setRelationDraft(null); setMessage('Выберите две существующие точки — они будут соединены новым отрезком.'); }}>╱ Соединить точки</button>
        <button className={mode === 'point_on_object' ? 'active' : ''} onClick={() => { setMode('point_on_object'); setRelationDraft(null); setMessage('Кликните рядом со стороной или окружностью — точка привяжется к объекту.'); }}>● Точка на объекте</button>
        <button className={mode === 'free_point' ? 'active' : ''} onClick={() => { setMode('free_point'); setRelationDraft(null); setMessage('Кликните в любом свободном месте — точка не будет привязана к фигуре.'); }}>● Свободная точка</button>
        <button className={mode === 'erase' ? 'active' : ''} onClick={() => { setMode('erase'); setRelationDraft(null); setConnectDraft(null); setMessage('Ластик: клик по линии удаляет линию; клик по точке удаляет саму точку и связанные с ней линии.'); }}><Eraser size={17}/> Ластик</button>
        {relationDraft && <div className="relation-banner">Выберите вторую сторону · Esc — отменить</div>}
        <span className="toolbar-spacer" />
        <button onClick={()=>setExpanded(value=>!value)}>{expanded?<Minimize2 size={17}/>:<Maximize2 size={17}/>} {expanded?'Свернуть':'Развернуть поле'}</button>
        <div className="historyActions"><button disabled={historyRef.current.length <= 1} onClick={() => { undoEditor(); setRelationDraft(null); }}><RotateCcw size={17}/> Отменить</button><button disabled={!redoRef.current.length} onClick={() => { redoEditor(); setRelationDraft(null); }}>↷ Вернуть</button></div>
        <button onClick={() => { setModel(createEmptyModel(W, H)); setStroke([]); setRelationDraft(null); setPendingEqualMarks({}); setPendingParallelMarks({}); setPendingAngleArcVertex(null); setPendingEqualAngle(null); setSelectedCircle(null); setCircleDraft(null); setInkStrokes([]); inkStrokesRef.current = []; setInkConfirmation(null); }}><Eraser size={17}/> Очистить всё</button>
        <button onClick={() => navigator.clipboard?.writeText(JSON.stringify(serializeForAI(model), null, 2))}><Save size={17}/> JSON</button>
      </div>

      <div className="workspace">
        <div className="canvas-card">
          <svg
            ref={svgRef}
            className={`geometry-canvas ${mode}`}
            viewBox={`0 0 ${W} ${H}`}
            onPointerDown={pointerDown}
            onPointerMove={pointerMove}
            onPointerUp={pointerUp}
            onPointerCancel={pointerUp}
            onKeyDown={(e) => e.key === 'Escape' && setRelationDraft(null)}
            tabIndex={0}
          >
            <defs>
              <pattern id="square-grid" width={GRID} height={GRID} patternUnits="userSpaceOnUse">
                <path d={`M ${GRID} 0 L 0 0 0 ${GRID}`} className="grid-line" />
              </pattern>
            </defs>
            <rect width={W} height={H} fill="url(#square-grid)" />

            {Object.values(model.circles || {}).map((c) => (
              <circle key={c.id} data-circle-id={c.id} cx={c.cx} cy={c.cy} r={c.r} className={selectedCircle===c.id?'semantic-circle selected':'semantic-circle'}
                onPointerDown={(e)=>{e.stopPropagation();if(mode==="move"){setSelectedCircle(c.id);setSelectedPoint(null);setSelectedSegment(null);startFigureDrag(e,{type:'circle',id:c.id});return}if(mode==="erase"){setModel(m=>deleteCircle(m,c.id));setSelectedCircle(null);setMessage("Окружность удалена.");return}if(mode==="point_on_object"){setModel(m=>addPointOnNearestObject(m,svgPoint(svgRef.current,e),40));setMessage("Точка поставлена точно на окружность.");return}setSelectedCircle(c.id);setSelectedPoint(null);setSelectedSegment(null);setMessage('Окружность выбрана. Радиус можно изменить в панели свойств.');}} />
            ))}
            {circleDraft&&<circle cx={circleDraft.center.x} cy={circleDraft.center.y} r={Math.hypot(circleDraft.edge.x-circleDraft.center.x,circleDraft.edge.y-circleDraft.center.y)} className="circle-preview"/>}

            {Object.values(model.segments).map((s) => {
              const a = model.points[s.from];
              const b = model.points[s.to];
              const mx = (a.x + b.x) / 2;
              const my = (a.y + b.y) / 2;
              const waiting = relationDraft?.first === s.id;
              return (
                <g key={s.id}>
                  {(()=>{const [ra,rb]=s.lineType==="line"?extendedLineEndpoints(a,b):[a,b];return <line data-segment-id={s.id} x1={ra.x} y1={ra.y} x2={rb.x} y2={rb.y}
                    className={selectedSegment === s.id || waiting ? 'segment selected' : 'segment'}
                    onPointerDown={(e) => chooseSegment(e, s.id)} />})()}
                  {s.lengthLabel && <text x={mx} y={my - 14} className="measure-label">{s.lengthLabel}</text>}
                </g>
              );
            })}

            {equalConstraints.flatMap((c, groupIndex) => c.objects.map((id) => (
              model.segments[id] ? <EqualTicks key={`${c.id}-${id}`} model={model} segment={model.segments[id]} count={c.markCount || ((groupIndex % 3) + 1)} /> : null
            )))}
            {Object.entries(pendingEqualMarks).map(([count, segmentId]) => model.segments[segmentId] ? (
              <EqualTicks key={`pending-equal-${count}-${segmentId}`} model={model} segment={model.segments[segmentId]} count={Number(count)} />
            ) : null)}
            {parallelConstraints.flatMap((c, groupIndex) => c.objects.map((id) => (
              model.segments[id] ? <ParallelMark key={`${c.id}-${id}`} model={model} segment={model.segments[id]} count={c.markCount || ((groupIndex % 2) + 1)} /> : null
            )))}
            {Object.entries(pendingParallelMarks).map(([count, segmentId]) => model.segments[segmentId] ? (
              <ParallelMark key={`pending-parallel-${count}-${segmentId}`} model={model} segment={model.segments[segmentId]} count={Number(count)} />
            ) : null)}
            {perpendicularConstraints.map((c) => {
              const s1 = model.segments[c.objects[0]];
              const s2 = model.segments[c.objects[1]];
              const vertexId = s1 && s2 ? sharedPoint(s1, s2) : null;
              return vertexId ? <RightAngleMarker key={c.id} model={model} vertexId={vertexId} segmentIds={c.objects} subtle /> : null;
            })}

            {equalAngleConstraints.flatMap((c, groupIndex) =>
              (c.objects || []).map((angleName) => (
                <EqualAngleMarks
                  key={`${c.id}-${angleName}`}
                  model={model}
                  angleName={angleName}
                  count={c.markCount || ((groupIndex % 3) + 1)}
                />
              ))
            )}
            {pendingEqualAngle && (
              <EqualAngleMarks
                model={model}
                angleName={pendingEqualAngle.angleName}
                count={1}
              />
            )}

            {Object.values(model.angles || {}).map((angle) => (
              <g key={angle.id}>
                <AngleArc model={model} angle={angle} />
                {angle.rightAngle && <RightAngleMarker model={model} vertexId={angle.vertex} segmentIds={angle.segmentIds} />}
              </g>
            ))}
            {pendingAngleArcVertex && !model.angles?.[`angle_${pendingAngleArcVertex}`] && getAngleAtVertex(model, pendingAngleArcVertex) && (
              <AngleArc model={model} angle={{ id: 'pending-angle', ...getAngleAtVertex(model, pendingAngleArcVertex) }} />
            )}

            {inkStrokes.map((ink, i) => <polyline key={`ink-${i}`} points={ink.map((p) => `${p.x},${p.y}`).join(' ')} className="ink-stroke" />)}
            {stroke.length > 1 && <polyline points={stroke.map((p) => `${p.x},${p.y}`).join(' ')} className={mode === 'ink' ? 'ink-stroke live' : 'raw-stroke'} />}

            {Object.values(model.points).filter(p=>!p.hidden).map((p) => (
              <g key={p.id} data-point-id={p.id} onPointerDown={(e) => choosePoint(e, p.id)}>
                <circle data-point-id={p.id} cx={p.x} cy={p.y} r="14" className="point-hit" />
                <circle data-point-id={p.id} cx={p.x} cy={p.y} r="5" className={selectedPoint === p.id ? 'point selected' : 'point'} />
                {p.label&&<text data-point-id={p.id} x={p.x + 12} y={p.y - 12} className="point-label">{p.label}</text>}
              </g>
            ))}
          </svg>
          <div className="canvas-hint"><b>Вершины можно исправлять сразу:</b> потяните точку — она привяжется к сетке. Инструмент «Окружность» задаёт центр и радиус, а «Двигать фигуру» переносит только выбранный объект.</div>
        </div>

        <aside className="properties">
          <h2>Свойства</h2>
          {inkConfirmation && (
            <div className="ink-confirmation">
              <div className="json-title">Распознавание подписи</div>
              <strong>{inkConfirmation.target ? targetDescription(inkConfirmation.target) : 'Объект не определён'}</strong>
              <div className="ink-confidence">Уверенность: {Math.round((inkConfirmation.confidence || 0) * 100)}%</div>
              <input autoFocus defaultValue={inkConfirmation.text || ''} placeholder="Введите подпись"
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && inkConfirmation.target) applyInkValue(inkConfirmation, e.currentTarget.value);
                  if (e.key === 'Escape') { setInkConfirmation(null); setInkStrokes([]); inkStrokesRef.current=[]; }
                }} />
              <div className="ink-confirm-actions">
                <button disabled={!inkConfirmation.target} onClick={(e) => {
                  const input = e.currentTarget.parentElement.parentElement.querySelector('input');
                  applyInkValue(inkConfirmation, input?.value || inkConfirmation.text);
                }}>Применить</button>
                <button className="secondary" onClick={() => { setInkConfirmation(null); setInkStrokes([]); inkStrokesRef.current=[]; }}>Повторить</button>
              </div>
            </div>
          )}
          {!selectedPointData && !selectedSegmentData && !selectedCircleData && (
            <div className="empty-properties">
              <strong>Выберите объект</strong>
              <span>Нажмите на вершину, сторону или окружность. Названия вершин ученик вводит самостоятельно.</span>
            </div>
          )}

          {selectedPointData && (
            <>
              <div className="property-group">
                <label>Вершина</label>
                <input value={selectedPointData.label} maxLength={3}
                  onChange={(e) => setModel((m) => renamePoint(m, selectedPoint, e.target.value))} />
                <p>В режиме «Править» перетащите точку — связанные стороны останутся соединёнными.</p>
              </div>

              {angleOptions.length>1 && (
                <div className="property-group">
                  <label>Выберите угол с вершиной {pointName(selectedPoint)}</label>
                  <div className="angle-choice-grid">
                    {angleOptions.map((a,i)=>{
                      const name=`∠${pointName(a.point1)}${pointName(a.vertex)}${pointName(a.point2)}`;
                      return <button key={a.segmentIds.join('-')} className={selectedAngle&&samePair(selectedAngle.segmentIds,a.segmentIds)?'property-action active':'property-action'} onClick={()=>setSelectedAngleSegments(a.segmentIds)}>{name}</button>
                    })}
                  </div>
                </div>
              )}

              {selectedAngle && (
                <div className="property-group">
                  <label>Угол ∠{pointName(selectedAngle.point1)}{pointName(selectedPoint)}{pointName(selectedAngle.point2)}</label>
                  <span className="input-caption">Размер угла</span>
                  <div className="inline-input">
                    <input ref={pendingAngleArcVertex === selectedPoint ? angleInputRef : null} placeholder="например 60" value={storedAngle?.measure || ''}
                      onChange={(e) => {
                        const value = e.target.value.replace('°', '');
                        setModel((m) => setAngleMeasureForSegments(m, selectedPoint, selectedAngle.segmentIds, value));
                        if (value.trim()) {
                          setPendingAngleArcVertex(null);
                          setPendingEqualAngle(null);
                        }
                      }} />
                    <span>°</span>
                  </div>
                  <button className={storedAngle?.rightAngle ? 'property-action active' : 'property-action'}
                    onClick={() => setModel((m) => setRightAngleForSegments(m, selectedPoint, selectedAngle.segmentIds, !storedAngle?.rightAngle))}>
                    <CornerDownRight size={17}/> Прямой угол
                  </button>
                  <p>AXIOM не делает угол прямым только потому, что он так выглядит. Это свойство появляется лишь после вашего действия.</p>
                </div>
              )}
            </>
          )}

          {selectedSegmentData && (
            <div className="property-group">
              <label>Сторона {pointName(selectedSegmentData.from)}{pointName(selectedSegmentData.to)}</label>
              <span className="input-caption">Подпись длины</span>
              <input placeholder="например 7 или √13" value={selectedSegmentData.lengthLabel || ''}
                onChange={(e) => setModel((m) => setSegmentLength(m, selectedSegment, e.target.value))} />
              <div className="relation-actions">
                <button className="property-action" onClick={() => startRelation('equal_length')}><Equal size={17}/> Равная сторона</button>
                <button className="property-action" onClick={() => startRelation('parallel')}><GitCompareArrows size={17}/> Параллельна ∥</button>
              </div>
              <p>Нажмите свойство, затем вторую сторону на рисунке. AXIOM добавит стандартное геометрическое обозначение.</p>
            </div>
          )}

          {selectedCircleData && (
            <div className="property-group">
              <label>Окружность</label>
              <span className="input-caption">Радиус на поле</span>
              <div className="circleRadiusControl">
                <input type="range" min="24" max="300" step="12" value={Math.round(selectedCircleData.r)} onChange={e=>setModel(m=>updateCircleRadius(m,selectedCircle,Number(e.target.value)))}/>
                <input type="number" min="12" max="360" value={Math.round(selectedCircleData.r)} onChange={e=>setModel(m=>updateCircleRadius(m,selectedCircle,Number(e.target.value)))}/>
              </div>
              <p>Размер меняется относительно клеток. Для переноса выберите «Двигать фигуру» и потяните окружность.</p>
            </div>
          )}


          <div className="facts-panel">
            <div className="json-title">Математические факты</div>
            {model.constraints.length === 0 && Object.keys(model.angles || {}).length === 0 ? (
              <span className="muted">Пока нет явно указанных свойств.</span>
            ) : (
              <div className="fact-list">
                {model.constraints.map((c) => <div key={c.id} className="fact-chip">
                  {c.type === 'equal_length' ? '= стороны' :
                   c.type === 'parallel' ? '∥ стороны' :
                   c.type === 'perpendicular' ? '⊥ стороны' :
                   c.type === 'equal_angle' ? '= углы' : c.type}
                </div>)}
                {Object.values(model.angles || {}).map((a) => <div key={a.id} className="fact-chip">∠ {a.measure ? `${a.measure}°` : ''}{a.rightAngle ? ' прямой' : ''}</div>)}
              </div>
            )}
          </div>

        </aside>
      </div>
    </div>
  );
}
