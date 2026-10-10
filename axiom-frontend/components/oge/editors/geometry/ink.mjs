const LABEL_CHARS = ['A','B','C','D','E','F','0','1','2','3','4','5','6','7','8','9'];

function dist(a,b){ return Math.hypot(a.x-b.x,a.y-b.y); }
function bboxOfPoints(points){
  const xs=points.map(p=>p.x), ys=points.map(p=>p.y);
  return {minX:Math.min(...xs),maxX:Math.max(...xs),minY:Math.min(...ys),maxY:Math.max(...ys)};
}
function bboxOfStrokes(strokes){ return bboxOfPoints(strokes.flat()); }
function centerOfBox(b){ return {x:(b.minX+b.maxX)/2,y:(b.minY+b.maxY)/2}; }
function sampleLine(a,b,n=12){ return Array.from({length:n},(_,i)=>({x:a[0]+(b[0]-a[0])*(i/(n-1)),y:a[1]+(b[1]-a[1])*(i/(n-1))})); }
function samplePolyline(points,nPer=8){
  const out=[]; for(let i=1;i<points.length;i++) out.push(...sampleLine(points[i-1],points[i],nPer)); return out;
}
function arc(cx,cy,rx,ry,start,end,n=24){ return Array.from({length:n},(_,i)=>{const t=start+(end-start)*(i/(n-1));return{x:cx+Math.cos(t)*rx,y:cy+Math.sin(t)*ry};}); }

const TEMPLATES = {
  A: [sampleLine([0.1,1],[0.5,0]), sampleLine([0.5,0],[0.9,1]), sampleLine([0.28,0.58],[0.72,0.58])],
  B: [sampleLine([0.15,0],[0.15,1]), [...arc(0.18,0.26,0.42,0.26,-Math.PI/2,Math.PI/2), ...arc(0.18,0.75,0.46,0.25,-Math.PI/2,Math.PI/2)]],
  C: [arc(0.55,0.5,0.42,0.48,0.28*Math.PI,1.72*Math.PI)],
  D: [sampleLine([0.15,0],[0.15,1]), arc(0.16,0.5,0.62,0.5,-Math.PI/2,Math.PI/2)],
  E: [sampleLine([0.18,0],[0.18,1]), sampleLine([0.18,0],[0.9,0]), sampleLine([0.18,0.5],[0.72,0.5]), sampleLine([0.18,1],[0.9,1])],
  F: [sampleLine([0.18,0],[0.18,1]), sampleLine([0.18,0],[0.9,0]), sampleLine([0.18,0.48],[0.72,0.48])],
  '0': [arc(0.5,0.5,0.4,0.48,0,Math.PI*2,32)],
  '1': [samplePolyline([[0.30,0.22],[0.52,0],[0.52,1]],10), sampleLine([0.28,1],[0.76,1])],
  '2': [[...arc(0.46,0.28,0.34,0.28,Math.PI,Math.PI*2,18), ...samplePolyline([[0.8,0.28],[0.15,1],[0.85,1]],12)]],
  '3': [[...arc(0.34,0.25,0.42,0.25,-Math.PI/2,Math.PI/2,18), ...arc(0.34,0.75,0.42,0.25,-Math.PI/2,Math.PI/2,18)]],
  '4': [sampleLine([0.72,0],[0.72,1]), samplePolyline([[0.68,0],[0.12,0.62],[0.9,0.62]],10)],
  '5': [samplePolyline([[0.82,0],[0.18,0],[0.18,0.48],[0.60,0.48]],10), arc(0.52,0.72,0.34,0.27,-Math.PI/2,Math.PI*1.05,20)],
  '6': [[...arc(0.53,0.70,0.34,0.28,0,Math.PI*2,24), ...samplePolyline([[0.20,0.72],[0.28,0.22],[0.62,0.02],[0.82,0.18]],8)]],
  '7': [samplePolyline([[0.12,0],[0.88,0],[0.34,1]],12)],
  '8': [arc(0.5,0.26,0.30,0.24,0,Math.PI*2,20), arc(0.5,0.75,0.35,0.25,0,Math.PI*2,20)],
  '9': [[...arc(0.48,0.28,0.34,0.28,0,Math.PI*2,24), ...samplePolyline([[0.80,0.28],[0.70,0.78],[0.40,1.0]],8)]]
};

