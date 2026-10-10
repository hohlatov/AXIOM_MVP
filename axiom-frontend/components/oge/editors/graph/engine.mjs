export function snapValue(value, step=1, threshold=0.16){
  const snapped=Math.round(value/step)*step;
  return Math.abs(value-snapped)<=threshold*step ? snapped : value;
}
export function quantizeValue(value,step=1){ return Math.round(value/step)*step; }

export function worldToScreen(x,y,view){
  return {x:view.width/2+(x-view.cx)*view.scale,y:view.height/2-(y-view.cy)*view.scale};
}
export function screenToWorld(px,py,view){
  return {x:view.cx+(px-view.width/2)/view.scale,y:view.cy-(py-view.height/2)/view.scale};
}

function solveLinear(A,b){
  const n=A.length,m=A.map((r,i)=>[...r,b[i]]);
  for(let i=0;i<n;i++){
    let pivot=i;
    for(let r=i+1;r<n;r++)if(Math.abs(m[r][i])>Math.abs(m[pivot][i]))pivot=r;
    [m[i],m[pivot]]=[m[pivot],m[i]];
    if(Math.abs(m[i][i])<1e-11)return null;
    const d=m[i][i];for(let c=i;c<=n;c++)m[i][c]/=d;
    for(let r=0;r<n;r++){if(r===i)continue;const f=m[r][i];for(let c=i;c<=n;c++)m[r][c]-=f*m[i][c]}
  }
  return m.map(r=>r[n]);
}
function polyFit(points,degree){
  if(!points||points.length<degree+1)return null;
  const A=Array.from({length:degree+1},()=>Array(degree+1).fill(0));
  const b=Array(degree+1).fill(0);
  for(let row=0;row<=degree;row++){
    for(let col=0;col<=degree;col++)A[row][col]=points.reduce((s,p)=>s+p.x**(row+col),0);
    b[row]=points.reduce((s,p)=>s+p.y*p.x**row,0);
  }
  return solveLinear(A,b);
}
function rmse(points,fn){
  return Math.sqrt(points.reduce((s,p)=>{const d=p.y-fn(p.x);return s+d*d},0)/points.length);
}

