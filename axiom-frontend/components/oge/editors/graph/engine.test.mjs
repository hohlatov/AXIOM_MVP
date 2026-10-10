import test from "node:test";
import assert from "node:assert/strict";
import {
  quantizeValue,fitLine,fitParabola,fitCubic,fitHyperbola,fitSqrt,classifyStroke,
  makeLinearBranch,makeConstantBranch,makeRayBranch,toggleBranchEndpoint,
  addCurveGap,xInGap,serializeGraph,fitCurveWithAnchors
} from "./engine.mjs";

test("snap to integer and half",()=>{assert.equal(quantizeValue(2.24,.5),2);assert.equal(quantizeValue(2.27,.5),2.5);assert.equal(quantizeValue(2.6,1),3)});
test("line",()=>{const r=fitLine([-2,-1,0,1,2].map(x=>({x,y:2*x+1})));assert.ok(Math.abs(r.a-2)<1e-8)});
test("parabola",()=>{const r=fitParabola([-2,-1,0,1,2].map(x=>({x,y:x*x-2*x+1})));assert.ok(Math.abs(r.a-1)<1e-8)});
test("cubic",()=>{const pts=[];for(let x=-2;x<=2;x+=.2)pts.push({x,y:2*x**3-x+4});const r=fitCubic(pts);assert.ok(Math.abs(r.a-2)<1e-7);assert.ok(Math.abs(r.c+1)<1e-7)});
test("hyperbola shifted",()=>{const pts=[];for(let x=-4;x<=6;x+=.2){if(Math.abs(x-1)>.35)pts.push({x,y:3/(x-1)+2})}const r=fitHyperbola(pts);assert.ok(r);assert.ok(Math.abs(r.h-1)<.2)});
test("sqrt shifted",()=>{const pts=[];for(let x=1;x<=8;x+=.15)pts.push({x,y:2*Math.sqrt(x-1)-3});const r=fitSqrt(pts);assert.ok(r);assert.ok(Math.abs(r.h-1)<.2);assert.ok(Math.abs(r.a-2)<.25)});
test("explicit cubic classification",()=>{const pts=[];for(let x=-2;x<=2;x+=.1)pts.push({x,y:x**3});assert.equal(classifyStroke(pts,"cubic").type,"cubic")});
test("explicit sqrt classification",()=>{const pts=[];for(let x=0;x<=6;x+=.1)pts.push({x,y:Math.sqrt(x)});assert.equal(classifyStroke(pts,"sqrt").type,"sqrt")});
test("linear piece",()=>assert.equal(makeLinearBranch({x:0,y:0},{x:2,y:2}).a,1));
test("constant piece",()=>assert.equal(makeConstantBranch({x:0,y:3},{x:2,y:3}).y,3));
test("ray toggle",()=>{const r=makeRayBranch({x:1,y:2},{x:3,y:4},"right",true);assert.equal(toggleBranchEndpoint(r,"origin").originClosed,false)});
test("eraser makes bounded gap using graph points",()=>{
  const c={id:"c",type:"parabola",a:1,b:0,c:0,gaps:[]};
  const p=[{x:-2,y:4},{x:1,y:1},{x:4,y:16}];
  const changed=addCurveGap(c,0,p,-6,6);
  assert.deepEqual(changed.gaps[0],[-2,1]);
  assert.equal(xInGap(changed,0),true);assert.equal(xInGap(changed,2),false);
});
test("eraser without anchors requests whole delete",()=>assert.equal(addCurveGap({type:"line",a:1,b:0},0,[],-5,5),null));
test("serialize style label cubic",()=>{
  const o=serializeGraph({points:[],curves:[{id:"c",type:"cubic",a:1,b:0,c:0,d:0,label:"f",lineStyle:"dashed"}],view:{cx:0,cy:0,scale:40}});
  assert.equal(o.curves[0].label,"f");assert.equal(o.curves[0].line_style,"dashed");
});
test("serialize preserves draggable label offset",()=>{
  const o=serializeGraph({points:[],curves:[{id:"c",type:"line",a:1,b:0,label:"f",labelOffset:{dx:24,dy:-18}}],view:{cx:0,cy:0,scale:40}});
  assert.deepEqual(o.curves[0].label_offset,{dx:24,dy:-18});
});

test("vertical line is recognized",()=>{
  const pts=[{x:2,y:-3},{x:2,y:-1},{x:2,y:2},{x:2,y:5}];
  const r=fitLine(pts);
  assert.equal(r.vertical,true);
  assert.ok(Math.abs(r.x-2)<1e-8);
});
test("line snaps exactly through two placed anchor points",()=>{
  const stroke=[{x:-2.1,y:-1.8},{x:0,y:.1},{x:2.2,y:2.0}];
  const anchors=[{x:-2,y:-2},{x:2,y:2}];
  const r=fitCurveWithAnchors(stroke,anchors,"line");
  assert.ok(Math.abs(r.a-1)<1e-8);
  assert.ok(Math.abs(r.b)<1e-8);
});
test("parabola uses three placed anchor points",()=>{
  const stroke=[{x:-2,y:4.2},{x:0,y:.1},{x:2,y:4.1}];
  const anchors=[{x:-2,y:4},{x:0,y:0},{x:2,y:4}];
  const r=fitCurveWithAnchors(stroke,anchors,"parabola");
  assert.ok(Math.abs(r.a-1)<1e-8);
  assert.ok(Math.abs(r.b)<1e-8);
  assert.ok(Math.abs(r.c)<1e-8);
});
test("vertical segment and ray can be created",()=>{
  const seg=makeLinearBranch({x:3,y:-2},{x:3,y:5});
  assert.equal(seg.vertical,true);assert.equal(seg.x,3);
  const ray=makeRayBranch({x:-1,y:0},{x:-1,y:4},"right",true);
  assert.equal(ray.vertical,true);assert.equal(ray.direction,"up");
});