function resampleCloud(strokes, target=72){
  const points = strokes.flat();
  if(points.length===0) return [];
  const box=bboxOfPoints(points); const w=Math.max(1,box.maxX-box.minX), h=Math.max(1,box.maxY-box.minY);
  const normalized=points.map(p=>({x:(p.x-box.minX)/w,y:(p.y-box.minY)/h}));
  if(normalized.length<=target) return normalized;
  const step=(normalized.length-1)/(target-1);
  return Array.from({length:target},(_,i)=>normalized[Math.round(i*step)]);
}
function cloudDistance(a,b){
  const nearest=(p,cloud)=>Math.min(...cloud.map(q=>dist(p,q)));
  const d1=a.reduce((s,p)=>s+nearest(p,b),0)/Math.max(1,a.length);
  const d2=b.reduce((s,p)=>s+nearest(p,a),0)/Math.max(1,b.length);
  return (d1+d2)/2;
}
function strokeCountPenalty(actual, expected){ return Math.min(0.24, Math.abs(actual-expected)*0.035); }
function recognizeGlyph(strokes, allowedChars=LABEL_CHARS){
  const cloud=resampleCloud(strokes);
  if(cloud.length<2) return null;
  let best=null;
  for(const ch of allowedChars){
    const template=TEMPLATES[ch];
    const score=cloudDistance(cloud,resampleCloud(template))+strokeCountPenalty(strokes.length,template.length);
    if(!best||score<best.score) best={text:ch,score};
  }
  if(!best) return null;
  return {...best, confidence:Math.max(0,Math.min(1,1-best.score/0.42))};
}

function splitGlyphs(strokes){
  if(strokes.length<=1) return [strokes];
  const items=strokes.map((s,i)=>({i,box:bboxOfPoints(s),stroke:s})).sort((a,b)=>a.box.minX-b.box.minX);
  const all=bboxOfStrokes(strokes); const totalW=Math.max(1,all.maxX-all.minX);
  const groups=[];
  for(const item of items){
    const last=groups[groups.length-1];
    if(!last){ groups.push([item]); continue; }
    const lastBox=bboxOfStrokes(last.map(x=>x.stroke));
    const gap=item.box.minX-lastBox.maxX;
    if(gap>Math.max(7,totalW*0.10)) groups.push([item]); else last.push(item);
  }
  return groups.map(g=>g.map(x=>x.stroke));
}

export function recognizeInkText(strokes, allowedChars=LABEL_CHARS){
  if(!strokes?.length) return null;
  const glyphs=splitGlyphs(strokes);
  const results=glyphs.map((g)=>recognizeGlyph(g, allowedChars));
  if(results.some(x=>!x)) return null;
  const text=results.map(x=>x.text).join('');
  const confidence=results.reduce((s,x)=>s+x.confidence,0)/results.length;
  return {text,confidence,glyphs:results};
}

function pointToSegmentDistance(p,a,b){
  const dx=b.x-a.x,dy=b.y-a.y; const denom=dx*dx+dy*dy||1;
  const t=Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/denom));
  return dist(p,{x:a.x+t*dx,y:a.y+t*dy});
}
function incidentSegments(model,pointId){ return Object.values(model.segments).filter(s=>s.from===pointId||s.to===pointId); }

export function inferInkTarget(model,strokes){
  if(!strokes?.length) return null;
  const box=bboxOfStrokes(strokes); const center=centerOfBox(box);
  let pointBest=null;
  for(const p of Object.values(model.points)){
    const d=dist(center,p); if(d<=42 && (!pointBest||d<pointBest.distance)) pointBest={type:'point',id:p.id,distance:d};
  }
  if(pointBest) return pointBest;

  let segmentBest=null;
  for(const s of Object.values(model.segments)){
    const a=model.points[s.from],b=model.points[s.to]; const d=pointToSegmentDistance(center,a,b);
    const mid={x:(a.x+b.x)/2,y:(a.y+b.y)/2};
    const endPenalty=Math.min(dist(center,a),dist(center,b))<52?18:0;
    const score=d+endPenalty+dist(center,mid)*0.025;
    if(d<=52 && (!segmentBest||score<segmentBest.score)) segmentBest={type:'segment',id:s.id,distance:d,score};
  }

  let angleBest=null;
  for(const p of Object.values(model.points)){
    if(incidentSegments(model,p.id).length!==2) continue;
    const d=dist(center,p);
    if(d>=30&&d<=82&&(!angleBest||d<angleBest.distance)) angleBest={type:'angle',id:p.id,distance:d};
  }
  if(angleBest && (!segmentBest || angleBest.distance+8<segmentBest.score)) return angleBest;
  return segmentBest || angleBest;
}

export function interpretInk(model,strokes){
  const target=inferInkTarget(model,strokes);
  if(!target) return null;
  const allowed = target.type === 'point' ? ['A','B','C','D','E','F'] : ['0','1','2','3','4','5','6','7','8','9'];
  const recognition=recognizeInkText(strokes, allowed);
  if(!recognition) return null;
  let role='unknown';
  if(target.type==='point') role='point_label';
  else if(target.type==='segment') role='segment_length';
  else if(target.type==='angle') role='angle_measure';
  const valid = role==='point_label' ? /^[A-F]$/.test(recognition.text) : /^\d{1,3}$/.test(recognition.text);
  return {...recognition,target,role,valid};
}

export function inkBounds(strokes){ return strokes?.length ? bboxOfStrokes(strokes) : null; }
