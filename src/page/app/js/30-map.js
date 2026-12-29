// ---------------------------------------------------------------- map
const LAT0=36.5,KX=Math.cos(LAT0*Math.PI/180)*100,KY=100;
const PX=lon=>(lon-128.5)*KX,PY=lat=>(46.2-lat)*KY;
const SX=i=>PX(ST[i][3]),SY=i=>PY(ST[i][2]);
const FULL={x:-10,y:-10,w:(146.3-128.5)*KX+20,h:(46.2-30.8)*KY+20};
let VIEW=Object.assign({},FULL);
function setView(v){setBox(v);drawDynamic()}
function setBox(v){const svg=$('mapSvg');const r=svg.getBoundingClientRect();const asp=r.width&&r.height?r.width/r.height:1.2;
  let w=Math.max(30,Math.min(v.w,Math.max(FULL.w,FULL.h*asp)*1.3)),h=w/asp;VIEW={x:v.cx-w/2,y:v.cy-h/2,w,h};
  svg.setAttribute('viewBox',[VIEW.x,VIEW.y,VIEW.w,VIEW.h].map(x=>x.toFixed(2)).join(' '))}
function fitAll(){const svg=$('mapSvg');const r=svg.getBoundingClientRect();const asp=r.width&&r.height?r.width/r.height:1.2;
  const w=Math.max(FULL.w,FULL.h*asp);setView({cx:FULL.x+FULL.w/2,cy:FULL.y+FULL.h/2,w})}
// a trip that runs off the map: zoom out just enough to show all of it
function showTrip(legs){if(!legs||!legs.length)return;const L=[legs[0].from];for(const l of legs){const R=RT[l.r];for(let i=l.b+1;i<=l.a;i++)L.push(R[2][i])}
  const mx=VIEW.w*0.04,my=VIEW.h*0.06;if(L.every(s=>SX(s)>=VIEW.x+mx&&SX(s)<=VIEW.x+VIEW.w-mx&&SY(s)>=VIEW.y+my&&SY(s)<=VIEW.y+VIEW.h-my))return;fitStations(L)}
function centerOn(i,w){setView({cx:SX(i),cy:SY(i),w:w||300})}
let STATIC_DONE=false;
const ringPath=rings=>rings.map(r=>'M'+r.map(([lo,la])=>PX(lo).toFixed(1)+','+PY(la).toFixed(1)).join('L')+'Z').join('');
const linePath=ls=>ls.map(l=>'M'+l.map(([lo,la])=>PX(lo).toFixed(1)+','+PY(la).toFixed(1)).join('L')).join('');
function drawStatic(){const g=$('gStatic');let h='';
  for(const [id,rings] of Object.entries(OUTL)){h+='<path class="pf" data-p="'+id+'" d="'+ringPath(rings)+'"/>'}
  const bd=linePath(BORD);h+='<path class="bordh" d="'+bd+'"/><path class="coast" d="'+linePath(COAST)+'"/><path class="bord" d="'+bd+'"/>';
  let rl='',rm='',sk='';
  for(const [a,b,k] of ED){const d='M'+SX(a).toFixed(1)+','+SY(a).toFixed(1)+'L'+SX(b).toFixed(1)+','+SY(b).toFixed(1);
    if(k===1)sk+=d;else if(ST[a][5]>=6||ST[b][5]>=6)rm+=d;else rl+=d}
  h+='<path class="rl" d="'+rl+'"/><path class="rl main" d="'+rm+'"/><path class="skl" d="'+sk+'"/>';
  let fe='';RT.forEach(r=>{if(r[1]==='ferry'){const a=r[2][0],b=r[2][1];fe+='M'+SX(a).toFixed(1)+','+SY(a).toFixed(1)+'L'+SX(b).toFixed(1)+','+SY(b).toFixed(1)}});
  h+='<path class="fer" d="'+fe+'"/>';
  g.innerHTML=h;STATIC_DONE=true}
