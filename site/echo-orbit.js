/* Native 3D logo, its silhouette extracted from the project's original artwork.
   No remote assets, API calls or model-provider logos. */
(()=>{'use strict';
 const root=document.querySelector('.echo-orbit-scene');if(!root)return;
 const stage=root.closest('.experience-stage'),photograph=stage?.querySelector('img.main-photo');
 if(stage&&photograph&&!stage.querySelector('.echo-photo-extension')){const backdrop=photograph.cloneNode(false);backdrop.className='echo-photo-extension';backdrop.alt='';backdrop.setAttribute('aria-hidden','true');backdrop.draggable=false;stage.prepend(backdrop)}

 const bg=root.querySelector('.echo-orbit-space'),surface=root.querySelector('.echo-orbit-logo'),ctx=bg.getContext('2d');
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const items=[...root.querySelectorAll('.echo-orbit-label')];let visible=true,raf=0,last=0,clock=0,w=600,h=500,dpr=1,rx=-.08,ry=-.18,targetX=rx,targetY=ry,drag=null,moved=false,picked=-1,mesh=null,fallbackArt=null;
 let scattered=null,orbitBoxes=[],orbitPlan=null,orbitDistance=0,orbitSpeed=0;
 const choreographySeed=Math.random()*10000;
 if(!root.querySelector('.echo-lens-scan')){const scan=document.createElement('span');scan.className='echo-lens-scan';scan.setAttribute('aria-hidden','true');root.prepend(scan)}
 const gl=surface.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:false});
 const active=()=>visible&&!document.hidden&&!reduced.matches;
 const stars=Array.from({length:36},(_,i)=>({x:((i*73+19)%997)/997,y:((i*137+61)%991)/991,r:.4+(i%3)*.25}));
 const tracks=[{x:.29,y:.24,tilt:-.14,color:'186,135,255'},{x:.39,y:.46,tilt:.10,color:'116,217,239'},{x:.46,y:.42,tilt:-.05,color:'214,163,255'}];
 const slots=[[0,-Math.PI/2],[1,-.85],[2,-.30],[2,.30],[1,.85],[0,Math.PI/2],[1,2.18],[2,3.00],[2,3.44],[1,3.80]];
 function orbitPoint(track,a){const t=tracks[track],radius=Math.min(w*t.x,w*.5-(w<480?38:80)),x=Math.cos(a)*radius,y=Math.sin(a)*Math.min(h,w<480?350:410)*t.y;return {x:w*.5+x*Math.cos(t.tilt)-y*Math.sin(t.tilt),y:h*.5+x*Math.sin(t.tilt)+y*Math.cos(t.tilt),k:1,z:Math.sin(a),a,r:track}}
 function drawSpace(){
  ctx.clearRect(0,0,w,h);
  const halo=ctx.createRadialGradient(w*.5,h*.5,8,w*.5,h*.5,w*.38);halo.addColorStop(0,'rgba(172,105,255,.08)');halo.addColorStop(.45,'rgba(123,86,207,.025)');halo.addColorStop(1,'rgba(120,80,220,0)');ctx.fillStyle=halo;ctx.fillRect(0,0,w,h);
  for(const s of stars){if(Math.hypot((s.x-.5)/.18,(s.y-.5)/.28)<1)continue;ctx.fillStyle=`rgba(216,204,245,${.035+(.5+.5*Math.sin(clock*.7+s.x*25))*.055})`;ctx.beginPath();ctx.arc(s.x*w,s.y*h,s.r,0,Math.PI*2);ctx.fill()}
  ctx.save();ctx.globalCompositeOperation='lighter';
  tracks.forEach((t,n)=>{
   ctx.beginPath();for(let j=0;j<=160;j++){const p=orbitPoint(n,j/160*Math.PI*2);j?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y)}
   ctx.strokeStyle=`rgba(${t.color},.78)`;ctx.lineWidth=1.7;ctx.stroke();
   ctx.setLineDash([2,10]);ctx.lineDashOffset=-clock*(n%2?-8:10);ctx.strokeStyle=`rgba(${t.color},.16)`;ctx.lineWidth=.85;ctx.stroke();ctx.setLineDash([]);
   for(let comet=0;comet<2;comet++){const head=clock*(n%2?-.30:.24)+n*1.7+comet*Math.PI;
    for(let j=32;j>=0;j--){const a=head-j*.018*(n%2?-1:1),p=orbitPoint(n,a),q=orbitPoint(n,a-.018*(n%2?-1:1));ctx.beginPath();ctx.moveTo(q.x,q.y);ctx.lineTo(p.x,p.y);ctx.strokeStyle=`rgba(${t.color},${(1-j/33)*.78})`;ctx.lineWidth=1+(1-j/33)*1.5;ctx.stroke()}
    const p=orbitPoint(n,head);ctx.shadowBlur=10;ctx.shadowColor=`rgb(${t.color})`;ctx.fillStyle='#f0e9ff';ctx.beginPath();ctx.arc(p.x,p.y,2.2,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;
   }
  });
  // Slow energy waves, without flashes or changes to the logo's rotation.
  for(let n=0;n<2;n++){const phase=(clock*.12+n*.5)%1;ctx.beginPath();ctx.ellipse(w*.5,h*.5,w*(.12+phase*.28),h*(.09+phase*.26),-.08,0,Math.PI*2);ctx.strokeStyle=`rgba(182,140,246,${(1-phase)*.03})`;ctx.lineWidth=1.5;ctx.stroke()}
  ctx.restore();
  const nodes=scattered||slots.map(([track,a])=>orbitPoint(track,a));
  // Keep the curved orbits and local clusters; omit cross-lens connections.
  root.dataset.networkEdges='0';
  items.forEach((el,i)=>{
   const [track,a]=slots[i],p=nodes[i],color=tracks[track].color;
   el.dataset.orbit=String(track+1);el.dataset.labelSide=i===2?'below':orbitPoint(track,a).y<h*.5?'above':'below';el.style.setProperty('--orbit-accent',color);
   el.style.transform=`translate(${p.x.toFixed(2)}px,${(p.y-17).toFixed(2)}px) scale(.95)`;el.style.zIndex='5';el.style.opacity='1';
   ctx.save();ctx.strokeStyle=`rgba(${color},${picked===i?.40:.13})`;ctx.lineWidth=picked===i?1.5:.85;
   ctx.beginPath();ctx.arc(p.x,p.y+3,26+(picked===i?3:0),0,Math.PI*2);ctx.stroke();
   // Layered radial branches with near/far nodes, inspired by the supplied clip.
   const hot=picked===i,compact=w<480,count=compact?14:20,reach=compact?53:76,hubY=p.y+3,satellites=[];
   ctx.shadowBlur=hot?4:0;ctx.shadowColor=`rgba(${color},.6)`;
   const hash=n=>{const v=Math.sin(n*127.1+i*311.7)*43758.5453;return v-Math.floor(v)};
   for(let j=0;j<count;j++){
    const seed=hash(j+1),angle=j*2.399963+i*.71+(seed-.5)*.45;
    const depth=.35+hash(j+51)*.65,distance=29+hash(j+17)*(reach-29);
    const bob=reduced.matches?0:Math.sin(clock*.32+j*1.7+i)*1.25;
    const dx=Math.cos(angle)*distance,dy=Math.sin(angle)*distance*.48;
    const x=Math.max(3,Math.min(w-3,p.x+dx+bob)),y=hubY+dy;
    const startX=p.x+Math.cos(angle)*21,startY=hubY+Math.sin(angle)*11;
    ctx.beginPath();ctx.moveTo(startX,startY);ctx.lineTo(x,y);ctx.strokeStyle=hot?`rgba(${color},${.48+depth*.28})`:`rgba(215,212,230,${.23+depth*.22})`;ctx.lineWidth=hot?1:.75;ctx.stroke();
    const radius=(1.45+depth*2.1)*(compact?.88:1),alpha=.48+depth*.40;
    ctx.fillStyle=hot?`rgba(${color},${.70+depth*.27})`:`rgba(225,222,235,${alpha})`;ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fill();satellites.push({x,y,startX,startY});
    if(j%3===0){
     const forkAngle=angle+(seed>.5?.34:-.34),forkDistance=distance*(.67+hash(j+71)*.14);
     const fx=Math.max(3,Math.min(w-3,p.x+Math.cos(forkAngle)*forkDistance+bob*.6)),fy=hubY+Math.sin(forkAngle)*forkDistance*.48;
     ctx.beginPath();ctx.moveTo(p.x+dx*.44,hubY+dy*.44);ctx.lineTo(fx,fy);ctx.strokeStyle=hot?`rgba(${color},.48)`:'rgba(215,212,230,.32)';ctx.lineWidth=.65;ctx.stroke();ctx.beginPath();ctx.arc(fx,fy,1.1+depth*1.1,0,Math.PI*2);ctx.fill();
    }
   }
   const branch=satellites[(i*3+2)%satellites.length],travel=(clock*.16+i*.137)%1;
   ctx.fillStyle=hot?'#e7e2ff':'rgba(230,232,244,.70)';ctx.beginPath();ctx.arc(branch.startX+(branch.x-branch.startX)*travel,branch.startY+(branch.y-branch.startY)*travel,hot?1.8:1.05,0,Math.PI*2);ctx.fill();
   if(hot||i%4===0){const q=satellites[(i+3)%count],phase=(clock*.17+i*.21)%1;ctx.beginPath();ctx.arc(q.x,q.y,4+phase*(hot?12:7),0,Math.PI*2);ctx.strokeStyle=`rgba(${color},${(1-phase)*(hot?.58:.26)})`;ctx.lineWidth=.9;ctx.stroke()}
   ctx.restore();
  });
 }
 // Random offsets are accepted only after checking BOTH glyph and label bounds.
 // Positions stay still while hovering or clicking; network lines follow the same nodes.
 function scatter(){
  if(w<100||h<100||!root.getClientRects().length)return;
  const box=root.getBoundingClientRect(),base=slots.map(([track,a])=>orbitPoint(track,a));
  const rect=n=>{const r=n.getBoundingClientRect();return {x:r.x-box.x,y:r.y-box.y,right:r.right-box.x,bottom:r.bottom-box.y}};
  const rects=items.map(el=>[rect(el.querySelector('.echo-orbit-icon')),rect(el.querySelector('small'))]);
  if(rects.some(rs=>rs.some(r=>r.right-r.x<1)))return;
  const hits=(a,b,gap=6)=>a.x<b.right+gap&&b.x<a.right+gap&&a.y<b.bottom+gap&&b.y<a.bottom+gap;
  const reserve={x:w*.5-Math.min(w*.21,h*.22),right:w*.5+Math.min(w*.21,h*.22),y:h*.325,bottom:h*.675};
  const shifted=(r,dx,dy)=>({x:r.x+dx,y:r.y+dy,right:r.right+dx,bottom:r.bottom+dy});
  const order=items.map((_,i)=>i).sort(()=>Math.random()-.5);
  let movedCount=0;
  for(const i of order){let best=null,score=0;const ampX=Math.min(38,w*.085),ampY=Math.min(42,h*.10);
   for(let trial=0;trial<90;trial++){const dx=(Math.random()*2-1)*ampX,dy=(Math.random()*2-1)*ampY,proposal=rects[i].map(r=>shifted(r,dx,dy));
    if(proposal.some(r=>[ [r.x,r.y],[r.right,r.y],[r.x,r.bottom],[r.right,r.bottom] ].some(([x,y])=>Math.hypot(x-w*.5,y-h*.5)>Math.max(w<480?460:w,1)*.5-3)))continue;
    if(proposal.some(r=>r.x<12||r.right>w-12||r.y<8||r.bottom>h-8||hits(r,reserve,2)))continue;
    if(rects.some((other,j)=>j!==i&&proposal.some(r=>other.some(q=>hits(r,q)))))continue;
    const value=Math.hypot(dx,dy)+Math.random()*8;if(value>score){best={dx,dy,proposal};score=value}
   }
   if(best){movedCount++;base[i].x+=best.dx;base[i].y+=best.dy;rects[i]=best.proposal}
  }
  scattered=base;root.dataset.layout='scattered';root.dataset.scatteredCount=String(movedCount);
 }
 // One prevalidated closed route: no per-frame braking or radial lane changes.
 function sampleRoute(plan,distance){
  const d=((distance%plan.length)+plan.length)%plan.length,points=plan.points;let lo=0,hi=points.length-1;
  while(hi-lo>1){const mid=(lo+hi)>>1;if(points[mid].d<d)lo=mid;else hi=mid}
  const a=points[lo],b=points[hi],t=(d-a.d)/(b.d-a.d||1);return {x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t};
 }
 function makeRoute(rx,ry,cx,cy){
  const points=[];let length=0,last=null;
  for(let j=0;j<=720;j++){const a=j/720*Math.PI*2-Math.PI/2,p={x:cx+Math.cos(a)*rx,y:cy+Math.sin(a)*ry};if(last)length+=Math.hypot(p.x-last.x,p.y-last.y);points.push({...p,d:length});last=p}
  return {points,length,rx,ry,cx,cy};
 }
 // Individual closed trajectories: distinct radii, phase, speed drift and soft breathing.
 function routePosition(plan,phase,i){
  const d=plan.dancers?.[i];if(!d)return sampleRoute(plan,plan.length*(phase+i/items.length));
  const a=phase*Math.PI*2,offset=d.base+d.offset+d.sway*Math.sin(a+d.seed),p=sampleRoute(plan,plan.length*(phase+offset));
  const radius=1+d.bias+d.breathe*Math.sin(a*2+d.seed);
  return {x:plan.cx+(p.x-plan.cx)*radius+d.dx*Math.sin(a+d.seed),y:plan.cy+(p.y-plan.cy)*radius+d.dy*Math.cos(a+d.seed*.7)};
 }
 function addChoreography(plan,strength,attempt){
  const compact=w<480,random=n=>{const x=Math.sin(n*127.1+attempt*79.7+choreographySeed)*43758.5453;return x-Math.floor(x)};
  const order=items.map((_,i)=>i).sort((a,b)=>random(a+501)-random(b+501)),rank=items.map((_,i)=>order.indexOf(i));
  plan.dancers=items.map((_,i)=>({
   base:rank[i]/items.length,seed:random(i+1)*Math.PI*2,
   offset:(random(i+21)-.5)*(compact?.012:.03)*strength,
   sway:(compact?.0025:.007)*( .6+random(i+41)*.4)*strength,
   bias:-(rank[i]%2?(compact?.006:.025):(compact?.045:.20))*(.7+random(i+61)*.3)*strength,
   breathe:(compact?.006:.015)*strength,
   dx:(random(i+81)-.5)*(compact?3:9)*strength,
   dy:(random(i+101)-.5)*(compact?4:11)*strength
  }));
  return plan;
 }
 function routeIsClear(plan){
  const gap=2,limit=Math.max(w,w<480?460:0)*.5-2;
  const hits=(a,b)=>a.x<b.right+gap&&b.x<a.right+gap&&a.y<b.bottom+gap&&b.y<a.bottom+gap;
  for(let frame=0;frame<360;frame++){
   const rows=items.map((_,i)=>{const p=routePosition(plan,frame/360,i);return orbitBoxes[i].map(r=>({x:p.x+r.x,y:p.y+r.y,right:p.x+r.right,bottom:p.y+r.bottom}))});
   if(rows.some(rs=>rs.some(r=>r.x<3||r.right>w-3||r.y<3||r.bottom>h-3||[[r.x,r.y],[r.right,r.y],[r.x,r.bottom],[r.right,r.bottom]].some(([x,y])=>Math.hypot(x-w*.5,y-h*.5)>limit))))return false;
   for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++)if(rows[i].some(a=>rows[j].some(b=>hits(a,b))))return false;
  }
  return true;
 }
 function placeOnRoute(){if(!orbitPlan||!scattered)return;items.forEach((_,i)=>{const p=routePosition(orbitPlan,orbitDistance/orbitPlan.length,i);scattered[i].x=p.x;scattered[i].y=p.y})}
 function captureOrbitBoxes(){
  orbitBoxes=[];orbitPlan=null;orbitDistance=0;orbitSpeed=0;if(!scattered||w<100||h<100)return;
  root.dataset.iconMotion='smooth';const box=root.getBoundingClientRect();
  orbitBoxes=items.map((el,i)=>[el.querySelector('.echo-orbit-icon'),el.querySelector('small')].map(n=>{const r=n.getBoundingClientRect();return {x:r.x-box.x-scattered[i].x,y:r.y-box.y-scattered[i].y,right:r.right-box.x-scattered[i].x,bottom:r.bottom-box.y-scattered[i].y}}));
  if(orbitBoxes.some(rs=>rs.some(r=>r.right-r.x<1))){orbitBoxes=[];return}
  const all=orbitBoxes.flat(),left=Math.min(...all.map(r=>r.x)),right=Math.max(...all.map(r=>r.right)),top=Math.min(...all.map(r=>r.y)),bottom=Math.max(...all.map(r=>r.bottom));
  const cx=w*.5,cy=(h-top-bottom)*.5,maxX=Math.min(cx+left,w-cx-right)-7,maxY=Math.min(cy+top,h-cy-bottom)-7;
  const heights=w<480?[maxY,maxY*.98,maxY*.94]:[Math.min(maxY,h*.37),Math.min(maxY,h*.34),Math.min(maxY,h*.31),maxY*.90];
  const routes=[];for(const ry of heights)for(const factor of [1,.98,.96]){const plan=makeRoute(maxX*factor,ry,cx,cy);if(routeIsClear(plan))routes.push(plan)}
  let variation=0;
  search:for(const strength of [1,.8,.6,.4,.25,.12])for(const base of routes)for(let attempt=0;attempt<5;attempt++){
   const plan=addChoreography({...base},strength,attempt);if(routeIsClear(plan)){orbitPlan=plan;variation=strength;break search}
  }
  if(!orbitPlan)orbitPlan=routes[0]||null;
  root.dataset.orbitReady=String(!!orbitPlan);root.dataset.orbitStyle='organic';root.dataset.orbitVariation=String(variation);
  if(orbitPlan){placeOnRoute();render()}
 }
 function advanceOrbits(dt){
  if(!scattered||w<100||h<100)return;
  if(picked>=0||drag){orbitSpeed=0;return}
  if(!orbitPlan)return;
  orbitSpeed=Math.min(1,orbitSpeed+dt*1.6);
  orbitDistance=(orbitDistance+orbitPlan.length*dt*orbitSpeed/(w<480?125:105))%orbitPlan.length;
  placeOnRoute();
 }
 function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('logo_shader');return s}
 function buildLogo(image){
  const n=256,c=document.createElement('canvas');c.width=c.height=n;const g=c.getContext('2d');g.drawImage(image,image.width*.16,image.height*.16,image.width*.68,image.height*.68,0,0,n,n);const pixels=g.getImageData(0,0,n,n).data;
  const mask=new Uint8Array(n*n),seen=new Uint8Array(n*n);for(let i=0;i<mask.length;i++){const k=i*4;mask[i]=Math.max(pixels[k],pixels[k+1],pixels[k+2])>115&&(pixels[k]*.2126+pixels[k+1]*.7152+pixels[k+2]*.0722)>60?1:0}
  let best=[];const parts=[];for(let i=0;i<mask.length;i++){if(!mask[i]||seen[i])continue;const component=[],q=[i];seen[i]=1;while(q.length){const k=q.pop();component.push(k);const x=k%n,y=Math.floor(k/n);for(const j of [x>0?k-1:-1,x<n-1?k+1:-1,y>0?k-n:-1,y<n-1?k+n:-1])if(j>=0&&mask[j]&&!seen[j]){seen[j]=1;q.push(j)}}parts.push(component);if(component.length>best.length)best=component}
  mask.fill(0);for(const i of best)mask[i]=1;for(const part of parts){if(part===best)continue;const cx=part.reduce((a,k)=>a+k%n,0)/part.length/n,cy=part.reduce((a,k)=>a+Math.floor(k/n),0)/part.length/n;if(part.length>=4&&cx>.17&&cx<.88&&cy>.32&&cy<.73)for(const i of part)mask[i]=1;}if(best.length<100)throw Error('logo_silhouette');
  const filled=[...mask.keys()].filter(i=>mask[i]);const minX=Math.min(...filled.map(i=>i%n)),maxX=Math.max(...filled.map(i=>i%n)),minY=Math.min(...filled.map(i=>Math.floor(i/n))),maxY=Math.max(...filled.map(i=>Math.floor(i/n)));const centerX=(minX+maxX+1)/(2*n),centerY=(minY+maxY+1)/(2*n);
  const cut=g.getImageData(0,0,n,n);for(let i=0;i<mask.length;i++)if(!mask[i])cut.data[i*4+3]=0;g.putImageData(cut,0,0);fallbackArt=c;if(!gl){root.dataset.renderer='static';root.querySelector('.echo-orbit-help').textContent='VISUAL DISCOVERY';return}

  const vertices=[];const vertex=(p,normal,u,v)=>vertices.push(...p,...normal,u,v);const quad=(a,b,c,d,normal,uv)=>{for(const k of [0,1,2,0,2,3]){const p=[a,b,c,d][k];vertex(p,normal,uv[k][0],uv[k][1])}};
  function sideNormal(x,y){let gx=0,gy=0;for(let dy=-3;dy<=3;dy++)for(let dx=-3;dx<=3;dx++){const px=x+dx,py=y+dy;if(px>=0&&py>=0&&px<n&&py<n&&mask[py*n+px]){const k=1/(1+dx*dx+dy*dy);gx+=dx*k;gy+=dy*k}}const len=Math.hypot(gx,gy)||1;return [-gx/len,gy/len,0]}
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){if(!mask[y*n+x])continue;const side=sideNormal(x,y);const l=(x/n-centerX)*2.2,r=((x+1)/n-centerX)*2.2,t=(centerY-y/n)*2.2,b=(centerY-(y+1)/n)*2.2,z=.105;const uv=[[x/n,1-y/n],[(x+1)/n,1-y/n],[(x+1)/n,1-(y+1)/n],[x/n,1-(y+1)/n]];
   quad([l,t,z],[r,t,z],[r,b,z],[l,b,z],[0,0,1],uv);quad([r,t,-z],[l,t,-z],[l,b,-z],[r,b,-z],[0,0,-1],uv);
   if(x===0||!mask[y*n+x-1])quad([l,t,-z],[l,t,z],[l,b,z],[l,b,-z],side,uv);
   if(x===n-1||!mask[y*n+x+1])quad([r,t,z],[r,t,-z],[r,b,-z],[r,b,z],side,uv);
   if(y===0||!mask[(y-1)*n+x])quad([l,t,-z],[r,t,-z],[r,t,z],[l,t,z],side,uv);
   if(y===n-1||!mask[(y+1)*n+x])quad([l,b,z],[r,b,z],[r,b,-z],[l,b,-z],side,uv);
  }
  const program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,`attribute vec3 p;attribute vec3 normal;attribute vec2 uv;uniform float rx;uniform float ry;uniform float aspect;uniform float layoutScale;varying vec3 N;varying vec3 P;varying vec2 U;varying float front;void main(){mat3 X=mat3(1.,0.,0.,0.,cos(rx),sin(rx),0.,-sin(rx),cos(rx));mat3 Y=mat3(cos(ry),0.,-sin(ry),0.,1.,0.,sin(ry),0.,cos(ry));vec3 q=Y*X*p;N=Y*X*normal;P=q;U=uv;front=normal.z;float depth=4.-q.z;gl_Position=vec4(q.x*1.64*layoutScale/aspect,q.y*1.64*layoutScale,1.002*depth-.2002,depth);}`));
  gl.attachShader(program,shader(gl.FRAGMENT_SHADER,`precision mediump float;varying vec3 N;varying vec3 P;varying vec2 U;varying float front;uniform sampler2D art;uniform float time;void main(){vec3 n=normalize(N),v=normalize(vec3(0.,0.,4.)-P);float rim=pow(1.-abs(dot(n,v)),2.);float band=pow(.5+.5*sin(n.x*8.+n.y*6.+n.z*4.),8.);vec3 tint=.5+.5*cos(vec3(0.,2.,4.)+n.x*4.+n.y*3.+time*.13);vec3 metal=vec3(.16,.10,.25)+vec3(.62,.42,.88)*band+tint*.16+rim*.3;vec3 light=normalize(vec3(-.8,1.2,2.));float spec=pow(max(dot(reflect(-light,n),v),0.),34.);metal+=vec3(.85,.70,1.)*spec;vec3 brand=texture2D(art,U).rgb;if(front>.5){float tone=dot(brand,vec3(.2126,.7152,.0722));metal=mix(vec3(.26,.08,.48),vec3(.94,.82,1.),smoothstep(.08,.85,tone));metal+=vec3(.12,.08,.15)*spec;}gl_FragColor=vec4(metal,1.);}`));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('logo_link');gl.useProgram(program);
  const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);for(const [name,size,offset] of [['p',3,0],['normal',3,12],['uv',2,24]]){const loc=gl.getAttribLocation(program,name);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,size,gl.FLOAT,false,32,offset)}
  const texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,c);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);gl.clearColor(0,0,0,0);mesh={program,count:vertices.length/8,uniforms:Object.fromEntries(['rx','ry','aspect','time','layoutScale'].map(k=>[k,gl.getUniformLocation(program,k)]))};root.dataset.renderer='webgl';root.dataset.logoCells=best.length;render();
 }
 function drawLogo(){if(!gl||!mesh)return;root.dataset.rotation=ry.toFixed(4);root.dataset.tilt=rx.toFixed(4);gl.viewport(0,0,surface.width,surface.height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(mesh.program);gl.uniform1f(mesh.uniforms.rx,rx);gl.uniform1f(mesh.uniforms.ry,ry);gl.uniform1f(mesh.uniforms.aspect,w/h);gl.uniform1f(mesh.uniforms.layoutScale,Math.min(h,w<480?350:410)/h);gl.uniform1f(mesh.uniforms.time,clock);gl.drawArrays(gl.TRIANGLES,0,mesh.count)}
 function render(){drawSpace();drawLogo();if(!mesh&&fallbackArt){const side=w*.32;ctx.drawImage(fallbackArt,w*.5-side/2,h*.5-side/2,side,side)}}
 function tick(now){raf=0;if(!active()){render();return}if(last&&now-last<32){raf=requestAnimationFrame(tick);return}const dt=last?Math.min((now-last)/1000,.06):0;last=now;if(dt>0){clock+=dt;advanceOrbits(dt);rx+=(targetX-rx)*.1;ry+=(targetY-ry)*.1;render()}raf=requestAnimationFrame(tick)}
 function refresh(){last=0;if(raf)cancelAnimationFrame(raf);raf=0;if(active())raf=requestAnimationFrame(tick);else render()}
 function resize(){const box=root.getBoundingClientRect();w=Math.max(1,box.width);h=Math.max(1,box.height);root.style.setProperty("--echo-lens-size",`${Math.max(w,w<480?460:0)}px`);dpr=Math.min(Math.max(devicePixelRatio||1,1.5),2);for(const c of [bg,surface]){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr)}ctx.setTransform(dpr,0,0,dpr,0,0);scattered=null;orbitBoxes=[];render();scatter();render();captureOrbitBoxes()}

 root.addEventListener('pointerdown',e=>{if(e.button!==0||e.target.closest('a')||reduced.matches)return;drag={id:e.pointerId,x:e.clientX,y:e.clientY,rx:targetX,ry:targetY,touch:e.pointerType==='touch'};moved=false});
 root.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!moved&&Math.abs(dx)+(drag.touch?0:Math.abs(dy))<5)return;moved=true;root.classList.add('is-dragging');root.setPointerCapture(e.pointerId);targetY=drag.ry+dx*.012;targetX=Math.max(-1.1,Math.min(1.1,drag.rx+(drag.touch?0:dy)*.009));root.dataset.rotation=targetY.toFixed(3)});
 function stop(){if(drag&&root.hasPointerCapture(drag.id))root.releasePointerCapture(drag.id);drag=null;root.classList.remove('is-dragging');rx=targetX;ry=targetY;render()}
 root.addEventListener('pointerup',stop);root.addEventListener('pointercancel',stop);root.addEventListener('click',e=>{if(moved){e.preventDefault();e.stopPropagation();moved=false}},true);
 root.addEventListener('keydown',e=>{if(e.target!==root||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home'].includes(e.key))return;e.preventDefault();if(e.key==='Home'){targetX=-.08;targetY=-.18}else if(e.key==='ArrowLeft')targetY-=.25;else if(e.key==='ArrowRight')targetY+=.25;else targetX+=e.key==='ArrowUp'?-.15:.15;root.dataset.rotation=targetY.toFixed(3);rx=targetX;ry=targetY;render()});
 new ResizeObserver(resize).observe(root);new IntersectionObserver(e=>{visible=e[0].isIntersecting;refresh()},{threshold:.01}).observe(root);reduced.addEventListener('change',refresh);document.addEventListener('visibilitychange',refresh);
 let hoverIndex=-1,focusIndex=-1;
 const updatePicked=()=>{picked=hoverIndex>=0?hoverIndex:focusIndex;if(!active())render()};
 items.forEach((el,i)=>{el.addEventListener('pointerenter',()=>{hoverIndex=i;updatePicked()});el.addEventListener('pointerleave',()=>{hoverIndex=-1;updatePicked()});el.addEventListener('focus',()=>{focusIndex=i;updatePicked()});el.addEventListener('blur',()=>{focusIndex=-1;updatePicked()})});
 const image=new Image();image.onload=()=>{try{buildLogo(image)}catch(e){root.dataset.renderer='static';root.dataset.renderError=e.message}refresh()};image.src=document.querySelector('.brand-image').src;
 const translations={fa:['جست‌وجوی متن','جست‌وجوی عکس','انتخاب ناحیه','مقایسهٔ تصویر','خروجی گزارش','مکان‌های نزدیک','ساخت چهره','تلفیق تصاویر','کپشن هوشمند'],ar:['بحث نصي','بحث بالصور','تحديد المنطقة','مقارنة الصور','التقارير','أماكن قريبة','إنشاء وجه','دمج الصور','وصف ذكي'],fr:['Recherche texte','Recherche image','Choisir une zone','Comparaison','Exporter','Lieux proches','Créer un visage','Fusion images','Légendes IA'],en:['Text search','Image search','Region search','Visual comparison','Export reports','Nearby places','Face builder','Image blending','AI captions']};
 Object.assign(translations,{es:['Buscar texto','Buscar imagen','Elegir región','Comparar','Exportar','Lugares cercanos','Crear rostro','Combinar fotos','Descripción IA'],de:['Textsuche','Bildsuche','Bildausschnitt','Vergleichen','Exportieren','Orte in der Nähe','Gesicht gestalten','Bilder mischen','KI-Bildtexte'],zh:['文字搜索','图片搜索','区域选择','视觉比较','导出报告','附近地点','面容设计','图像融合','智能描述'],hi:['टेक्स्ट खोज','चित्र खोज','क्षेत्र चुनें','तुलना','रिपोर्ट','आस-पास','चेहरा बनाएँ','चित्र मिलाएँ','AI विवरण']});
 function localize(){const language=document.documentElement.lang,values=translations[language]||translations.en,chat={en:'AI chat',fa:'چت هوشمند',ar:'محادثة ذكية',fr:'Chat IA',es:'Chat IA',de:'KI-Chat',zh:'智能聊天',hi:'AI चैट'};items.forEach((n,i)=>{const label=n.dataset.feature==='chat'?(chat[language]||chat.en):values[i];n.querySelector('small').textContent=label;n.setAttribute('aria-label',label);n.title=label})}document.querySelector('#languageSelect')?.addEventListener('change',()=>queueMicrotask(()=>{localize();resize()}));localize();resize();refresh();

 // Feature icons enter their actual existing tool, keeping its normal prerequisites.
 const hints={en:{crop:'Add a photo first, then select the region you want to search.',caption:'Add a photo to see its AI caption below the preview.',compare:'Run an image search to compare the results by color, shape and relative size.',export:'Run a search, then choose a report format here.',location:'Enable your location here to find nearby places related to the photo or search.'},fa:{crop:'ابتدا عکس وارد کن؛ سپس ناحیهٔ موردنظر را انتخاب کن.',caption:'عکس وارد کن تا کپشن آن زیر پیش‌نمایش نمایش داده شود.',compare:'جست‌وجوی تصویری انجام بده تا رنگ، شکل و اندازهٔ نسبی نتایج را مقایسه کنی.',export:'ابتدا جست‌وجو کن؛ سپس قالب گزارش را اینجا انتخاب کن.',location:'موقعیتت را اینجا فعال کن تا مکان‌های نزدیکِ مرتبط با عکس یا جست‌وجو نمایش داده شوند.'},ar:{crop:'أضف صورة أولاً، ثم اختر المنطقة المطلوبة.',caption:'أضف صورة لعرض وصفها أسفل المعاينة.',compare:'اختر صورة مرجعية ثم أضف صور المقارنة.',export:'ابحث أولاً ثم اختر صيغة التقرير هنا.',location:'فعّل موقععك هنا لعرض الأماكن القريبة المرتبطة بالبحث.'}};
 let highlightTimer=0;
 function reveal(target){if(!target)return;for(let p=target.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;document.querySelectorAll('.echo-feature-target').forEach(n=>n.classList.remove('echo-feature-target'));target.classList.add('echo-feature-target');clearTimeout(highlightTimer);highlightTimer=setTimeout(()=>target.classList.remove('echo-feature-target'),2200);if(!target.matches('input,textarea,button,a,summary,select')&&!target.hasAttribute('tabindex'))target.setAttribute('tabindex','-1');target.focus({preventScroll:true});requestAnimationFrame(()=>target.scrollIntoView({block:'center',behavior:reduced.matches?'instant':'smooth'}))}
 function hint(key){const host=document.querySelector('#studio .search-left');if(!host)return;let node=document.querySelector('#echoFeatureHint');if(!node){node=document.createElement('p');node.id='echoFeatureHint';node.className='echo-feature-hint';node.setAttribute('role','status');host.prepend(node)}node.textContent=(hints[document.documentElement.lang]||hints.en)[key]||'';node.hidden=!node.textContent}
 function go(feature){document.querySelectorAll('.echo-feature-target').forEach(n=>n.classList.remove('echo-feature-target'));if(feature==='chat'){const panel=document.querySelector('#echoAssistantPanel');if(panel?.classList.contains('hidden'))(document.querySelector('#echoPetToggle')||document.querySelector('#echoAssistantToggle'))?.click();document.querySelector('#echoChatInput')?.focus();return}if(location.hash!=='#studio'){history.pushState(null,'','#studio');window.dispatchEvent(new HashChangeEvent('hashchange'))}const existingHint=document.querySelector('#echoFeatureHint');if(existingHint)existingHint.hidden=true;
  const imageMode=()=>document.querySelector('#modeImage')?.click();const photo=()=>window.echoLenzReference?.getPhoto?.();
  if(feature==='text'){document.querySelector('#modeText')?.click();reveal(document.querySelector('#textQuery'));return}
  if(feature==='image'){imageMode();reveal(document.querySelector('#dropZone'));return}
  if(feature==='crop'){imageMode();if(photo()){const button=document.querySelector('#cropToggle');if(button?.getAttribute('aria-pressed')!=='true')button?.click();reveal(button)}else{hint('crop');reveal(document.querySelector('#dropZone'))}return}
  if(feature==='blend'){imageMode();const details=document.querySelector('#blendDisclosure');if(details){details.open=true;reveal(document.querySelector('#blendAdd')||details)}return}
  if(feature==='face'){imageMode();const panel=document.querySelector('#faceExtraPanel');if(panel?.hidden)document.querySelector('#faceExtraToggle')?.click();return}
  if(feature==='compare'){imageMode();const measured=document.querySelector('#studio .rank-card .visual-metric');if(!measured)hint('compare');reveal(measured?.closest('.rank-card')||document.querySelector('#resultsContent'));return}
  if(feature==='export'){const reports=document.querySelector('#studio .report-actions');hint('export');reveal(reports);return}
  if(feature==='location'){hint('location');reveal(document.querySelector('#regionLocation'));return}
  if(feature==='caption'){imageMode();const current=photo();if(current?.data){const box=document.querySelector('#uploadCaptionBox');if(box?.classList.contains('hidden'))document.dispatchEvent(new CustomEvent('echo-upload-caption',{detail:{image:current.data,scope:'full'}}));reveal(document.querySelector('#queryCaption'))}else{hint('caption');reveal(document.querySelector('#dropZone'))}}
 }
 items.forEach(el=>el.addEventListener('click',event=>{event.preventDefault();go(el.dataset.feature)}));
 document.addEventListener('echo-reference-ready',()=>{const node=document.querySelector('#echoFeatureHint');if(node)node.hidden=true});
})();

// A two-pixel typography adjustment keeps responsive media rules intact.
// Tiny labels retain their existing size so secondary text stays readable.
(()=>{'use strict';const seen=new WeakSet();
 function compact(rules){for(const rule of rules){if(seen.has(rule))continue;seen.add(rule);if(rule.cssRules)compact(rule.cssRules);if(!rule.style)continue;const size=rule.style.getPropertyValue('font-size').trim();if(!/^(?:[\d.]+px|clamp\(.+\))$/.test(size)||parseFloat(size)<=9)continue;const priority=rule.style.getPropertyPriority('font-size');rule.style.setProperty('font-size',`max(9px, calc(${size} - 2px))`,priority)}}
 function apply(){for(const sheet of document.styleSheets){try{compact(sheet.cssRules)}catch{/* Remote font sheets do not contain application typography. */}}}
 apply();window.addEventListener('load',apply,{once:true});
 new MutationObserver(records=>{if(records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&(n.matches('style,link[rel="stylesheet"]')||n.querySelector('style,link[rel="stylesheet"]')))))apply()}).observe(document.documentElement,{childList:true,subtree:true});
})();