export function fitLine(points){
  if(!points||points.length<2)return null;
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
  const spanX=Math.max(...xs)-Math.min(...xs),spanY=Math.max(...ys)-Math.min(...ys);
  if(spanX<=Math.max(1e-9,spanY*.035)){
    const x=xs.reduce((s,v)=>s+v,0)/xs.length;
    const error=Math.sqrt(points.reduce((s,p)=>s+(p.x-x)**2,0)/points.length);
    return {type:"line",vertical:true,x,error};
  }
  const q=polyFit(points,1);if(!q)return null;
  const [b,a]=q;return {type:"line",vertical:false,a,b,error:rmse(points,x=>a*x+b)};
}
export function fitParabola(points){
  const q=polyFit(points,2);if(!q)return null;
  const [c,b,a]=q;return {type:"parabola",a,b,c,error:rmse(points,x=>a*x*x+b*x+c)};
}
export function fitCubic(points){
  const q=polyFit(points,3);if(!q)return null;
  const [d,c,b,a]=q;return {type:"cubic",a,b,c,d,error:rmse(points,x=>a*x*x*x+b*x*x+c*x+d)};
}
export function fitHyperbola(points){
  if(!points||points.length<5)return null;
  const minX=Math.min(...points.map(p=>p.x)),maxX=Math.max(...points.map(p=>p.x)),span=Math.max(maxX-minX,1);
  let best=null;
  for(let h=minX-span*.5;h<=maxX+span*.5;h+=span/100){
    const pts=points.filter(p=>Math.abs(p.x-h)>span*.035);if(pts.length<4)continue;
    const z=pts.map(p=>1/(p.x-h)),mz=z.reduce((s,x)=>s+x,0)/z.length,my=pts.reduce((s,p)=>s+p.y,0)/pts.length;
    let num=0,den=0;pts.forEach((p,i)=>{num+=(z[i]-mz)*(p.y-my);den+=(z[i]-mz)**2});
    if(Math.abs(den)<1e-10)continue;
    const a=num/den,k=my-a*mz,error=rmse(pts,x=>a/(x-h)+k);
    if(!best||error<best.error)best={type:"hyperbola",a,h,k,error};
  }
  return best;
}
export function fitSqrt(points){
  if(!points||points.length<4)return null;
  const minX=Math.min(...points.map(p=>p.x)),maxX=Math.max(...points.map(p=>p.x)),span=Math.max(maxX-minX,1);
  let best=null;
  // h cannot be to the right of any sampled x.
  for(let h=minX-span*.35;h<=minX+.02*span;h+=span/100){
    const pts=points.filter(p=>p.x>=h);if(pts.length<4)continue;
    const z=pts.map(p=>Math.sqrt(Math.max(0,p.x-h)));
    const mz=z.reduce((s,v)=>s+v,0)/z.length,my=pts.reduce((s,p)=>s+p.y,0)/pts.length;
    let num=0,den=0;pts.forEach((p,i)=>{num+=(z[i]-mz)*(p.y-my);den+=(z[i]-mz)**2});
    if(Math.abs(den)<1e-10)continue;
    const a=num/den,k=my-a*mz,error=rmse(pts,x=>a*Math.sqrt(Math.max(0,x-h))+k);
    if(!best||error<best.error)best={type:"sqrt",a,h,k,error};
  }
  return best;
}
export function curveValue(curve,x){
  if(!curve)return null;
  if(curve.type==="line"){if(curve.vertical)return null;return curve.a*x+curve.b;}
  if(curve.type==="parabola")return curve.a*x*x+curve.b*x+curve.c;
  if(curve.type==="cubic")return curve.a*x*x*x+curve.b*x*x+curve.c*x+curve.d;
  if(curve.type==="hyperbola"){if(Math.abs(x-curve.h)<1e-8)return null;return curve.a/(x-curve.h)+curve.k}
  if(curve.type==="sqrt"){if(x<curve.h)return null;return curve.a*Math.sqrt(x-curve.h)+curve.k}
  return null;
}
export function pointNearCurve(point,curve,tolerance=.28){
  const y=curveValue(curve,point.x);return y!==null&&Number.isFinite(y)&&Math.abs(y-point.y)<=tolerance;
}

export function fitCurveWithAnchors(stroke,anchors=[],preferred="auto"){
  const cleanAnchors=(anchors||[]).filter(p=>Number.isFinite(p.x)&&Number.isFinite(p.y));
  const uniqueX=new Set(cleanAnchors.map(p=>p.x.toFixed(8))).size;
  if(preferred==="line"&&cleanAnchors.length>=2)return fitLine(cleanAnchors);
  if(preferred==="parabola"&&cleanAnchors.length>=3&&uniqueX>=3)return fitParabola(cleanAnchors);
  if(preferred==="cubic"&&cleanAnchors.length>=4&&uniqueX>=4)return fitCubic(cleanAnchors);
  if(!cleanAnchors.length)return classifyStroke(stroke,preferred);
  const weighted=[...(stroke||[])];
  for(const p of cleanAnchors)for(let i=0;i<18;i++)weighted.push({...p});
  return classifyStroke(weighted,preferred);
}

export function classifyStroke(points,preferred="auto"){
  if(!points||points.length<3)return {type:"unknown",confidence:0};
  const spanX=Math.max(...points.map(p=>p.x))-Math.min(...points.map(p=>p.x));
  const spanY=Math.max(...points.map(p=>p.y))-Math.min(...points.map(p=>p.y));
  const span=Math.max(spanX,spanY,1e-6);
  const all={
    line:fitLine(points),parabola:fitParabola(points),cubic:fitCubic(points),
    hyperbola:fitHyperbola(points),sqrt:fitSqrt(points)
  };
  if(preferred!=="auto"&&all[preferred]){
    const r=all[preferred],score=r.error/span;
    return score<=.20?{...r,confidence:Math.max(0,1-score/.20)}:{type:"unknown",confidence:0};
  }
  const candidates=Object.values(all).filter(Boolean).map(r=>({...r,score:r.error/span})).sort((a,b)=>a.score-b.score);
  const best=candidates[0];
  if(!best||best.score>.11)return {type:"unknown",confidence:0};
  return {...best,confidence:Math.max(0,1-best.score/.11)};
}

