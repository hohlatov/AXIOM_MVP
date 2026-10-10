import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createEmptyModel,
  recognizeLine,
  addRecognizedSegment,
  detectTriangles,
  undo,
  serializeForAI,
  addEqualLengthConstraint,
  addParallelConstraint,
  addPerpendicularConstraint,
  setAngleMeasure,
  setRightAngle,
  setAngleMeasureForSegments,
  setRightAngleForSegments,
  equalAngleArcCompatible,
  addEqualAngleConstraint,
  angleNameAtVertex,
  getAngleAtVertex,
  renamePoint,
  addCircle,
  updateCircleRadius
, recognizeClosedShape, addRecognizedShape, deleteSegment, clearPointLabel, connectExistingPoints, addPointOnNearestSegment, addPointOnNearestObject, addFreePoint, addTemplateShape, deletePoint, getAnglesAtVertex} from "./engine.mjs";

function triangleModel() {
  let model = createEmptyModel();
  model = addRecognizedSegment(model, { start: { x: 100, y: 400 }, end: { x: 500, y: 400 } });
  model = addRecognizedSegment(model, { start: { x: 493, y: 396 }, end: { x: 300, y: 100 } });
  model = addRecognizedSegment(model, { start: { x: 297, y: 106 }, end: { x: 105, y: 403 } });
  model = renamePoint(model,'p1','A');
  model = renamePoint(model,'p2','B');
  model = renamePoint(model,'p3','C');
  return model;
}

test('new vertices stay unnamed until the student labels them',()=>{
  let model=createEmptyModel();
  model=addRecognizedSegment(model,{start:{x:100,y:100},end:{x:300,y:100}});
  assert.deepEqual(Object.values(model.points).map(point=>point.label),['','']);
});

test('recognizes a hand-drawn nearly straight stroke', () => {
  const stroke = [{ x: 10, y: 10 }, { x: 40, y: 12 }, { x: 70, y: 9 }, { x: 110, y: 11 }];
  const result = recognizeLine(stroke);
  assert.equal(result.type, 'segment');
  assert.ok(result.confidence > 0.5);
});

test('rejects a strongly curved stroke as a line', () => {
  const stroke = [{ x: 10, y: 10 }, { x: 35, y: 50 }, { x: 70, y: 60 }, { x: 110, y: 10 }];
  assert.equal(recognizeLine(stroke), null);
});

test('snaps three hand drawn sides into one connected triangle', () => {
  const model = triangleModel();
  assert.equal(Object.keys(model.points).length, 3);
  assert.equal(Object.keys(model.segments).length, 3);
  assert.equal(detectTriangles(model).length, 1);
  assert.deepEqual(detectTriangles(model)[0], ['p1', 'p2', 'p3']);
});

test('undo removes last segment and orphaned point', () => {
  let model = createEmptyModel();
  model = addRecognizedSegment(model, { start: { x: 20, y: 20 }, end: { x: 200, y: 20 } });
  model = undo(model);
  assert.equal(Object.keys(model.segments).length, 0);
  assert.equal(Object.keys(model.points).length, 0);
});

test('AI serialization contains semantic segment and triangle names', () => {
  const ai = serializeForAI(triangleModel());
  assert.deepEqual(ai.triangles, [['A', 'B', 'C']]);
  assert.equal(ai.segments[0].name, 'AB');
});

test('equal length relation is semantic and serialized with segment names', () => {
  let model = triangleModel();
  model = addEqualLengthConstraint(model, 's2', 's3');
  const ai = serializeForAI(model);
  assert.deepEqual(ai.constraints[0], { id: 'c1', type: 'equal_length', objects: ['AC', 'BC'] });
});

test('parallel and perpendicular relations can be stored independently', () => {
  let model = triangleModel();
  model = addParallelConstraint(model, 's1', 's2');
  model = addPerpendicularConstraint(model, 's1', 's3');
  assert.equal(model.constraints.length, 2);
  assert.equal(model.constraints[0].type, 'parallel');
  assert.equal(model.constraints[1].type, 'perpendicular');
});

