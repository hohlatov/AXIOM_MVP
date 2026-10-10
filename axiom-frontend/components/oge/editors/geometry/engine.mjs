export const DEFAULT_SNAP_RADIUS = 20;
export const DEFAULT_LINE_ERROR_RATIO = 0.055;
export const MIN_STROKE_LENGTH = 24;
export const TICK_MIN_LENGTH = 8;
export const TICK_MAX_LENGTH = 54;
export const TICK_MAX_DISTANCE = 13;
export const RIGHT_ANGLE_MAX_SIZE = 62;
export const ANGLE_ARC_MIN_RADIUS = 16;
export const ANGLE_ARC_MAX_RADIUS = 76;
export const PARALLEL_ARROW_MAX_DISTANCE = 17;

export function distance(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function pointToSegmentDistance(p, a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  if (len2 === 0) return distance(p, a);
  let t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2;
  t = Math.max(0, Math.min(1, t));
  return distance(p, { x: a.x + t * dx, y: a.y + t * dy });
}

export function recognizeLine(points, maxErrorRatio = DEFAULT_LINE_ERROR_RATIO) {
  if (!points || points.length < 2) return null;
  const start = points[0];
  const end = points[points.length - 1];
  const length = distance(start, end);
  if (length < MIN_STROKE_LENGTH) return null;

  const meanError = points.reduce((sum, p) => sum + pointToSegmentDistance(p, start, end), 0) / points.length;
  const errorRatio = meanError / length;
  if (errorRatio > maxErrorRatio) return null;

  return { type: 'segment', start: { ...start }, end: { ...end }, confidence: Math.max(0, 1 - errorRatio / maxErrorRatio) };
}



function polylineLength(points) {
  if (!points || points.length < 2) return 0;
  let total = 0;
  for (let i = 1; i < points.length; i += 1) total += distance(points[i - 1], points[i]);
  return total;
}

function segmentProjectionRatio(p, a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  if (!len2) return 0;
  return ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2;
}

export function recognizeTickGesture(model, points) {
  if (!points || points.length < 2 || Object.keys(model.segments).length === 0) return null;
  const start = points[0];
  const end = points[points.length - 1];
  const strokeLength = distance(start, end);
  if (strokeLength < TICK_MIN_LENGTH || strokeLength > TICK_MAX_LENGTH) return null;

  const meanError = points.reduce((sum, p) => sum + pointToSegmentDistance(p, start, end), 0) / points.length;
  if (meanError / strokeLength > 0.16) return null;

  const midpoint = { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 };
  const sux = (end.x - start.x) / strokeLength;
  const suy = (end.y - start.y) / strokeLength;
  let best = null;

  for (const segment of Object.values(model.segments)) {
    const a = model.points[segment.from];
    const b = model.points[segment.to];
    const segLength = distance(a, b);
    if (segLength < 1) continue;
    const d = pointToSegmentDistance(midpoint, a, b);
    const t = segmentProjectionRatio(midpoint, a, b);
    if (d > TICK_MAX_DISTANCE || t < 0.12 || t > 0.88) continue;
    const ux = (b.x - a.x) / segLength;
    const uy = (b.y - a.y) / segLength;
    const parallelness = Math.abs(sux * ux + suy * uy);
    if (parallelness > 0.62) continue; // should cross the side, not run along it
    const score = d + parallelness * 14;
    if (!best || score < best.score) best = { type: 'equal_tick', segmentId: segment.id, midpoint, score, confidence: Math.max(0, 1 - score / 25) };
  }
  return best;
}

export function recognizeRightAngleGesture(model, points) {
  if (!points || points.length < 6) return null;
  const pathLength = polylineLength(points);
  if (pathLength < 28 || pathLength > 190) return null;
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const width = Math.max(...xs) - Math.min(...xs);
  const height = Math.max(...ys) - Math.min(...ys);
  if (width < 8 || height < 8 || width > RIGHT_ANGLE_MAX_SIZE || height > RIGHT_ANGLE_MAX_SIZE) return null;
  const aspect = width / height;
  if (aspect < 0.42 || aspect > 2.4) return null;

  const closure = distance(points[0], points[points.length - 1]);
  if (closure > Math.max(18, Math.min(width, height) * 0.8)) return null;

  let best = null;
  for (const point of Object.values(model.points)) {
    if (incidentSegments(model, point.id).length !== 2) continue;
    const nearStroke = Math.min(...points.map((p) => distance(p, point)));
    if (nearStroke > 25) continue;
    if (!best || nearStroke < best.distance) best = { type: 'right_angle_box', pointId: point.id, distance: nearStroke, confidence: Math.max(0, 1 - nearStroke / 25) };
  }
  return best;
}



function normalizeAngle(value) {
  let a = value;
  while (a <= -Math.PI) a += Math.PI * 2;
  while (a > Math.PI) a -= Math.PI * 2;
  return a;
}

function absoluteAngleDifference(a, b) {
  return Math.abs(normalizeAngle(a - b));
}

function rayAngle(model, vertexId, segment) {
  const vertex = model.points[vertexId];
  const otherId = segment.from === vertexId ? segment.to : segment.from;
  const other = model.points[otherId];
  return Math.atan2(other.y - vertex.y, other.x - vertex.x);
}

export function recognizeAngleArcGesture(model, points) {
  if (!points || points.length < 5) return null;
  const pathLength = polylineLength(points);
  if (pathLength < 18 || pathLength > 190) return null;
  if (distance(points[0], points[points.length - 1]) < 8) return null; // not a closed mark

  let best = null;
  for (const vertex of Object.values(model.points)) {
    const incident = incidentSegments(model, vertex.id);
    if (incident.length !== 2) continue;

    const radii = points.map((p) => distance(p, vertex));
    const meanRadius = radii.reduce((a, b) => a + b, 0) / radii.length;
    if (meanRadius < ANGLE_ARC_MIN_RADIUS || meanRadius > ANGLE_ARC_MAX_RADIUS) continue;
    const meanRadialError = radii.reduce((sum, r) => sum + Math.abs(r - meanRadius), 0) / radii.length;
    const radialRatio = meanRadialError / meanRadius;
    if (radialRatio > 0.20) continue;

    const strokeAngles = points.map((p) => Math.atan2(p.y - vertex.y, p.x - vertex.x));
    let travel = 0;
    for (let i = 1; i < strokeAngles.length; i += 1) travel += Math.abs(normalizeAngle(strokeAngles[i] - strokeAngles[i - 1]));
    if (travel < 0.30 || travel > 3.0) continue;

    const rayAngles = incident.map((s) => rayAngle(model, vertex.id, s));
    const startAngle = strokeAngles[0];
    const endAngle = strokeAngles[strokeAngles.length - 1];
    const direct = absoluteAngleDifference(startAngle, rayAngles[0]) + absoluteAngleDifference(endAngle, rayAngles[1]);
    const swapped = absoluteAngleDifference(startAngle, rayAngles[1]) + absoluteAngleDifference(endAngle, rayAngles[0]);
    const endpointError = Math.min(direct, swapped);
    if (endpointError > 0.95) continue; // about 54 degrees total

    const score = radialRatio * 55 + endpointError * 8;
    if (!best || score < best.score) {
      best = {
        type: 'angle_arc',
        pointId: vertex.id,
        score,
        confidence: Math.max(0, 1 - score / 18),
        meanRadius,
        angularTravel: travel
      };
    }
  }
  return best;
}

export function recognizeParallelArrowGesture(model, points) {
  if (!points || points.length < 3 || Object.keys(model.segments).length === 0) return null;
  const pathLength = polylineLength(points);
  if (pathLength < 18 || pathLength > 100) return null;

  const start = points[0];
  const end = points[points.length - 1];
  let turn = points[1];
  let maxChordDistance = -1;
  for (let i = 1; i < points.length - 1; i += 1) {
    const d = pointToSegmentDistance(points[i], start, end);
    if (d > maxChordDistance) { maxChordDistance = d; turn = points[i]; }
  }
  if (maxChordDistance < 6) return null;
  const arm1 = distance(start, turn);
  const arm2 = distance(turn, end);
  if (arm1 < 7 || arm2 < 7 || arm1 / arm2 > 2.6 || arm2 / arm1 > 2.6) return null;

  const centroid = points.reduce((acc, p) => ({ x: acc.x + p.x / points.length, y: acc.y + p.y / points.length }), { x: 0, y: 0 });
  let best = null;
  for (const segment of Object.values(model.segments)) {
    const a = model.points[segment.from];
    const b = model.points[segment.to];
    const d = pointToSegmentDistance(centroid, a, b);
    const t = segmentProjectionRatio(centroid, a, b);
    if (d > PARALLEL_ARROW_MAX_DISTANCE || t < 0.10 || t > 0.90) continue;

    // The tip of the chevron should sit very close to the side.
    const tipDistance = pointToSegmentDistance(turn, a, b);
    if (tipDistance > 12) continue;
    const score = d + tipDistance * 0.7 + Math.abs(arm1 - arm2) * 0.12;
    if (!best || score < best.score) {
      best = { type: 'parallel_arrow', segmentId: segment.id, score, confidence: Math.max(0, 1 - score / 25) };
    }
  }
  return best;
}

export function recognizeSemanticGesture(model, points) {
  const rightAngle = recognizeRightAngleGesture(model, points);
  if (rightAngle) return rightAngle;
  const angleArc = recognizeAngleArcGesture(model, points);
  if (angleArc) return angleArc;
  const parallelArrow = recognizeParallelArrowGesture(model, points);
  if (parallelArrow) return parallelArrow;
  return recognizeTickGesture(model, points);
}

export function nearestPoint(model, target, radius = DEFAULT_SNAP_RADIUS) {
  let best = null;
  let bestDistance = radius;
  for (const point of Object.values(model.points)) {
    const d = distance(point, target);
    if (d <= bestDistance) {
      best = point;
      bestDistance = d;
    }
  }
  return best;
}

export function nextPointLabel(model) {
  const used = new Set(Object.values(model.points).map((p) => p.label).filter(Boolean));
  for (let code = 65; code <= 90; code += 1) {
    const label = String.fromCharCode(code);
    if (!used.has(label)) return label;
  }
  return `P${Object.keys(model.points).length + 1}`;
}

function nextId(prefix, collection) {
  let i = Object.keys(collection).length + 1;
  while (collection[`${prefix}${i}`]) i += 1;
  return `${prefix}${i}`;
}

function nextConstraintId(model) {
  let i = model.constraints.length + 1;
  const used = new Set(model.constraints.map((c) => c.id));
  while (used.has(`c${i}`)) i += 1;
  return `c${i}`;
}


function rdp(points, epsilon){
  if(points.length<3)return points;
  let maxDist=0,index=0;
  for(let i=1;i<points.length-1;i++){
    const d=pointToSegmentDistance(points[i],points[0],points[points.length-1]);
    if(d>maxDist){index=i;maxDist=d}
  }
  if(maxDist>epsilon){
    const left=rdp(points.slice(0,index+1),epsilon),right=rdp(points.slice(index),epsilon);
    return [...left.slice(0,-1),...right];
  }
  return [points[0],points[points.length-1]];
}

export function recognizeClosedShape(points){
  if(!points||points.length<8)return null;
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
  const width=Math.max(...xs)-Math.min(...xs),height=Math.max(...ys)-Math.min(...ys),scale=Math.max(width,height);
  if(scale<55)return null;
  if(distance(points[0],points[points.length-1])>Math.max(28,scale*.20))return null;

  const cx=points.reduce((s,p)=>s+p.x,0)/points.length,cy=points.reduce((s,p)=>s+p.y,0)/points.length;
  const radii=points.map(p=>Math.hypot(p.x-cx,p.y-cy)),mr=radii.reduce((a,b)=>a+b,0)/radii.length;
  const radialError=radii.reduce((s,r)=>s+Math.abs(r-mr),0)/radii.length/(mr||1),aspect=width/height;
  if(radialError<.13&&aspect>.72&&aspect<1.38)return {type:"circle",center:{x:cx,y:cy},radius:mr,confidence:Math.max(0,1-radialError/.13)};

  let simple=rdp([...points,{...points[0]}],Math.max(10,scale*.055));
  if(simple.length>1&&distance(simple[0],simple[simple.length-1])<30)simple=simple.slice(0,-1);
  if(simple.length<3||simple.length>5)return null;
  while(simple.length>4){
    let best=0,bestScore=Infinity;
    for(let i=0;i<simple.length;i++){
      const a=simple[(i-1+simple.length)%simple.length],b=simple[i],c=simple[(i+1)%simple.length];
      const score=distance(a,b)+distance(b,c)-distance(a,c);
      if(score<bestScore){bestScore=score;best=i}
    }
    simple.splice(best,1);
  }
  let shape=simple.length===3?"triangle":"quadrilateral";
  if(simple.length===4){
    const lens=simple.map((p,i)=>distance(p,simple[(i+1)%4]));
    const dirs=simple.map((p,i)=>{const q=simple[(i+1)%4],l=lens[i]||1;return{x:(q.x-p.x)/l,y:(q.y-p.y)/l}});
    const parallel=(u,v)=>Math.abs(Math.abs(u.x*v.x+u.y*v.y)-1)<.12;
    const right=(u,v)=>Math.abs(u.x*v.x+u.y*v.y)<.18;
    const mean=lens.reduce((a,b)=>a+b,0)/4,equal=lens.every(l=>Math.abs(l-mean)/mean<.18),allRight=dirs.every((u,i)=>right(u,dirs[(i+1)%4]));
    if(equal&&allRight)shape="square";else if(equal)shape="rhombus";else if(parallel(dirs[0],dirs[2])||parallel(dirs[1],dirs[3]))shape="trapezoid";
  }
  return {type:"polygon",shape,vertices:simple,confidence:.82};
}

export function addRecognizedShape(inputModel,shape){
  const model=structuredClone(inputModel);model.circles||={};model.figures||=[];
  if(shape.type==="circle"){
    const center=addPoint(model,{x:shape.center.x,y:shape.center.y});
    const id=nextId("circle",model.circles);
    model.circles[id]={id,cx:shape.center.x,cy:shape.center.y,r:shape.radius,centerPointId:center.id};
    model.figures.push({id,type:"circle",pointIds:[center.id],segmentIds:[]});
    model.history.push({action:"create_circle",id,pointIds:[center.id]});return model;
  }
  const pointIds=shape.vertices.map(v=>getOrCreatePoint(model,v,DEFAULT_SNAP_RADIUS).id),segmentIds=[];
  for(let i=0;i<pointIds.length;i++){
    const a=pointIds[i],b=pointIds[(i+1)%pointIds.length];
    let s=Object.values(model.segments).find(x=>(x.from===a&&x.to===b)||(x.from===b&&x.to===a));
    if(!s){const id=nextId("s",model.segments);s={id,from:a,to:b};model.segments[id]=s}
    segmentIds.push(s.id);
  }
  const id=`fig${model.figures.length+1}`;model.figures.push({id,type:shape.shape,pointIds,segmentIds});model.history.push({action:"create_figure",id,pointIds,segmentIds});return model;
}

export function createEmptyModel(width = 900, height = 580) {
  return {
    version: 2,
    viewport: { width, height },
    points: {},
    segments: {},
    angles: {},
    circles: {},
    figures: [],
    constraints: [],
    history: []
  };
}

function addPoint(model, coords) {
  const id = nextId('p', model.points);
  const point = { id, x: coords.x, y: coords.y, label: "" };
  model.points[id] = point;
  return point;
}

export function addFreePoint(inputModel,coords){
  const model=structuredClone(inputModel);
  const p=addPoint(model,coords);
  model.history.push({action:"create_free_point",id:p.id});
  return model;
}

export function addPointOnNearestObject(inputModel,coords,maxDistance=32){
  let bestCircle=null;
  for(const c of Object.values(inputModel.circles||{})){
    const dx=coords.x-c.cx,dy=coords.y-c.cy,d=Math.hypot(dx,dy),edge=Math.abs(d-c.r);
    if(edge<=maxDistance&&(!bestCircle||edge<bestCircle.edge)){
      const scale=c.r/(d||1);
      bestCircle={c,edge,p:{x:c.cx+dx*scale,y:c.cy+dy*scale}};
    }
  }
  if(bestCircle){
    const model=structuredClone(inputModel),p=addPoint(model,bestCircle.p);
    p.onCircle=bestCircle.c.id;
    model.history.push({action:"create_point_on_circle",id:p.id,circleId:bestCircle.c.id});
    return model;
  }
  return addPointOnNearestSegment(inputModel,coords,maxDistance);
}

function getOrCreatePoint(model, coords, snapRadius) {
  return nearestPoint(model, coords, snapRadius) || addPoint(model, coords);
}

export function addRecognizedSegment(inputModel, segment, snapRadius = DEFAULT_SNAP_RADIUS) {
  const model = structuredClone(inputModel);
  const from = getOrCreatePoint(model, segment.start, snapRadius);
  const to = getOrCreatePoint(model, segment.end, snapRadius);
  if (from.id === to.id) return inputModel;

  const duplicate = Object.values(model.segments).some((s) =>
    (s.from === from.id && s.to === to.id) || (s.from === to.id && s.to === from.id)
  );
  if (duplicate) return inputModel;

  const id = nextId('s', model.segments);
  model.segments[id] = { id, from: from.id, to: to.id };
  model.history.push({ action: 'create_segment', id, pointIds: [from.id, to.id] });
  return model;
}

export function updatePoint(inputModel, pointId, coords) {
  const model = structuredClone(inputModel);
  if (!model.points[pointId]) return inputModel;
  model.points[pointId].x = coords.x;
  model.points[pointId].y = coords.y;
  for (const circle of Object.values(model.circles || {})) {
    if (circle.centerPointId === pointId) {
      circle.cx = coords.x;
      circle.cy = coords.y;
    }
  }
  return model;
}

export function renamePoint(inputModel, pointId, label) {
  const model = structuredClone(inputModel);
  const clean = String(label || '').trim().toUpperCase().slice(0, 3);
  if (!model.points[pointId]) return inputModel;
  model.points[pointId].label = clean;
  return model;
}

export function addCircle(inputModel, center, radius) {
  if (!Number.isFinite(radius) || radius < 12) return inputModel;
  const model = structuredClone(inputModel);
  model.circles ||= {};
  model.figures ||= [];
  const centerPoint = addPoint(model, center);
  const id = nextId('circle', model.circles);
  model.circles[id] = { id, cx: center.x, cy: center.y, r: radius, centerPointId: centerPoint.id };
  model.figures.push({ id, type: 'circle', pointIds: [centerPoint.id], segmentIds: [] });
  model.history.push({ action: 'create_circle', id, pointIds: [centerPoint.id] });
  return model;
}

export function updateCircleRadius(inputModel, circleId, radius) {
  const numeric = Number(radius);
  if (!inputModel.circles?.[circleId] || !Number.isFinite(numeric)) return inputModel;
  const model = structuredClone(inputModel);
  model.circles[circleId].r = Math.max(12, Math.min(360, numeric));
  return model;
}

export function setSegmentLength(inputModel, segmentId, value) {
  const model = structuredClone(inputModel);
  if (!model.segments[segmentId]) return inputModel;
  model.segments[segmentId].lengthLabel = String(value || '').trim();
  return model;
}

function canonicalPair(a, b) {
  return [a, b].sort();
}

function upsertPairConstraint(inputModel, type, segmentA, segmentB, markCount = 1) {
  if (segmentA === segmentB || !inputModel.segments[segmentA] || !inputModel.segments[segmentB]) return inputModel;
  const model = structuredClone(inputModel);
  const pair = canonicalPair(segmentA, segmentB);
  const existing = model.constraints.find((c) => c.type === type && canonicalPair(...c.objects).join('|') === pair.join('|'));
  if (existing) return inputModel;
  const constraint = { id: nextConstraintId(model), type, objects: pair, ...(markCount > 1 ? { markCount } : {}) };
  model.constraints.push(constraint);
  model.history.push({ action: 'create_constraint', id: constraint.id });
  return model;
}

export function addEqualLengthConstraint(model, segmentA, segmentB, markCount = 1) {
  return upsertPairConstraint(model, 'equal_length', segmentA, segmentB, markCount);
}

export function addParallelConstraint(model, segmentA, segmentB, markCount = 1) {
  return upsertPairConstraint(model, 'parallel', segmentA, segmentB, markCount);
}

export function addPerpendicularConstraint(model, segmentA, segmentB) {
  return upsertPairConstraint(model, 'perpendicular', segmentA, segmentB);
}

export function removeConstraint(inputModel, constraintId) {
  const model = structuredClone(inputModel);
  const before = model.constraints.length;
  model.constraints = model.constraints.filter((c) => c.id !== constraintId);
  if (model.constraints.length === before) return inputModel;
  model.history.push({ action: 'remove_constraint', constraintId });
  return model;
}

export function incidentSegments(model, pointId) {
  return Object.values(model.segments).filter((s) => s.from === pointId || s.to === pointId);
}

export function getAnglesAtVertex(model, pointId) {
  const incident = incidentSegments(model, pointId);
  const other = (segment) => segment.from === pointId ? segment.to : segment.from;
  const out = [];
  for (let i = 0; i < incident.length; i += 1) {
    for (let j = i + 1; j < incident.length; j += 1) {
      out.push({
        point1: other(incident[i]), vertex: pointId, point2: other(incident[j]),
        segmentIds: [incident[i].id, incident[j].id]
      });
    }
  }
  return out;
}

export function getAngleAtVertex(model, pointId) {
  const angles = getAnglesAtVertex(model, pointId);
  return angles.length === 1 ? angles[0] : null;
}

function angleStorageId(pointId, segmentIds) {
  return `angle_${pointId}_${[...(segmentIds || [])].sort().join('_')}`;
}

export function setAngleMeasureForSegments(inputModel, pointId, segmentIds, value) {
  const angle = getAnglesAtVertex(inputModel, pointId).find(a =>
    [...a.segmentIds].sort().join('|') === [...(segmentIds || [])].sort().join('|')
  );
  if (!angle) return inputModel;
  const model = structuredClone(inputModel);
  const id = angleStorageId(pointId, angle.segmentIds);
  const clean = String(value || '').replace('°','').trim();
  if (!clean) { delete model.angles[id]; return model; }
  const isRight = Math.abs(Number(clean.replace(',', '.')) - 90) < 1e-9;
  model.angles[id] = { ...(model.angles[id] || {}), id, ...angle, measure: clean, rightAngle: isRight };
  return model;
}

export function setRightAngleForSegments(inputModel, pointId, segmentIds, enabled = true) {
  const angle = getAnglesAtVertex(inputModel, pointId).find(a =>
    [...a.segmentIds].sort().join('|') === [...(segmentIds || [])].sort().join('|')
  );
  if (!angle) return inputModel;
  const model = structuredClone(inputModel);
  const id = angleStorageId(pointId, angle.segmentIds);
  const previous = model.angles[id] || {};
  if (!enabled) {
    if (previous.measure && String(previous.measure).replace('°','').trim() !== '90') {
      model.angles[id] = { ...previous, id, ...angle, rightAngle: false };
    } else {
      delete model.angles[id];
    }
    return model;
  }
  model.angles[id] = { ...previous, id, ...angle, measure: '90', rightAngle: true };
  return model;
}

export function setAngleMeasure(inputModel, pointId, value) {
  const angle = getAngleAtVertex(inputModel, pointId);
  if (!angle) return inputModel;
  const model = structuredClone(inputModel);
  const id = `angle_${pointId}`;
  const clean = String(value || '').trim();
  if (!clean && !model.angles[id]?.rightAngle) {
    delete model.angles[id];
    return model;
  }
  const isRight = Math.abs(Number(clean.replace(',', '.')) - 90) < 1e-9;
  model.angles[id] = { ...(model.angles[id] || {}), id, ...angle, measure: clean, rightAngle: isRight };
  return model;
}

export function setRightAngle(inputModel, pointId, enabled = true) {
  const angle = getAngleAtVertex(inputModel, pointId);
  if (!angle) return inputModel;
  const model = structuredClone(inputModel);
  const id = `angle_${pointId}`;
  const previous = model.angles[id] || {};
  if (!enabled && !previous.measure) {
    delete model.angles[id];
    return model;
  }
  model.angles[id] = { ...previous, id, ...angle, rightAngle: Boolean(enabled), ...(enabled ? { measure: previous.measure || '90' } : {}) };
  return model;
}

export function undo(inputModel) {
  const model = structuredClone(inputModel);
  const action = model.history.pop();
  if (!action) return inputModel;
  if (action.action === 'create_segment') {
    delete model.segments[action.id];
    model.constraints = model.constraints.filter((c) => !c.objects?.includes(action.id));
    for (const [angleId, angle] of Object.entries(model.angles || {})) {
      if (angle.segmentIds?.includes(action.id)) delete model.angles[angleId];
    }
    for (const pointId of action.pointIds) {
      const used = Object.values(model.segments).some((s) => s.from === pointId || s.to === pointId);
      if (!used) delete model.points[pointId];
    }
  } else if (action.action === 'create_constraint') {
    model.constraints = model.constraints.filter((c) => c.id !== action.id);
  }
  return model;
}

export function detectTriangles(model) {
  const adjacency = {};
  for (const pointId of Object.keys(model.points)) adjacency[pointId] = new Set();
  for (const s of Object.values(model.segments)) {
    adjacency[s.from]?.add(s.to);
    adjacency[s.to]?.add(s.from);
  }

  const ids = Object.keys(model.points).sort();
  const triangles = [];
  for (let i = 0; i < ids.length; i += 1) {
    for (let j = i + 1; j < ids.length; j += 1) {
      for (let k = j + 1; k < ids.length; k += 1) {
        const [a, b, c] = [ids[i], ids[j], ids[k]];
        if (adjacency[a]?.has(b) && adjacency[b]?.has(c) && adjacency[c]?.has(a)) {
          triangles.push([a, b, c]);
        }
      }
    }
  }
  return triangles;
}

function constraintNames(model, pointNames) {
  return model.constraints.map((c) => ({
    id: c.id,
    type: c.type,
    objects: c.objects.map((segmentId) => {
      const s = model.segments[segmentId];
      return s ? [pointNames[s.from], pointNames[s.to]].sort().join('') : segmentId;
    }).sort(),
    ...(c.markCount > 1 ? { mark_count: c.markCount } : {})
  }));
}

export function serializeForAI(model) {
  const pointNames = Object.fromEntries(Object.values(model.points).map((p) => [p.id, p.label || p.id]));
  return {
    points: Object.values(model.points).filter(p=>!p.hidden).map((p) => ({ id: p.id, label: p.label, x: Math.round(p.x), y: Math.round(p.y), ...(p.onCircle?{on_circle:p.onCircle}:{}) })),
    segments: Object.values(model.segments).map((s) => ({
      id: s.id,
      name: [pointNames[s.from], pointNames[s.to]].sort().join(''),
      from: pointNames[s.from],
      to: pointNames[s.to],
      ...(s.lengthLabel ? { length: s.lengthLabel } : {}),
      ...(s.lineType?{line_type:s.lineType}:{})
    })),
    triangles: detectTriangles(model).map((ids) => ids.map((id) => pointNames[id])),
    angles: Object.values(model.angles || {}).map((a) => ({
      name: `∠${pointNames[a.point1]}${pointNames[a.vertex]}${pointNames[a.point2]}`,
      vertex: pointNames[a.vertex],
      ...(a.measure ? { measure: a.measure } : {}),
      ...(a.rightAngle ? { right_angle: true } : {})
    })),
    circles: Object.values(model.circles || {}).map(c=>({id:c.id,cx:Math.round(c.cx),cy:Math.round(c.cy),r:Math.round(c.r)})),
    figures: model.figures || [],
    constraints: constraintNames(model, pointNames)
  };
}




export function normalizeAngleName(name){
  const s=String(name||"").replace("∠","").replace(/\s+/g,"");
  if(s.length!==3)return s;
  const rev=s[2]+s[1]+s[0];
  return s<rev?s:rev;
}

export function angleNameAtVertex(model, pointId){
  const angle=getAngleAtVertex(model, pointId);
  if(!angle)return "";
  const label=(id)=>model.points[id]?.label || id;
  return normalizeAngleName(`${label(angle.point1)}${label(angle.vertex)}${label(angle.point2)}`);
}

export function equalAngleArcCompatible(first, second){
  if(!first || !second)return false;
  const r1=Number(first.meanRadius), r2=Number(second.meanRadius);
  const t1=Number(first.angularTravel), t2=Number(second.angularTravel);
  if(!Number.isFinite(r1)||!Number.isFinite(r2)||!Number.isFinite(t1)||!Number.isFinite(t2))return false;
  const radiusRatio=Math.abs(r1-r2)/Math.max(r1,r2,1);
  const travelRatio=Math.abs(t1-t2)/Math.max(t1,t2,0.1);
  return radiusRatio<=0.32 && travelRatio<=0.38;
}

export function addEqualAngleConstraint(inputModel, angleNames, markCount=1){
  const objects=[...new Set((angleNames||[]).map(normalizeAngleName).filter(Boolean))].sort();
  if(objects.length<2)return inputModel;
  const model=structuredClone(inputModel);
  const duplicate=model.constraints.some((c)=>
    c.type==="equal_angle" &&
    [...(c.objects||[])].map(normalizeAngleName).sort().join("|")===objects.join("|")
  );
  if(duplicate)return inputModel;
  const id=nextConstraintId(model);
  model.constraints.push({
    id,
    type:"equal_angle",
    objects,
    ...(markCount>1?{markCount}:{})
  });
  model.history.push({action:"create_constraint",id});
  return model;
}


export function deleteSegment(inputModel, segmentId){
  if(!inputModel.segments?.[segmentId])return inputModel;
  const model=structuredClone(inputModel);
  delete model.segments[segmentId];
  model.constraints=(model.constraints||[]).filter(c=>!(c.objects||[]).includes(segmentId));
  for(const [id,a] of Object.entries(model.angles||{})){
    if((a.segmentIds||[]).includes(segmentId))delete model.angles[id];
  }
  model.figures=(model.figures||[]).map(f=>({...f,segmentIds:(f.segmentIds||[]).filter(id=>id!==segmentId)}));
  return model;
}

export function clearPointLabel(inputModel, pointId){
  if(!inputModel.points?.[pointId])return inputModel;
  const model=structuredClone(inputModel);model.points[pointId].label="";return model;
}
export function deleteCircle(inputModel,circleId){
  if(!inputModel.circles?.[circleId])return inputModel;
  const model=structuredClone(inputModel);delete model.circles[circleId];
  model.figures=(model.figures||[]).filter(f=>f.id!==circleId);return model;
}
export function connectExistingPoints(inputModel,a,b){
  if(!inputModel.points?.[a]||!inputModel.points?.[b]||a===b)return inputModel;
  const duplicate=Object.values(inputModel.segments||{}).some(s=>(s.from===a&&s.to===b)||(s.from===b&&s.to===a));
  if(duplicate)return inputModel;
  const model=structuredClone(inputModel),id=nextId("s",model.segments);
  model.segments[id]={id,from:a,to:b};
  model.history.push({action:"create_segment",id,pointIds:[a,b]});
  return model;
}
export function addPointOnNearestSegment(inputModel,coords,maxDistance=28){
  let best=null;
  for(const s of Object.values(inputModel.segments||{})){
    const a=inputModel.points[s.from],b=inputModel.points[s.to];
    const t=Math.max(0,Math.min(1,segmentProjectionRatio(coords,a,b)));
    if(t<0.04||t>0.96)continue;
    const p={x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t};
    const d=distance(coords,p);
    if(d<=maxDistance&&(!best||d<best.d))best={s,p,d};
  }
  if(!best)return inputModel;
  const model=structuredClone(inputModel);
  const original={...best.s};
  const p=addPoint(model,best.p);
  p.onSegment=original.id;
  delete model.segments[original.id];
  model.constraints=(model.constraints||[]).filter(c=>!(c.objects||[]).includes(original.id));
  for(const [id,a] of Object.entries(model.angles||{})){if((a.segmentIds||[]).includes(original.id))delete model.angles[id]}
  const s1=nextId("s",model.segments);model.segments[s1]={id:s1,from:original.from,to:p.id};
  const s2=nextId("s",model.segments);model.segments[s2]={id:s2,from:p.id,to:original.to};
  model.figures=(model.figures||[]).map(f=>{
    if(!(f.segmentIds||[]).includes(original.id))return f;
    return {...f,pointIds:[...new Set([...(f.pointIds||[]),p.id])],segmentIds:(f.segmentIds||[]).flatMap(id=>id===original.id?[s1,s2]:[id])};
  });
  model.history.push({action:"split_segment_with_point",id:p.id,original,segmentIds:[s1,s2]});
  return model;
}

export function deletePoint(inputModel,pointId){
  if(!inputModel.points?.[pointId])return inputModel;
  const model=structuredClone(inputModel);
  const incidentIds=incidentSegments(model,pointId).map(s=>s.id);
  for(const id of incidentIds)delete model.segments[id];
  model.constraints=(model.constraints||[]).filter(c=>!(c.objects||[]).some(id=>incidentIds.includes(id)));
  for(const [id,a] of Object.entries(model.angles||{})){
    if(a.vertex===pointId||a.point1===pointId||a.point2===pointId||(a.segmentIds||[]).some(x=>incidentIds.includes(x)))delete model.angles[id];
  }
  for(const [id,c] of Object.entries(model.circles||{})){if(c.centerPointId===pointId)delete model.circles[id]}
  model.figures=(model.figures||[]).map(f=>({...f,pointIds:(f.pointIds||[]).filter(id=>id!==pointId),segmentIds:(f.segmentIds||[]).filter(id=>!incidentIds.includes(id))})).filter(f=>(f.pointIds||[]).length||(f.segmentIds||[]).length);
  delete model.points[pointId];
  model.history.push({action:"delete_point",pointId,segmentIds:incidentIds});
  return model;
}

function templateAddPoint(model,x,y,preferredLabel,hidden=false){
  const p=addPoint(model,{x,y});
  const used=new Set(Object.values(model.points).filter(q=>q.id!==p.id).map(q=>q.label));
  p.label=hidden?"":(preferredLabel&&!used.has(preferredLabel)?preferredLabel:nextPointLabel(model));
  if(hidden)p.hidden=true;
  return p;
}
function templateSegment(model,a,b,lineType="segment"){
  const id=nextId("s",model.segments);model.segments[id]={id,from:a.id,to:b.id,...(lineType!=="segment"?{lineType}:{})};return id;
}
function templateConstraint(model,type,objects,markCount=1){
  const c={id:nextConstraintId(model),type,objects:[...objects],...(markCount>1?{markCount}:{})};model.constraints.push(c);return c.id;
}
export function addTemplateShape(inputModel,type){
  const model=structuredClone(inputModel);model.circles||={};model.figures||=[];
  const offset=((model.figures.length||0)%3)*24,cx=450+offset,cy=290+offset;
  const pts=[],segs=[];
  const P=(x,y,label,hidden=false)=>{const p=templateAddPoint(model,x,y,label,hidden);pts.push(p);return p};
  const S=(a,b,lineType="segment")=>{const id=templateSegment(model,a,b,lineType);segs.push(id);return id};
  let shapeType=type;

  if(type==="circle"){
    const O=P(cx,cy,"O"),id=nextId("circle",model.circles);
    model.circles[id]={id,cx,cy,r:125,centerPointId:O.id};
    model.figures.push({id,type:"circle",pointIds:[O.id],segmentIds:[]});
    return model;
  }
  if(type==="line"){
    const A=P(cx-180,cy,"",true),B=P(cx+180,cy,"",true);S(A,B,"line");
  } else if(type==="parallel_lines"){
    const A=P(cx-180,cy-70,"",true),B=P(cx+180,cy-70,"",true),C=P(cx-180,cy+70,"",true),D=P(cx+180,cy+70,"",true);
    S(A,B,"line");S(C,D,"line");
  } else {
    let coords=[];
    if(type==="triangle")coords=[[-170,120],[0,-145],[175,120]];
    if(type==="isosceles_triangle")coords=[[-170,120],[0,-160],[170,120]];
    if(type==="right_triangle")coords=[[-170,130],[-170,-130],[170,130]];
    if(type==="trapezoid")coords=[[-190,120],[190,120],[120,-120],[-90,-120]];
    if(type==="isosceles_trapezoid")coords=[[-190,120],[190,120],[120,-120],[-120,-120]];
    if(type==="right_trapezoid")coords=[[-190,120],[190,120],[105,-120],[-190,-120]];
    if(type==="rhombus")coords=[[-180,0],[0,-130],[180,0],[0,130]];
    if(type==="square")coords=[[-135,-135],[135,-135],[135,135],[-135,135]];
    if(type==="rectangle")coords=[[-190,-115],[190,-115],[190,115],[-190,115]];
    const labels=["A","B","C","D"];
    const pp=coords.map((q,i)=>P(cx+q[0],cy+q[1],labels[i]));
    for(let i=0;i<pp.length;i++)S(pp[i],pp[(i+1)%pp.length]);
    if(type==="isosceles_triangle")templateConstraint(model,"equal_length",[segs[0],segs[1]]);
    if(type==="right_triangle"){const vertex=pp[0].id;model.angles[`angle_${vertex}`]={id:`angle_${vertex}`,point1:pp[1].id,vertex,point2:pp[2].id,segmentIds:[segs[0],segs[2]],measure:"90",rightAngle:true}}
    if(type==="trapezoid"||type==="isosceles_trapezoid"||type==="right_trapezoid")templateConstraint(model,"parallel",[segs[0],segs[2]]);
    if(type==="right_trapezoid"){
      for(const idx of [0,3]){
        const v=pp[idx],prev=pp[(idx+3)%4],next=pp[(idx+1)%4];
        model.angles[`angle_${v.id}`]={id:`angle_${v.id}`,point1:prev.id,vertex:v.id,point2:next.id,segmentIds:[segs[(idx+3)%4],segs[idx]],measure:"90",rightAngle:true};
      }
    }
    if(type==="isosceles_trapezoid")templateConstraint(model,"equal_length",[segs[1],segs[3]]);
    if(type==="rhombus"||type==="square")templateConstraint(model,"equal_length",segs.slice(0,2));
    if(type==="square"||type==="rectangle"){
      for(let i=0;i<4;i++){
        const v=pp[i],prev=pp[(i+3)%4],next=pp[(i+1)%4];
        model.angles[`angle_${v.id}`]={id:`angle_${v.id}`,point1:prev.id,vertex:v.id,point2:next.id,segmentIds:[segs[(i+3)%4],segs[i]],measure:"90",rightAngle:true};
      }
    }
    if(type==="rectangle"){templateConstraint(model,"parallel",[segs[0],segs[2]]);templateConstraint(model,"parallel",[segs[1],segs[3]])}
  }
  const id=`fig${model.figures.length+1}`;
  model.figures.push({id,type:shapeType,pointIds:pts.map(p=>p.id),segmentIds:segs});
  model.history.push({action:"create_figure",id,pointIds:pts.map(p=>p.id),segmentIds:segs});
  return model;
}