// the prefecture's outline without the islets too small to see at this scale (Kagoshima has dozens)
const RAREA={};function mainRings(p,ppu){const A=RAREA[p]=RAREA[p]||OUTL[p].map(r=>{let a=0;for(let i=0;i<r.length-1;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];return Math.abs(a)/2*KX*KY});const mx=Math.max(...A);return OUTL[p].filter((r,i)=>A[i]===mx||A[i]*ppu*ppu>160)}
function prefCentroid(p){const rings=OUTL[p];if(!rings)return null;let best=null,ba=0;for(const r of rings){let a=0,cx=0,cy=0;
    for(let i=0;i<r.length-1;i++){const [x0,y0]=r[i],[x1,y1]=r[i+1];const f=x0*y1-x1*y0;a+=f;cx+=(x0+x1)*f;cy+=(y0+y1)*f}
    if(Math.abs(a)>ba){ba=Math.abs(a);best=[cx/(3*a),cy/(3*a)]}}return best}
const PCEN={};PREFS.forEach(p=>{const c=prefCentroid(p);if(c)PCEN[p]=c});
// width of each prefecture's main body in map units (for deciding when its name fits)
const PBW={},PRING={};PREFS.forEach(p=>{const rings=OUTL[p];if(!rings)return;let best=null,ba=0;for(const r of rings){let a=0;for(let i=0;i<r.length-1;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];if(Math.abs(a)>ba){ba=Math.abs(a);best=r}}
  let x0=Infinity,x1=-Infinity;for(const [lo] of best){x0=Math.min(x0,PX(lo));x1=Math.max(x1,PX(lo))}PBW[p]=x1-x0;PRING[p]=best.map(([lo,la])=>[PX(lo),PY(la)])});