test('angle measure and right angle are attached to a valid degree-2 vertex', () => {
  let model = triangleModel();
  model = setAngleMeasure(model, 'p1', '60');
  model = setRightAngle(model, 'p2', true);
  const ai = serializeForAI(model);
  const a = ai.angles.find((x) => x.vertex === 'A');
  const b = ai.angles.find((x) => x.vertex === 'B');
  assert.equal(a.measure, '60');
  assert.equal(b.measure, '90');
  assert.equal(b.right_angle, true);
});

test('short perpendicular stroke across a side is recognized as an equality tick', async () => {
  const { recognizeTickGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 300, y: 384 },
    { x: 301, y: 392 },
    { x: 299, y: 401 },
    { x: 300, y: 416 }
  ];
  const result = recognizeTickGesture(model, gesture);
  assert.equal(result?.type, 'equal_tick');
  assert.equal(result?.segmentId, 's1');
});

test('short stroke running along a side is not treated as equality tick', async () => {
  const { recognizeTickGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 260, y: 402 },
    { x: 275, y: 400 },
    { x: 290, y: 401 }
  ];
  assert.equal(recognizeTickGesture(model, gesture), null);
});

test('small closed box near a degree-2 vertex is recognized as right-angle mark', async () => {
  const { recognizeRightAngleGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 105, y: 395 },
    { x: 122, y: 395 },
    { x: 122, y: 378 },
    { x: 105, y: 378 },
    { x: 105, y: 395 },
    { x: 106, y: 395 }
  ];
  const result = recognizeRightAngleGesture(model, gesture);
  assert.equal(result?.type, 'right_angle_box');
  assert.equal(result?.pointId, 'p1');
});

test('closed box far from vertices does not create a right-angle fact', async () => {
  const { recognizeRightAngleGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 700, y: 100 },
    { x: 720, y: 100 },
    { x: 720, y: 120 },
    { x: 700, y: 120 },
    { x: 700, y: 100 },
    { x: 701, y: 100 }
  ];
  assert.equal(recognizeRightAngleGesture(model, gesture), null);
});

test('hand-drawn arc near a two-side vertex selects that angle', async () => {
  const { recognizeAngleArcGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const v = model.points.p1; // around A
  const gesture = [
    { x: v.x + 30, y: v.y },
    { x: v.x + 28, y: v.y - 10 },
    { x: v.x + 23, y: v.y - 19 },
    { x: v.x + 16, y: v.y - 26 },
    { x: v.x + 8, y: v.y - 30 }
  ];
  const result = recognizeAngleArcGesture(model, gesture);
  assert.equal(result?.type, 'angle_arc');
  assert.equal(result?.pointId, 'p1');
});

test('curved stroke far from vertices is not treated as an angle arc', async () => {
  const { recognizeAngleArcGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 700, y: 100 }, { x: 715, y: 90 }, { x: 730, y: 88 }, { x: 745, y: 94 }, { x: 755, y: 108 }
  ];
  assert.equal(recognizeAngleArcGesture(model, gesture), null);
});

test('small chevron centered on a side is recognized as a parallel arrow mark', async () => {
  const { recognizeParallelArrowGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 282, y: 390 },
    { x: 300, y: 400 },
    { x: 282, y: 410 }
  ];
  const result = recognizeParallelArrowGesture(model, gesture);
  assert.equal(result?.type, 'parallel_arrow');
  assert.equal(result?.segmentId, 's1');
});

test('chevron far from a side is not interpreted as parallelism mark', async () => {
  const { recognizeParallelArrowGesture } = await import('./engine.mjs');
  const model = triangleModel();
  const gesture = [
    { x: 700, y: 200 }, { x: 718, y: 210 }, { x: 700, y: 220 }
  ];
  assert.equal(recognizeParallelArrowGesture(model, gesture), null);
});

