// Обои Валентины (frontend/src/theme/wallpapers.mjs, коммит bf6a585) без правок рисунков — чтобы её обновления переносились
// диффом. Цены и уровни здесь не действуют: их держит сервер (axiom-backend/app/core/game_catalog.py).
// Готовые обои приложения: SVG 1600×1000, растягиваются на весь экран (slice). Сверху приложение кладёт затемнение
// и размытие, текст — на полупрозрачных карточках, поэтому обои спокойные: мягкие свечения, тонкие линии, зерно.
// Без зависимостей и DOM; рисунки собираются при импорте (детерминированно).
const W=1600,H=1000;
const svg=(defs,body)=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice" width="100%" height="100%"><defs>${defs}</defs>${body}</svg>`;
const fill=f=>`<rect width="${W}" height="${H}" fill="${f}"/>`;
const r2=v=>Math.round(v);
// мягкое пятно света: радиальный градиент с плавным спадом
const glow=(id,c,o)=>`<radialGradient id="${id}"><stop offset="0" stop-color="${c}" stop-opacity="${o}"/><stop offset=".5" stop-color="${c}" stop-opacity="${+(o*.42).toFixed(3)}"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></radialGradient>`;
const blob=(id,cx,cy,rx,ry=rx,rot=0)=>`<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="url(#${id})"${rot?` transform="rotate(${rot} ${cx} ${cy})"`:''}/>`;
const lin=(id,stops,x2=0,y2=1,x1=0,y1=0)=>`<linearGradient id="${id}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}">${stops.map(([o,c,a=1])=>`<stop offset="${o}" stop-color="${c}"${a<1?` stop-opacity="${a}"`:''}/>`).join('')}</linearGradient>`;
// зерно: светлое (на тёмных обоях) или тёмное (на светлых)
const grainDef=(o,dark=false)=>`<filter id="n" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 ${dark?0:1} 0 0 0 0 ${dark?0:1} 0 0 0 0 ${dark?0:1} 0 0 0 ${o} 0"/></filter>`;
const grain=`<rect width="${W}" height="${H}" filter="url(#n)"/>`;
const vignetteDef=(o=.5)=>`<radialGradient id="v" r=".78"><stop offset=".5" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="${o}"/></radialGradient>`;
const vignette=fill('url(#v)');
function rng(seed){return()=>{seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
// гладкая замкнутая кривая через точки (квадратичные сплайны через середины)
function closed(points){
  const mid=(a,b)=>[r2((a[0]+b[0])/2),r2((a[1]+b[1])/2)],n=points.length;
  let d=`M${mid(points[n-1],points[0]).join(' ')}`;
  for(let i=0;i<n;i++){const p=points[i],m=mid(p,points[(i+1)%n]);d+=`Q${r2(p[0])} ${r2(p[1])} ${m[0]} ${m[1]}`}
  return d+'Z';
}

// --- «Топография»: изолинии нескольких «холмов» -----------------------------------------------------------
function contours(){
  const rand=rng(7),hills=[[420,330,11],[1210,640,10],[1390,130,5],[150,890,5]];
  let d='';
  for(const [cx,cy,rings] of hills){
    const k=14,phase=Array.from({length:3},()=>rand()*6.28),amp=[.16,.09,.05];
    for(let j=1;j<=rings;j++){
      const R=30+j*34,pts=[];
      for(let i=0;i<k;i++){
        const a=i/k*6.2832,w=1+amp[0]*Math.sin(2*a+phase[0]+j*.07)+amp[1]*Math.sin(3*a+phase[1]-j*.05)+amp[2]*Math.sin(5*a+phase[2]);
        pts.push([cx+R*w*Math.cos(a)*1.25,cy+R*w*Math.sin(a)]);
      }
      d+=closed(pts);
    }
  }
  return d;
}

// --- «Волны»: пучок тонких плавных линий ----------------------------------------------------------------------
function waveLines(){
  let d='';
  for(let i=0;i<30;i++){
    const y=330+i*13,a=150+i*4,s=i*9;
    d+=`M-60 ${y+120}C${380+s} ${y-a} ${700-s} ${y+a+60} ${1020} ${y-10}S${1460+s} ${y-a+40} 1680 ${y-160+i*3}`;
  }
  return d;
}

// --- «Формулы»: графики функций и чертёж на «миллиметровке» ---------------------------------------------------
function plot(f,x0,x1,ox,oy,sx,sy,step=12){
  let d='';
  for(let x=x0;x<=x1+1e-9;x+=step/sx){const X=r2(ox+x*sx),Y=r2(oy-f(x)*sy);if(Y<-60||Y>H+60){continue}d+=`${d?'L':'M'}${X} ${Y}`}
  return d;
}

// --- «Космос»: звёзды точками (нулевые отрезки с круглыми концами) ---------------------------------------------
function stars(seed,count,w){
  const rand=rng(seed);let d='';
  for(let i=0;i<count;i++)d+=`M${r2(rand()*W)} ${r2(rand()*H)}h.1`;
  return `<path d="${d}" stroke="#fff" stroke-width="${w[0]}" stroke-opacity="${w[1]}" stroke-linecap="round"/>`;
}

// --- «Синтвейв»: солнце с прорезями и перспективная сетка -----------------------------------------------------
function synthGrid(){
  const hz=640,vx=800;let d='';
  for(let i=1;i<=11;i++){const y=r2(hz+Math.pow(i/11,2.1)*(H-hz+40));d+=`M0 ${y}H${W}`}
  for(let i=-14;i<=14;i++)d+=`M${vx+i*14} ${hz}L${vx+i*190} ${H+40}`;
  return d;
}
function sunBars(){let s='';for(let i=0;i<7;i++){const y=575+i*26+i*i*1.6,h=3+i*2.2;s+=`<rect x="500" y="${r2(y)}" width="600" height="${+h.toFixed(1)}" fill="#000"/>`}return s}

// --- «Аврора»: шторы сияния (полоса с размытием + вертикальные лучи) -----------------------------------------------
const edge=(yb,amp,ph)=>x=>yb+amp*Math.sin(x/270+ph)+amp*.45*Math.sin(x/115+2*ph);
function curtain(yb,amp,h,ph,g,o){
  const bottom=edge(yb,amp,ph),top=x=>bottom(x)-h-h*.35*Math.sin(x/330+1.3*ph);
  let d='';
  for(let x=-100;x<=1700;x+=50)d+=`${d?'L':'M'}${x} ${r2(bottom(x))}`;
  for(let x=1700;x>=-100;x-=50)d+=`L${x} ${r2(top(x))}`;
  return `<path d="${d}Z" fill="url(#${g})" opacity="${o}"/>`;
}
function rays(yb,amp,h,ph,seed){
  const bottom=edge(yb,amp,ph),rand=rng(seed);let d='';
  for(let x=-60;x<=1660;x+=11+rand()*9){const y=bottom(x);d+=`M${r2(x)} ${r2(y)}v-${r2(h*(.45+rand()*.75))}`}
  return d;
}

// --- «Призма»: стеклянные грани и лучи ---------------------------------------------------------------------------
const facet=(pts,g,o)=>`<path d="M${pts.map(p=>p.join(' ')).join('L')}Z" fill="url(#${g})" opacity="${o}"/>`;

const DATA=[
  // бесплатные тёмные
  {id:'wall.graphite',title:'Графит',price:0,level:1,tone:'dark',svg:svg(
    glow('a','#7c5cff',.32)+glow('b','#94a3b8',.2)+glow('c','#22d3ee',.08)+grainDef(.09)+vignetteDef(.55),
    fill('#0b0b0f')+blob('a',260,120,820,560)+blob('b',1420,960,900,560)+blob('c',1180,300,520,380)+grain+vignette)},
  {id:'wall.midnight',title:'Полночь',price:0,level:1,tone:'dark',svg:svg(
    glow('a','#1e40af',.75)+glow('b','#5b21b6',.6)+glow('c','#0ea5e9',.16)+glow('d','#020617',.9)+grainDef(.08)+vignetteDef(.5),
    fill('#050816')+blob('a',1280,160,980,700,-12)+blob('b',220,900,980,640,8)+blob('c',780,520,560,360)+blob('d',760,470,520,300)+grain+vignette)},
  {id:'wall.grid',title:'Сетка',price:0,level:1,tone:'dark',svg:svg(
    `<pattern id="p" width="50" height="50" patternUnits="userSpaceOnUse"><path d="M50 0H0V50" fill="none" stroke="#fff" stroke-opacity=".16"/></pattern>`
    +`<radialGradient id="f" cx=".5" cy=".2" r=".75"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient><mask id="m"><rect width="${W}" height="${H}" fill="url(#f)"/></mask>`
    +glow('a','#7c5cff',.42)+glow('b','#2563eb',.18)+grainDef(.07)+vignetteDef(.6),
    fill('#08080b')+blob('a',800,-40,980,520)+blob('b',800,1100,900,380)+`<rect width="${W}" height="${H}" fill="url(#p)" mask="url(#m)"/>`+grain+vignette)},
  {id:'wall.topo',title:'Топография',price:0,level:1,tone:'dark',svg:svg(
    glow('a','#14b8a6',.16)+glow('b','#7c5cff',.18)+grainDef(.08)+vignetteDef(.55),
    fill('#0b0f14')+blob('a',300,820,760,520)+blob('b',1300,200,760,520)+`<path d="${contours()}" fill="none" stroke="#cbd5e1" stroke-opacity=".14" stroke-width="1.3"/>`+grain+vignette)},
  // платные тёмные
  {id:'wall.waves',title:'Волны',price:150,level:1,tone:'dark',svg:svg(
    lin('l',[[0,'#7c5cff',0],[.3,'#7c5cff',.9],[.65,'#22d3ee',.8],[1,'#22d3ee',0]],1,0)+glow('a','#6d28d9',.32)+glow('b','#0891b2',.18)+grainDef(.08)+vignetteDef(.6),
    fill('#07080f')+blob('a',620,520,900,420,-14)+blob('b',1250,380,640,380)+`<path d="${waveLines()}" fill="none" stroke="url(#l)" stroke-opacity=".6" stroke-width="1.2"/>`+grain+vignette)},
  {id:'wall.formulas',title:'Формулы',price:200,level:2,tone:'dark',svg:svg(
    `<pattern id="p" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="#fff" stroke-opacity=".035"/></pattern>`+glow('a','#7c5cff',.18)+glow('b','#0ea5e9',.1)+grainDef(.08)+vignetteDef(.6),
    fill('#0c1016')+fill('url(#p)')+blob('a',240,160,760,520)+blob('b',1350,850,700,480)
    +`<g fill="none" stroke="#e2e8f0" stroke-linecap="round" stroke-linejoin="round">`
    +`<path d="M80 520H1520M760 60V960" stroke-opacity=".12" stroke-width="1.2"/>`
    +`<path d="${[...Array(29)].map((_,i)=>`M${80+i*50} 514V526`).join('')}${[...Array(18)].map((_,i)=>`M754 ${70+i*50}H766`).join('')}" stroke-opacity=".1"/>`
    +`<path d="${plot(Math.sin,-6.9,6.9,760,520,100,110)}" stroke="#a78bfa" stroke-opacity=".3" stroke-width="1.6"/>`
    +`<path d="${plot(x=>x*x/2-2,-3.4,3.4,760,520,100,100)}" stroke-opacity=".2" stroke-width="1.5"/>`
    +`<path d="${plot(x=>Math.exp(x/1.6)-1,-6,3.6,760,520,100,100)}" stroke="#67e8f9" stroke-opacity=".22" stroke-width="1.5"/>`
    +`<path d="${plot(x=>2/x,.32,7,760,520,100,100,8)}${plot(x=>2/x,-7,-.32,760,520,100,100,8)}" stroke-opacity=".14" stroke-width="1.3"/>`
    +`<circle cx="1290" cy="230" r="120" stroke-opacity=".14" stroke-width="1.3"/><path d="M1150 435L1480 104M1290 230L1374.9 315.1" stroke-opacity=".12" stroke-width="1.2" stroke-dasharray="6 7"/>`
    +`<path d="M170 860L470 860L330 640Z M330 640V860" stroke-opacity=".14" stroke-width="1.3"/><path d="M330 846h14v14" stroke-opacity=".14"/>`
    +`</g>`+grain+vignette)},
  {id:'wall.neon',title:'Неон',price:250,level:3,tone:'dark',svg:svg(
    glow('a','#ec4899',.55)+glow('b','#06b6d4',.45)+glow('c','#7c3aed',.6)+glow('d','#1d4ed8',.35)+grainDef(.1)+vignetteDef(.6),
    fill('#09060f')+blob('c',1150,160,980,700,-20)+blob('a',330,280,1000,700,18)+blob('b',1320,860,1060,700,-10)+blob('d',240,960,960,600)+grain+vignette)},
  {id:'wall.aurora',title:'Аврора',price:400,level:5,tone:'dark',svg:svg(
    lin('s',[[0,'#02040a'],[1,'#031417']])+lin('g1',[[0,'#6ee7b7',.7],[.2,'#34d399',.45],[.6,'#2dd4bf',.14],[1,'#818cf8',0]],0,0,0,1)
    +lin('g2',[[0,'#5eead4',.5],[.3,'#22d3ee',.25],[1,'#a78bfa',0]],0,0,0,1)
    +`<linearGradient id="r" gradientUnits="userSpaceOnUse" x1="0" y1="700" x2="0" y2="140"><stop offset="0" stop-color="#a7f3d0" stop-opacity=".34"/><stop offset=".4" stop-color="#5eead4" stop-opacity=".13"/><stop offset="1" stop-color="#a78bfa" stop-opacity="0"/></linearGradient>`
    +`<filter id="b" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="16"/></filter><filter id="b2"><feGaussianBlur stdDeviation="3.6"/></filter>`+glow('h','#10b981',.11)+grainDef(.08)+vignetteDef(.55),
    fill('url(#s)')+stars(11,110,[1.5,.45])+blob('h',820,760,1100,300)
    +`<g filter="url(#b)">${curtain(430,60,230,1.7,'g2',.8)}${curtain(590,80,320,.3,'g1',1)}</g>`
    +`<path d="${rays(590,80,320,.3,7)}${rays(430,60,230,1.7,11)}" stroke="url(#r)" stroke-width="3" filter="url(#b2)"/>`+grain+vignette)},
  {id:'wall.prism',title:'Призма',price:500,level:6,tone:'dark',svg:svg(
    lin('w',[[0,'#ffffff',.5],[1,'#ffffff',0]],1,1)+lin('p',[[0,'#a78bfa',.55],[1,'#a78bfa',0]],1,1)+lin('c',[[0,'#38bdf8',.5],[1,'#38bdf8',0]],0,1,1,0)+lin('k',[[0,'#f472b6',.45],[1,'#f472b6',0]],1,0,0,1)
    +lin('r',[[0,'#fff',.22],[1,'#fff',0]],1,1)+glow('a','#6d28d9',.35)+grainDef(.09)+vignetteDef(.6),
    fill('#08080d')+blob('a',900,420,900,560)
    +facet([[620,-40],[1180,-40],[860,520]],'p',.6)+facet([[860,520],[1180,-40],[1420,380]],'w',.12)+facet([[860,520],[1420,380],[1120,1040]],'c',.45)
    +facet([[300,1040],[860,520],[1120,1040]],'k',.4)+facet([[-40,420],[620,-40],[860,520]],'w',.07)+facet([[-40,420],[860,520],[300,1040]],'p',.25)
    +`<path d="M860 520L1180 -40M860 520L1420 380M860 520L1120 1040M860 520L300 1040M860 520L620 -40M860 520L-40 420" stroke="#fff" stroke-opacity=".14" stroke-width="1.2"/>`
    +`<path d="M-80 120L1700 610L1700 650L-80 190Z" fill="url(#r)" opacity=".5"/>`+grain+vignette)},
  {id:'wall.synthwave',title:'Синтвейв',price:600,level:8,tone:'dark',svg:svg(
    lin('s',[[0,'#07020f'],[.55,'#1c0830'],[.64,'#3a0d45'],[.64,'#07020f'],[1,'#0b0314']])+lin('u',[[0,'#fcd34d'],[.5,'#fb7185'],[1,'#c026d3']])
    +`<mask id="m"><rect width="${W}" height="${H}" fill="#fff"/>${sunBars()}</mask>`+lin('fl',[[0,'#e879f9',.55],[1,'#e879f9',.12]])
    +glow('a','#c026d3',.34)+glow('b','#f59e0b',.1)+grainDef(.1)+vignetteDef(.55),
    fill('url(#s)')+stars(5,70,[1.5,.4])+blob('a',800,640,900,260)+blob('b',800,470,420,320)
    +`<circle cx="800" cy="470" r="230" fill="url(#u)" opacity=".46" mask="url(#m)"/><rect x="0" y="640" width="${W}" height="${H-640}" fill="#07020f" opacity=".55"/>`
    +`<path d="${synthGrid()}" stroke="url(#fl)" stroke-width="1.4"/>`+`<path d="M0 640H${W}" stroke="#f0abfc" stroke-opacity=".5" stroke-width="1.5"/>`+grain+vignette)},
  {id:'wall.cosmos',title:'Космос',price:900,level:12,tone:'dark',svg:svg(
    glow('a','#7c3aed',.5)+glow('b','#db2777',.32)+glow('c','#0ea5e9',.28)+glow('d','#f0abfc',.2)+glow('e','#ffffff',.85)+grainDef(.08)+vignetteDef(.5),
    fill('#04030a')+blob('a',980,420,760,330,-24)+blob('b',700,560,560,230,-20)+blob('c',1180,300,520,220,-28)+blob('d',860,470,360,120,-22)
    +stars(3,170,[1.4,.5])+stars(4,60,[2.2,.7])+stars(9,14,[3.2,.9])+blob('e',330,240,10)+blob('e',1420,780,8)+blob('e',1030,380,7)+grain+vignette)},
  // светлые
  {id:'wall.fog',title:'Туман',price:0,level:1,tone:'light',svg:svg(
    glow('a','#c4b5fd',.55)+glow('b','#bfdbfe',.6)+glow('c','#fbcfe8',.4)+grainDef(.05,true),
    fill('#eef0f6')+blob('a',300,200,820,560)+blob('b',1340,780,900,600)+blob('c',1250,150,560,380)+grain)},
  {id:'wall.paper',title:'Бумага',price:100,level:1,tone:'light',svg:svg(
    `<pattern id="p" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="#475569" stroke-opacity=".07"/></pattern>`+glow('a','#ffffff',.8)+grainDef(.07,true),
    fill('#f4f2ec')+fill('url(#p)')+blob('a',800,420,900,560)+grain)},
  {id:'wall.dawn',title:'Рассвет',price:200,level:2,tone:'light',svg:svg(
    lin('s',[[0,'#fde7dc'],[.55,'#f3e3f7'],[1,'#e2e6ff']],1,1)+glow('a','#fdba74',.45)+glow('b','#c4b5fd',.5)+glow('c','#f9a8d4',.35)+grainDef(.05,true),
    fill('url(#s)')+blob('a',260,860,820,520)+blob('b',1360,220,820,560)+blob('c',820,560,600,360)+grain)},
];

export const WALLPAPERS=DATA;
export const DEFAULT_WALLPAPER='wall.midnight';
export function wallpaperUrl(item){
  const found=typeof item==='string'?WALLPAPERS.find(w=>w.id===item):item;
  return `url("data:image/svg+xml,${encodeURIComponent((found||WALLPAPERS.find(w=>w.id===DEFAULT_WALLPAPER)).svg)}")`;
}