const inRing=(R,x,y)=>{let c=false;for(let i=0,j=R.length-1;i<R.length;j=i++){const [xi,yi]=R[i],[xj,yj]=R[j];if((yi>y)!==(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)c=!c}return c};
const PAREA={};PREFS.forEach(p=>{let ba=0;for(const r of (OUTL[p]||[])){let a=0;for(let i=0;i<r.length-1;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];ba=Math.max(ba,Math.abs(a))}PAREA[p]=ba});
// label priority: Shinkansen stations, then limited-express stops, then by how urban the station is
const SKST=new Set(),LTDST=new Set();RT.forEach(r=>{if(r[1]==='sk')r[2].forEach(s=>SKST.add(s));else if(r[1]==='ltd')r[2].forEach(s=>LTDST.add(s))});
const IMP=ST.map((s,i)=>(SKST.has(i)?1000:0)+(LTDST.has(i)?300:0)+s[5]);
const BYIMP=ST.map((s,i)=>i).sort((a,b)=>IMP[b]-IMP[a]);
function drawDynamic(){if(!STATIC_DONE)return;const me=ME(),bot=BOT();const svg=$('mapSvg');const LT=initials(),tool=curTool();
  const rect=svg.getBoundingClientRect();const ppu=(rect.width||1000)/VIEW.w;const U=px=>px/ppu;
  const zl=Math.max(0,Math.log2(ppu*FULL.w/1000));
  const sv=(k,v)=>svg.style.setProperty(k,v.toFixed(2)+'px');
  sv('--wr',1.1+0.35*zl);sv('--wm',1.5+0.45*zl);sv('--ws',(2.8+0.5*zl)*Math.max(0.6,Math.min(1,ppu/0.62)));sv('--wf',1.9+0.3*zl);sv('--wb',(1.2+0.25*zl)*Math.max(0.65,Math.min(1,ppu/0.5)));sv('--wbh',3.5+1.2*zl);
  svg.style.setProperty('--bd',zl<1?'3 2.5':zl<2.5?'5 3':'7 4');
  const inView=(x,y,m)=>x>=VIEW.x-m&&x<=VIEW.x+VIEW.w+m&&y>=VIEW.y-m&&y<=VIEW.y+VIEW.h+m;
  const boxIn=b=>b[0]>=VIEW.x&&b[2]<=VIEW.x+VIEW.w&&b[1]>=VIEW.y&&b[3]<=VIEW.y+VIEW.h;
  const RPS=S.replay?rpState():null,TV=tvOn();   // travelling: the teams are drawn by drawMove
     // replay: everything on the map as it was at the replay's time
  const uA=p=>RPS?RPS.U.jeff.has(p):!!(me&&me.unlocked.includes(p)),uB=p=>RPS?RPS.U.claude.has(p):!!(bot&&bot.unlocked.includes(p));
  document.querySelectorAll('#gStatic .pf').forEach(el=>{const p=+el.dataset.p;const a=uA(p),b=uB(p);
    el.setAttribute('class','pf'+(a&&b?' both':a?' you':b?' bot':''))});
  // collision boxes for labels, in map units, bucketed by screen area
  const CELL=U(90),grid=new Map();
  const cells=b=>{const r=[];for(let i=Math.floor(b[0]/CELL);i<=Math.floor(b[2]/CELL);i++)for(let j=Math.floor(b[1]/CELL);j<=Math.floor(b[3]/CELL);j++)r.push(i+','+j);return r};
  const PAD=U(2);const pad=b=>[b[0]-PAD,b[1]-PAD,b[2]+PAD,b[3]+PAD];
  const free=b0=>{const b=pad(b0);for(const k of cells(b)){const L=grid.get(k);if(L)for(const o of L)if(b[0]<o[2]&&b[2]>o[0]&&b[1]<o[3]&&b[3]>o[1])return false}return true};
  const take=b0=>{const b=pad(b0);for(const k of cells(b)){let L=grid.get(k);if(!L)grid.set(k,L=[]);L.push(b)}};
  const ctl=document.querySelector('#map .mapctl');if(ctl){const c=ctl.getBoundingClientRect();
    take([VIEW.x+(c.left-rect.left)/ppu,VIEW.y+(c.top-rect.top)/ppu,VIEW.x+(c.right-rect.left)/ppu,VIEW.y+(c.bottom-rect.top)/ppu])}
  let h='';
  const hereSt=RPS?RPS.pos.jeff.st:(me?me.at:null);
  if(hereSt!=null&&OUTL[spref(hereSt)])h+='<path class="herep" d="'+ringPath(mainRings(spref(hereSt),ppu))+'" style="stroke-width:'+(ppu<0.8?2.2:3)+'px"/>';
  // trails and plans
  if(RPS)for(const [pl,cls] of [['claude','bot'],['jeff','you']]){const d=RPS.path[pl];if(d)h+='<path class="trail '+cls+'" d="'+d+'" stroke-width="'+U(3.2).toFixed(2)+'"/>'}
  else for(const [pl,cls] of [['claude','bot'],['jeff','you']]){const tm=pl==='claude'?bot:me;if(!tm)continue;const tr=tm.trail||[];
    if(tr.length>1){const d=trailPath(pl,tr);h+='<path class="trail '+cls+'" d="'+d+'" stroke-width="'+U(3.2).toFixed(2)+'"/>'}}
  if(!RPS&&!S.lp&&S.proj&&S.proj.recs.length){let d='';let first=true;for(const r of S.proj.recs){if(r.leg){const R=RT[r.leg.r];for(let i=r.leg.b;i<=r.leg.a;i++){const s=R[2][i];d+=(first?'M':'L')+SX(s).toFixed(1)+','+SY(s).toFixed(1);first=false}}}
    if(d)h+='<path class="planp" d="'+d+'" stroke-width="'+U(4.5).toFixed(2)+'" stroke-dasharray="'+U(9).toFixed(1)+' '+U(5).toFixed(1)+'"/>'}
  if(!RPS&&!S.lp&&S.preview&&tool==='travel'){let d='';let first=true;for(const L of S.preview){const R=RT[L.r];for(let i=L.b;i<=L.a;i++){const s=R[2][i];d+=(first?'M':'L')+SX(s).toFixed(1)+','+SY(s).toFixed(1);first=false}}
    if(d)h+='<path class="planp" d="'+d+'" stroke-width="'+U(3.5).toFixed(2)+'" opacity=".55"/>'}
  if(!RPS&&tool==='route'&&S.rpPrev&&S.rpPrev.length){let d='';let last=null;for(const L of S.rpPrev){const R=RT[L.r];for(let i=L.b;i<=L.a;i++){const s=R[2][i];d+=(i===L.b&&s!==last?'M':'L')+SX(s).toFixed(1)+','+SY(s).toFixed(1)}last=L.to}
    if(d)h+='<path class="rpph" d="'+d+'" stroke-width="'+U(3).toFixed(2)+'"/><path class="rpp" d="'+d+'" stroke-width="'+U(4.6).toFixed(2)+'" stroke-dasharray="0.01 '+U(7.5).toFixed(1)+'"/>'}
  // markers and their labels come first in the collision order: they are always drawn
  let mh='';const LFS=13;const marks=[];
  const put=(x,y,txt,fs,cls,gap,pref)=>{const w=U(txt.length*fs*0.56),h0=U(fs*0.62);const C=[[x+gap,y,'start',[x+gap,y-h0,x+gap+w,y+h0]],[x-gap,y,'end',[x-gap-w,y-h0,x-gap,y+h0]],[x,y+gap+h0*0.7,'middle',[x-w/2,y+gap*0.8,x+w/2,y+gap*0.8+2*h0]],[x,y-gap-h0*0.7,'middle',[x-w/2,y-gap*0.8-2*h0,x+w/2,y-gap*0.8]]];
    const ord=pref||[0,1,2,3];const k=ord.find(i=>boxIn(C[i][3])&&free(C[i][3]));if(k===undefined&&cls!==' dest')return '';const [tx,ty,an,b]=C[k===undefined?2:k];take(b);
    return '<text class="lab'+(cls||'')+'" x="'+tx.toFixed(1)+'" y="'+ty.toFixed(1)+'" text-anchor="'+an+'" dominant-baseline="central" font-size="'+U(fs).toFixed(2)+'" stroke-width="'+U(3.5).toFixed(2)+'">'+esc(txt)+'</text>'};
  const lab=(s,cls,off)=>put(SX(s)+(off||0),SY(s),sn(s),LFS,cls,U(off?15:12));
  const dot=(x,y,cls,txt)=>{take([x-U(10),y-U(10),x+U(10),y+U(10)]);marks.push('<circle class="mk '+cls+'" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="'+U(9).toFixed(2)+'" stroke-width="'+U(2).toFixed(2)+'"/><text class="mkt" x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" font-size="'+U(11).toFixed(2)+'">'+esc(txt)+'</text>')};
  const rideLabs=[];
  if(RPS)for(const [pl,cls,txt] of [['claude','bot',LT.bot],['jeff','you',LT.you]]){const P=RPS.pos[pl];dot(P.x+(pl==='claude'?-1:1)*U(5),P.y,cls,txt)}
  else if(!TV)for(const [pl,cls,txt] of [['claude','bot',LT.bot],['jeff','you',LT.you]]){const tm=pl==='claude'?bot:me;if(!tm)continue;
    let s=tm.at;const w=tm.where;let x=SX(s),y=SY(s);const off=(pl==='claude'?-1:1)*U(5);
    if(w&&w.mode==='ride'&&w.r!=null){
      // on a train: placed where the timetable has it at the game time on screen, between the two stops it is between,
      // with the rest of the ride dashed and a label "→ destination arrival"
      const T=liveT();const P=livePos(w,T);x=P.x;y=P.y;const R=RT[w.r];let d='M'+x.toFixed(1)+','+y.toFixed(1);
      for(let i=w.b+1;i<=w.a;i++){const at=w.d*DAY+TRd(R,w.d)[w.k]+R[3][i];if(at>T)d+='L'+SX(R[2][i]).toFixed(1)+','+SY(R[2][i]).toFixed(1)}
      mh+='<path d="'+d+'" fill="none" stroke="var(--'+(cls==='you'?'you':'bot')+')" stroke-width="'+U(2).toFixed(2)+'" stroke-dasharray="'+U(4).toFixed(1)+' '+U(3).toFixed(1)+'"/>';
      rideLabs.push([x+off,y,'→ '+sn(w.to)+' '+hm(w.arr),pl==='claude'?[1,3,0,2]:[0,2,1,3]])}
    else if(w&&w.mode==='ride'){const x2=SX(w.to),y2=SY(w.to);x=SX(w.from);y=SY(w.from);mh+='<line x1="'+x+'" y1="'+y+'" x2="'+x2+'" y2="'+y2+'" stroke="var(--'+(cls==='you'?'you':'bot')+')" stroke-width="'+U(2).toFixed(2)+'" stroke-dasharray="'+U(4).toFixed(1)+' '+U(3).toFixed(1)+'"/>'}
    dot(x+off,y,cls,txt)}
  const showDest=S.dest!=null&&!RPS&&(tool==='travel'||!planOn());
  if(showDest){const x=SX(S.dest),y=SY(S.dest);take([x-U(8),y-U(8),x+U(8),y+U(8)]);
    marks.unshift('<circle cx="'+x+'" cy="'+y+'" r="'+U(7).toFixed(2)+'" fill="none" stroke="var(--plan)" stroke-width="'+U(2.5).toFixed(2)+'"/>');mh+=lab(S.dest,' dest')}
  const labs=new Map();if(RPS){for(const pl of ['claude','jeff'])if(!RPS.pos[pl].ride)labs.set(RPS.pos[pl].st,pl==='jeff'?U(5):-U(5))}
  else if(!TV){if(!S.lp&&S.proj&&S.proj.end&&S.proj.recs.length)labs.set(S.proj.end.at,0);if(bot&&!(bot.where&&bot.where.mode==='ride'))labs.set(bot.at,-U(5));if(me&&!(me.where&&me.where.mode==='ride'))labs.set(me.at,U(5));if(showDest)labs.delete(S.dest)}
  for(const [s,off] of labs)mh+=lab(s,'',off);
  for(const [x,y,t,pf] of rideLabs)mh+=put(x,y,t,11.5,'',U(14),pf);
  mh+=marks.join('');
  // prefecture names: grow with zoom; drawn only where the name fits its prefecture and clears other labels
  const pfs=Math.min(26,12+3.2*zl);let ph='';const myP=me?spref(me.at):-1,botP=bot?spref(bot.at):-1;
  const pord=PREFS.filter(p=>PCEN[p]).sort((a,b)=>((b===myP)*2+(b===botP)-(a===myP)*2-(a===botP))||(PAREA[b]-PAREA[a]));
  for(const p of pord){const c=PCEN[p];const x0=PX(c[0]),y0=PY(c[1]);if(!inView(x0,y0,U(200)))continue;
    const nm=pn(p).toUpperCase();const wpx=nm.length*pfs*0.74;if(PBW[p]*ppu<wpx*0.6)continue;
    const hw=U(wpx/2),hh=U(pfs*0.6);let x=null,y=null;
    for(const [fx,fy] of [[0,0],[0,-2.2],[0,2.2],[-0.6,0],[0.6,0],[0,-4.4],[0,4.4]]){const cx=x0+fx*hw,cy=y0+fy*hh;
      if((fx||fy)&&!inRing(PRING[p],cx,cy))continue;const bx=[cx-hw,cy-hh,cx+hw,cy+hh];if(!boxIn(bx)||!free(bx))continue;take(bx);x=cx;y=cy;break}
    if(x===null)continue;
    const a=uA(p),b=uB(p);
    ph+='<text class="pfl'+(a&&b?' both':a?' you':b?' bot':'')+'" x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" font-size="'+U(pfs).toFixed(2)+'" stroke-width="'+U(4).toFixed(2)+'">'+esc(nm)+'</text>'}
  // stations where the highlighted challenge can be done
  let qh='';const HS=!RPS&&S.showC&&S.pub&&(S.pub.board.includes(S.showC)||(me&&me.apprentice.includes(S.showC)))?qStations(S.showC):null;
  if(S.showC&&!HS)S.showC=null;
  if(HS){const qr=U(zl>=2.2?5.5:3.2);const inv=HS.filter(s=>inView(SX(s),SY(s),0));
    for(const s of inv)qh+='<circle class="qdot" cx="'+SX(s).toFixed(1)+'" cy="'+SY(s).toFixed(1)+'" r="'+qr.toFixed(2)+'" stroke-width="2"/>';
    if(zl>=1.3&&inv.length<=250){const fs=11.5;for(const s of inv.slice().sort((a,b)=>IMP[b]-IMP[a])){const x=SX(s),y=SY(s);const nm=ST[s][0];const tw=U(nm.length*fs*0.56),th=U(fs*1.15),g=U(7);
        for(const [tx,ty,an,b] of [[x+g,y+th*0.32,'start',[x+g-U(1),y-th/2,x+g+tw,y+th/2]],[x-g,y+th*0.32,'end',[x-g-tw,y-th/2,x-g+U(1),y+th/2]]]){if(!free(b))continue;take(b);
          qh+='<text class="slab" x="'+tx.toFixed(1)+'" y="'+ty.toFixed(1)+'" text-anchor="'+an+'" font-size="'+U(fs).toFixed(2)+'" stroke-width="'+U(3).toFixed(2)+'">'+esc(nm)+'</text>';break}}}}
  const mn=$('mapNote');const mkey=HS?S.showC+'|'+HS.length:'';if(mn&&mn.dataset.k!==mkey){mn.dataset.k=mkey;mn.hidden=!HS;
    if(HS){mn.innerHTML='<span><b>'+esc(CH[S.showC].name)+'</b>: '+HS.length+' stations</span><button class="xbtn" id="mnX" aria-label="Stop showing">'+uico('close')+'</button>';$('mnX').onclick=()=>{S.showC=null;renderTool();drawDynamic()}}}
  // stations when zoomed in: dots for all, names for the important ones (all names once close)
  let sh='';
  if(zl>=2.2){const all=zl>=3.4;const fs=Math.min(13.5,11+0.9*(zl-2.2));const dots=[];let tried=0;
    for(let i=0;i<NS;i++){const x=SX(i),y=SY(i);if(inView(x,y,0)&&!SKST.has(i))dots.push('<circle class="sdot" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="'+U(2.3).toFixed(2)+'"/>')}
    if(dots.length<2000)sh+=dots.join('');
    for(const i of BYIMP){if(!all&&IMP[i]<300&&ST[i][5]<14)break;const x=SX(i),y=SY(i);if(!inView(x,y,0)||labs.has(i)||i===S.dest)continue;if(++tried>900)break;
      const nm=ST[i][0];const tw=U(nm.length*fs*0.56),th=U(fs*1.15),g=U(5);
      const cands=[[x+g,y+th*0.32,'start',[x+g-U(1),y-th/2,x+g+tw,y+th/2]],[x-g,y+th*0.32,'end',[x-g-tw,y-th/2,x-g+U(1),y+th/2]],
        [x,y-g-th*0.22,'middle',[x-tw/2,y-g-th,x+tw/2,y-g]],[x,y+g+th*0.78,'middle',[x-tw/2,y+g,x+tw/2,y+g+th]]];
      for(const [tx,ty,an,b] of cands){if(!free(b))continue;take(b);
        sh+='<text class="slab" x="'+tx.toFixed(1)+'" y="'+ty.toFixed(1)+'" text-anchor="'+an+'" font-size="'+U(fs).toFixed(2)+'" stroke-width="'+U(3).toFixed(2)+'">'+esc(nm)+'</text>';break}}}
  // Shinkansen stops get a ring with a red centre, at every zoom; the red line only passes the other stations
  {const q=Math.max(0.5,Math.min(1,ppu/0.62)),r1=U(zl>=2.2?5.2:3.6*q),r2=U(zl>=2.2?2.1:1.4*q);for(const i of SKST){const x=SX(i),y=SY(i);if(!inView(x,y,0))continue;
    sh+='<circle class="skdot" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="'+r1.toFixed(2)+'" stroke-width="'+(zl>=2.2?2.4:(1.8*q).toFixed(2))+'"/><circle class="skdot in" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="'+r2.toFixed(2)+'"/>'}}
  $('gDyn').innerHTML=h+sh+qh+ph+mh}
// a team's rides along the stops of each train (kept until it has made another one)
const TRP={};function trailPath(pl,tr){const k=(S.race||'')+'|'+tr.length+'|'+tr[tr.length-1][0];if(!TRP[pl]||TRP[pl].k!==k)TRP[pl]={k,d:rpPath(rpTrack({trail:tr}),1e12)};return TRP[pl].d}
// the game time the live map shows: your view's decision time, or the race clock
function liveT(){return S.lp?S.lp.t:S.V&&S.V.t!=null?Math.max(S.V.t,(S.pub&&S.pub.now)||0):((S.pub&&S.pub.now)||0)}
// a team on a ride: where its train is at time T (the replay's interpolation between consecutive timetabled stops)
function livePos(w,T){const tk=rpTrack({trail:[[0,w.from,null],[0,w.to,[w.r,w.k,w.d,w.b,w.a]]]});return rpPos(tk,T)}
function initMap(){const svg=$('mapSvg');svg.innerHTML='<rect x="-5000" y="-5000" width="12000" height="12000" fill="var(--sea)"/><g id="gStatic"></g><g id="gDyn"></g><g id="gMove"></g>';
  drawStatic();fitAll();
  const ptrs=new Map();let drag=null,pinch=null;
  const mid=()=>{const a=[...ptrs.values()];return {x:(a[0].x+a[1].x)/2,y:(a[0].y+a[1].y)/2,d:Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y)}};
  svg.addEventListener('pointerdown',e=>{mapHeld();ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});try{svg.setPointerCapture(e.pointerId)}catch(_){}
    if(ptrs.size===2){const m=mid();const r=svg.getBoundingClientRect();pinch={d0:Math.max(m.d,1),v:Object.assign({},VIEW),ax:VIEW.x+(m.x-r.left)/r.width*VIEW.w,ay:VIEW.y+(m.y-r.top)/r.height*VIEW.h};drag=null}
    else if(ptrs.size===1)drag={x:e.clientX,y:e.clientY,v:Object.assign({},VIEW),moved:false}});
  svg.addEventListener('pointermove',e=>{if(!ptrs.has(e.pointerId))return;ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});const r=svg.getBoundingClientRect();
    if(pinch&&ptrs.size===2){const m=mid();const w=pinch.v.w*pinch.d0/Math.max(m.d,1);const h=w*pinch.v.h/pinch.v.w;
      const x=pinch.ax-(m.x-r.left)/r.width*w,y=pinch.ay-(m.y-r.top)/r.height*h;setView({cx:x+w/2,cy:y+h/2,w});return}
    if(!drag)return;const dx=(e.clientX-drag.x)*drag.v.w/r.width,dy=(e.clientY-drag.y)*drag.v.h/r.height;
    if(Math.abs(e.clientX-drag.x)+Math.abs(e.clientY-drag.y)>4){drag.moved=true;svg.classList.add('drag')}
    if(drag.moved)setView({cx:drag.v.x+drag.v.w/2-dx,cy:drag.v.y+drag.v.h/2-dy,w:drag.v.w})});
  const up=e=>{ptrs.delete(e.pointerId);svg.classList.remove('drag');if(drag&&!drag.moved&&!pinch&&e.type==='pointerup')mapClick(e);
    if(ptrs.size<2)pinch=null;drag=null};
  svg.addEventListener('pointerup',up);svg.addEventListener('pointercancel',up);
  svg.addEventListener('wheel',e=>{e.preventDefault();mapHeld();const f=e.deltaY>0?1.2:1/1.2;const q=toMap(e);
    const w=VIEW.w*f;const cx=q.x-(q.x-(VIEW.x+VIEW.w/2))*f,cy=q.y-(q.y-(VIEW.y+VIEW.h/2))*f;setView({cx,cy,w})},{passive:false});
  document.querySelector('#map .zoomers').addEventListener('click',mapHeld,true);document.querySelector('#map .mapctl').addEventListener('click',mapHeld,true);
  $('zIn').onclick=()=>setView({cx:VIEW.x+VIEW.w/2,cy:VIEW.y+VIEW.h/2,w:VIEW.w/1.5});
  $('zOut').onclick=()=>setView({cx:VIEW.x+VIEW.w/2,cy:VIEW.y+VIEW.h/2,w:VIEW.w*1.5});
  $('zAll').onclick=fitAll;$('zMe').onclick=()=>{const m=ME();if(m)centerOn(m.at,260)};$('zBot').onclick=()=>{const b=BOT();if(b)centerOn(b.at,260)};
  const key=on=>{const k=$('mapKey');k.hidden=!on;$('zKey').setAttribute('aria-expanded',on)};$('zKey').onclick=()=>key($('mapKey').hidden);$('mapKeyX').onclick=()=>key(false);
  document.addEventListener('keydown',e=>{if(e.key==='Escape')key(false)});
  // whenever the map changes size (window, phone turned, drag handle), keep its centre and redraw once a frame
  let sz='',raf=0;new ResizeObserver(()=>{const r=svg.getBoundingClientRect(),z=Math.round(r.width)+'x'+Math.round(r.height);if(z===sz||!r.width)return;sz=z;if(!raf)raf=requestAnimationFrame(()=>{raf=0;setView({cx:VIEW.x+VIEW.w/2,cy:VIEW.y+VIEW.h/2,w:VIEW.w})})}).observe(svg);initHandle()}