test('double equality and parallel marks preserve group count for AI', () => {
  let model = triangleModel();
  model = addEqualLengthConstraint(model, 's2', 's3', 2);
  model = addParallelConstraint(model, 's1', 's2', 3);
  const ai = serializeForAI(model);
  assert.equal(ai.constraints[0].mark_count, 2);
  assert.equal(ai.constraints[1].mark_count, 3);
});

test('ink recognizer reads a hand-drawn A near a vertex and targets the point', async () => {
  const { interpretInk } = await import('./ink.mjs');
  const model = triangleModel();
  const strokes = [
    [{x:70,y:410},{x:82,y:365},{x:100,y:330}],
    [{x:100,y:330},{x:118,y:365},{x:130,y:410}],
    [{x:84,y:380},{x:116,y:380}]
  ];
  const result = interpretInk(model, strokes);
  assert.equal(result?.role, 'point_label');
  assert.equal(result?.text, 'A');
  assert.equal(result?.target.id, 'p1');
});

test('ink target near middle of a side becomes segment length', async () => {
  const { inferInkTarget } = await import('./ink.mjs');
  const model = triangleModel();
  const strokes = [[{x:288,y:360},{x:300,y:345},{x:312,y:360},{x:300,y:385}]];
  const target = inferInkTarget(model, strokes);
  assert.equal(target?.type, 'segment');
  assert.equal(target?.id, 's1');
});

test('ink recognizer reads 60 as two glyphs', async () => {
  const { recognizeInkText } = await import('./ink.mjs');
  const strokes = [
    [{x:10,y:25},{x:15,y:10},{x:28,y:5},{x:35,y:12},{x:34,y:25},{x:26,y:34},{x:15,y:33},{x:10,y:25},{x:11,y:13}],
    [{x:55,y:5},{x:70,y:5},{x:78,y:15},{x:80,y:28},{x:74,y:38},{x:60,y:40},{x:52,y:30},{x:50,y:16},{x:55,y:5}]
  ];
  const result = recognizeInkText(strokes, ['0','1','2','3','4','5','6','7','8','9']);
  assert.equal(result?.text.length, 2);
  assert.match(result?.text || '', /^\d{2}$/);
});


test("similar angle arc signatures are compatible", () => {
  assert.equal(equalAngleArcCompatible(
    { meanRadius: 34, angularTravel: 1.10 },
    { meanRadius: 38, angularTravel: 1.22 }
  ), true);
});

test("very different angle arcs are not compatible", () => {
  assert.equal(equalAngleArcCompatible(
    { meanRadius: 25, angularTravel: 0.55 },
    { meanRadius: 58, angularTravel: 1.70 }
  ), false);
});

test("equal angle constraint is serialized semantically", () => {
  let model = createEmptyModel();
  model = addRecognizedSegment(model, { start:{x:100,y:300}, end:{x:250,y:300} });
  model = addRecognizedSegment(model, { start:{x:100,y:300}, end:{x:160,y:160} });
  model = addRecognizedSegment(model, { start:{x:400,y:300}, end:{x:550,y:300} });
  model = addRecognizedSegment(model, { start:{x:400,y:300}, end:{x:460,y:160} });

  const vertices = Object.values(model.points)
    .filter(p => getAngleAtVertex(model, p.id))
    .map(p => angleNameAtVertex(model, p.id));

  model = addEqualAngleConstraint(model, vertices.slice(0,2), 1);
  const ai = serializeForAI(model);
  const c = ai.constraints.find(x => x.type === "equal_angle");
  assert.ok(c);
  assert.equal(c.objects.length, 2);
});