export function makeLinearBranch(p1,p2,leftClosed=true,rightClosed=true){
  const dx=p2.x-p1.x,dy=p2.y-p1.y;
  if(Math.hypot(dx,dy)<1e-9)return null;
  if(Math.abs(dx)<1e-9)return {kind:"line",vertical:true,x:p1.x,yMin:Math.min(p1.y,p2.y),yMax:Math.max(p1.y,p2.y),leftClosed,rightClosed};
  const a=dy/dx,b=p1.y-a*p1.x;
  return {kind:"line",vertical:false,a,b,xMin:Math.min(p1.x,p2.x),xMax:Math.max(p1.x,p2.x),leftClosed,rightClosed};
}
export function makeConstantBranch(p1,p2,leftClosed=true,rightClosed=true){
  return {kind:"constant",y:(p1.y+p2.y)/2,xMin:Math.min(p1.x,p2.x),xMax:Math.max(p1.x,p2.x),leftClosed,rightClosed};
}
export function makeRayBranch(origin,through,direction="right",closed=true){
  const dx=through.x-origin.x,dy=through.y-origin.y;if(Math.hypot(dx,dy)<1e-9)return null;
  if(Math.abs(dx)<1e-9)return {kind:"ray",vertical:true,x:origin.x,originY:origin.y,direction:dy>=0?"up":"down",originClosed:closed};
  const a=dy/dx,b=origin.y-a*origin.x;
  return {kind:"ray",vertical:false,a,b,originX:origin.x,direction,originClosed:closed};
}
export function toggleBranchEndpoint(branch,side){
  if(branch.kind==="ray"&&side==="origin")return {...branch,originClosed:!branch.originClosed};
  if(side==="left")return {...branch,leftClosed:!branch.leftClosed};
  if(side==="right")return {...branch,rightClosed:!branch.rightClosed};
  return branch;
}

export function addCurveGap(curve,clickX,points,viewXMin=-10,viewXMax=10){
  const anchors=(points||[]).filter(p=>pointNearCurve(p,curve,.35)).map(p=>p.x).sort((a,b)=>a-b);
  if(!anchors.length)return null; // caller deletes entire curve
  const bounds=[viewXMin,...anchors,viewXMax].sort((a,b)=>a-b);
  let left=bounds[0],right=bounds[bounds.length-1];
  for(let i=0;i<bounds.length-1;i++){
    if(clickX>=bounds[i]&&clickX<=bounds[i+1]){left=bounds[i];right=bounds[i+1];break}
  }
  if(right-left<1e-6)return curve;
  return {...curve,gaps:[...(curve.gaps||[]),[left,right]]};
}
export function xInGap(curve,x){return (curve.gaps||[]).some(([a,b])=>x>Math.min(a,b)+1e-6&&x<Math.max(a,b)-1e-6)}

export function serializeGraph({points=[],curves=[],view,axes=[]}){
  return {version:4,view:{cx:view.cx,cy:view.cy,scale:view.scale},
    axes:(axes||[]).map(a=>({id:a.id,start:a.start,end:a.end,label:a.label||"",marks:a.marks||[]})),
    points:points.map(p=>({id:p.id,x:p.x,y:p.y,label:p.label??null,closed:p.closed!==false})),
    curves:curves.map(c=>{
      const common={id:c.id,type:c.type,label:c.label||null,line_style:c.lineStyle||"solid",label_offset:c.labelOffset||{dx:0,dy:0},gaps:c.gaps||[]};
      if(c.type==="piecewise")return {...common,branches:c.branches};
      if(c.type==="line")return c.vertical?{...common,vertical:true,x:c.x}:{...common,vertical:false,a:c.a,b:c.b};
      if(c.type==="parabola")return {...common,a:c.a,b:c.b,c:c.c};
      if(c.type==="cubic")return {...common,a:c.a,b:c.b,c:c.c,d:c.d};
      if(c.type==="hyperbola")return {...common,a:c.a,h:c.h,k:c.k};
      if(c.type==="sqrt")return {...common,a:c.a,h:c.h,k:c.k};
      return common;
    })};
}