// ---------------------------------------------------------------- layout: phone (map pinned on top, one tool at a time) or wide (map left, desk right)
const WIDEQ=window.matchMedia('(min-width:980px),(min-width:700px) and (max-height:520px)');
const isWide=()=>WIDEQ.matches;
function layout(){const c=document.documentElement.classList,w=isWide();c.toggle('wide',w);c.toggle('phone',!w);measure()}
// the height of the bar that stays at the top, for everything pinned under it
function measure(){const el=isWide()?document.querySelector('.top'):$('stats');if(el)document.documentElement.style.setProperty('--toph',Math.floor(el.getBoundingClientRect().height)+'px')}
layout();WIDEQ.addEventListener('change',()=>{layout();renderAll()});new ResizeObserver(measure).observe($('stats'));
// the handle under the map (phone): drag it for a taller or shorter map, tap it to switch between the two, arrow keys work too
const MAPH=[0.35,0.64];
function setMapH(f,save){f=Math.max(0.16,Math.min(0.72,f));document.documentElement.style.setProperty('--maph','calc('+(f*100).toFixed(1)+' * var(--vu))');$('mapHandle').setAttribute('aria-valuenow',Math.round(f*100));if(save)lsSet('jljn-maph',f.toFixed(3))}
function initHandle(){const h=$('mapHandle');const sv=parseFloat(lsGet('jljn-maph'));setMapH(sv>0?sv:MAPH[0]);h.setAttribute('aria-valuemin',16);h.setAttribute('aria-valuemax',72);
  const cur=()=>$('map').getBoundingClientRect().height/window.innerHeight;let d=null;const flip=()=>setMapH(cur()>(MAPH[0]+MAPH[1])/2?MAPH[0]:MAPH[1],true);
  h.addEventListener('pointerdown',e=>{d={y:e.clientY,f:cur(),m:false};try{h.setPointerCapture(e.pointerId)}catch(_){}});
  h.addEventListener('pointermove',e=>{if(!d)return;if(Math.abs(e.clientY-d.y)>4)d.m=true;if(d.m)setMapH(d.f+(e.clientY-d.y)/window.innerHeight)});
  h.addEventListener('pointerup',()=>{if(!d)return;const m=d.m;d=null;if(m)setMapH(cur(),true);else flip()});h.addEventListener('pointercancel',()=>{d=null});
  h.addEventListener('keydown',e=>{const k={ArrowUp:-0.04,ArrowDown:0.04}[e.key];if(k){e.preventDefault();setMapH(cur()+k,true)}else if(e.key==='Enter'||e.key===' '){e.preventDefault();flip()}})}
function toMap(e){const svg=$('mapSvg');const r=svg.getBoundingClientRect();return {x:VIEW.x+(e.clientX-r.left)/r.width*VIEW.w,y:VIEW.y+(e.clientY-r.top)/r.height*VIEW.h}}
function mapClick(e){if(S.replay)return;const p=toMap(e);let best=-1,bd=Infinity;const r=$('mapSvg').getBoundingClientRect();const tol=14*VIEW.w/(r.width||1000);
  for(let i=0;i<NS;i++){const dx=SX(i)-p.x,dy=SY(i)-p.y;const d=dx*dx+dy*dy;if(d<bd){bd=d;best=i}}
  if(best<0||Math.sqrt(bd)>tol*2.5)return;
  if(curTool()==='route'){if(routeOn()&&S.rp)rpMapTap(best);return}
  if(planOn()&&S.proj)goTo(best);else{S.dest=best;drawDynamic()}}