test("recognizes one-stroke triangle",()=>{
  const pts=[],sample=(a,b,n=12)=>{for(let i=0;i<n;i++)pts.push({x:a.x+(b.x-a.x)*i/n,y:a.y+(b.y-a.y)*i/n+(i%2?1:-1)})};
  const A={x:120,y:320},B={x:260,y:100},C={x:420,y:320};sample(A,B);sample(B,C);sample(C,A);pts.push({...A});
  const r=recognizeClosedShape(pts);assert.ok(r);assert.equal(r.type,"polygon");assert.equal(r.shape,"triangle");
});
test("recognizes hand-drawn circle",()=>{
  const pts=[];for(let i=0;i<=80;i++){const a=Math.PI*2*i/80;pts.push({x:300+110*Math.cos(a)+(i%3-1)*1.5,y:230+108*Math.sin(a)})}
  const r=recognizeClosedShape(pts);assert.ok(r);assert.equal(r.type,"circle");
});
test("recognized square creates connected figure",()=>{
  let m=createEmptyModel();m=addRecognizedShape(m,{type:"polygon",shape:"square",vertices:[{x:100,y:100},{x:260,y:100},{x:260,y:260},{x:100,y:260}]});
  assert.equal(Object.keys(m.points).length,4);assert.equal(Object.keys(m.segments).length,4);assert.equal(m.figures[0].type,"square");
});

test("connect existing vertices adds one segment",()=>{
  let m=createEmptyModel();
  m=addRecognizedShape(m,{type:"polygon",shape:"triangle",vertices:[{x:100,y:100},{x:250,y:100},{x:180,y:250}]});
  const ids=Object.keys(m.points),before=Object.keys(m.segments).length;
  // remove a side then reconnect it
  const side=Object.values(m.segments)[0];m=deleteSegment(m,side.id);
  m=connectExistingPoints(m,side.from,side.to);
  assert.equal(Object.keys(m.segments).length,before);
});
test("eraser deletes line but keeps point labels",()=>{
  let m=createEmptyModel();m=addRecognizedSegment(m,{start:{x:100,y:100},end:{x:300,y:100}});
  const sid=Object.keys(m.segments)[0],labels=Object.values(m.points).map(p=>p.label);
  m=deleteSegment(m,sid);
  assert.equal(Object.keys(m.segments).length,0);
  assert.deepEqual(Object.values(m.points).map(p=>p.label),labels);
});
test("clear point label does not remove point",()=>{
  let m=createEmptyModel();m=addRecognizedSegment(m,{start:{x:100,y:100},end:{x:300,y:100}});
  const pid=Object.keys(m.points)[0];m=clearPointLabel(m,pid);
  assert.ok(m.points[pid]);assert.equal(m.points[pid].label,"");
});
test("point snaps onto segment",()=>{
  let m=createEmptyModel();m=addRecognizedSegment(m,{start:{x:100,y:100},end:{x:300,y:100}});
  m=addPointOnNearestSegment(m,{x:205,y:112});
  const p=Object.values(m.points).find(x=>x.onSegment);
  assert.ok(p);assert.equal(Math.round(p.y),100);
});
test("circle template has center O",()=>{
  let m=createEmptyModel();m=addTemplateShape(m,"circle");
  assert.equal(Object.values(m.points)[0].label,"O");assert.equal(Object.keys(m.circles).length,1);
});
test("isosceles trapezoid template has parallel and equal constraints",()=>{
  let m=createEmptyModel();m=addTemplateShape(m,"isosceles_trapezoid");
  assert.ok(m.constraints.some(c=>c.type==="parallel"));assert.ok(m.constraints.some(c=>c.type==="equal_length"));
});

test("freehand recognized circle keeps its center unnamed",()=>{
  let m=createEmptyModel();
  m=addRecognizedShape(m,{type:"circle",center:{x:300,y:220},radius:90});
  assert.equal(Object.values(m.points)[0].label,"");
  assert.ok(Object.values(m.circles)[0].centerPointId);
});

test("circle tool creates and resizes a circle",()=>{
  let m=createEmptyModel();
  m=addCircle(m,{x:240,y:240},72);
  const circle=Object.values(m.circles)[0];
  assert.equal(circle.r,72);
  m=updateCircleRadius(m,circle.id,144);
  assert.equal(m.circles[circle.id].r,144);
});


test("point on side splits the side into two connected segments",()=>{
  let m=createEmptyModel();m=addRecognizedSegment(m,{start:{x:100,y:100},end:{x:300,y:100}});
  m=addPointOnNearestSegment(m,{x:200,y:112});
  const p=Object.values(m.points).find(x=>x.onSegment);
  assert.ok(p);assert.equal(Object.keys(m.segments).length,2);
  assert.equal(m.segments && Object.values(m.segments).filter(s=>s.from===p.id||s.to===p.id).length,2);
});

test("eraser can delete a point and its incident lines",()=>{
  let m=createEmptyModel();m=addRecognizedSegment(m,{start:{x:100,y:100},end:{x:300,y:100}});
  const pid=Object.keys(m.points)[0];m=deletePoint(m,pid);
  assert.equal(Boolean(m.points[pid]),false);assert.equal(Object.keys(m.segments).length,0);
});

test("a degree-three point exposes selectable angle pairs",()=>{
  let m=createEmptyModel();
  m=addRecognizedSegment(m,{start:{x:200,y:200},end:{x:350,y:200}});
  m=addRecognizedSegment(m,{start:{x:200,y:200},end:{x:200,y:80}});
  m=addRecognizedSegment(m,{start:{x:200,y:200},end:{x:100,y:280}});
  const center=Object.values(m.points).find(p=>Math.round(p.x)===200&&Math.round(p.y)===200);
  const opts=getAnglesAtVertex(m,center.id);assert.equal(opts.length,3);
  m=setAngleMeasureForSegments(m,center.id,opts[0].segmentIds,"60");
  assert.ok(Object.values(m.angles).some(a=>a.measure==="60"));
});


test("manual 90 degree value becomes semantic right angle",()=>{
  let m=triangleModel();
  const angle=getAngleAtVertex(m,"p1");
  m=setAngleMeasureForSegments(m,"p1",angle.segmentIds,"90");
  const stored=Object.values(m.angles)[0];
  assert.equal(stored.measure,"90");
  assert.equal(stored.rightAngle,true);
});

test("right angle button stores 90 for selected rays",()=>{
  let m=triangleModel();
  const angle=getAngleAtVertex(m,"p1");
  m=setRightAngleForSegments(m,"p1",angle.segmentIds,true);
  const stored=Object.values(m.angles)[0];
  assert.equal(stored.measure,"90");
  assert.equal(stored.rightAngle,true);
});

test("free point can be placed outside figures",()=>{
  let m=createEmptyModel();
  m=addFreePoint(m,{x:70,y:80});
  const pts=Object.values(m.points);
  assert.equal(pts.length,1);
  assert.equal(pts[0].x,70);assert.equal(pts[0].y,80);
  assert.equal(pts[0].onCircle,undefined);
});
test("point snaps exactly to circle",()=>{
  let m=createEmptyModel();
  m=addTemplateShape(m,"circle");
  const c=Object.values(m.circles)[0];
  m=addPointOnNearestObject(m,{x:c.cx+c.r+9,y:c.cy});
  const p=Object.values(m.points).find(q=>q.onCircle===c.id);
  assert.ok(p);
  assert.ok(Math.abs(Math.hypot(p.x-c.cx,p.y-c.cy)-c.r)<1e-8);
});
test("quick line has no visible endpoint points",()=>{
  let m=createEmptyModel();
  m=addTemplateShape(m,"line");
  assert.equal(Object.values(m.segments)[0].lineType,"line");
  assert.equal(Object.values(m.points).filter(p=>!p.hidden).length,0);
});
test("parallel quick lines have no arrow constraint",()=>{
  let m=createEmptyModel();
  m=addTemplateShape(m,"parallel_lines");
  assert.equal(m.constraints.filter(c=>c.type==="parallel").length,0);
  assert.equal(Object.values(m.segments).every(s=>s.lineType==="line"),true);
});
test("right trapezoid has two right angles",()=>{
  let m=createEmptyModel();
  m=addTemplateShape(m,"right_trapezoid");
  assert.equal(Object.values(m.angles).filter(a=>a.rightAngle).length,2);
  assert.equal(m.constraints.some(c=>c.type==="parallel"),true);
});
