// ---------------------------------------------------------------- replay (finished races)
// A finished race played back on the map: both teams' trains (positions between stops from the timetable), prefectures
// colouring in as they were unlocked, what each team was doing, and the news, on a time bar with a chart of prefectures
// unlocked. Data: the race's result record (DB results/<race>: trails, unlock times, attempts, public news).
const RP_SPEEDS=[['Slow',60],['Normal',150],['Fast',420]];
function rpTrack(tm){const rides=[];if(!tm||!tm.trail||!tm.trail.length)return {start:null,rides};
  // results v3 carry each ride resolved with the race's own data; older records fall back to today's timetable
  if(tm.paths){for(const [name,kind,p] of tm.paths)if(p.length)rides.push({dep:p[0][0],arr:p[p.length-1][0],from:p[0][1],to:p[p.length-1][1],pts:p,name,kind});
    return {start:tm.trail[0][1],rides}}
  for(const e of tm.trail){const x=e[2];if(!x)continue;const [r,k,d,b,a]=x;const R=RT[r];if(!R||!TRd(R,d).length)continue;const base=d*DAY+TRd(R,d)[k];const p=[];
    for(let i=b;i<=a;i++){if(i>b)p.push([base+R[3][i],R[2][i]]);if(i<a)p.push([base+R[4][i],R[2][i]])}
    rides.push({dep:p[0][0],arr:p[p.length-1][0],from:R[2][b],to:R[2][a],pts:p,name:R[0],kind:R[1],x})}
  return {start:tm.trail[0][1],rides}}
function rpPos(tk,T){let st=tk.start;
  for(const R of tk.rides){if(R.dep>T)break;if(R.arr<=T){st=R.to;continue}
    const p=R.pts;for(let j=0;j<p.length-1;j++)if(p[j][0]<=T&&T<=p[j+1][0]){const a=p[j][1],b=p[j+1][1];const f=p[j+1][0]>p[j][0]?(T-p[j][0])/(p[j+1][0]-p[j][0]):0;
      return {st:f<0.5?a:b,ride:R,x:SX(a)+(SX(b)-SX(a))*f,y:SY(a)+(SY(b)-SY(a))*f}}
    break}
  return {st,ride:null,x:SX(st),y:SY(st)}}
function rpPath(tk,T,pos){if(tk.start==null)return '';let d='M'+SX(tk.start).toFixed(1)+','+SY(tk.start).toFixed(1);
  for(const R of tk.rides){if(R.dep>T)break;const p=R.pts;
    for(let j=1;j<p.length;j++){if(p[j][0]<=T)d+='L'+SX(p[j][1]).toFixed(1)+','+SY(p[j][1]).toFixed(1);else{d+='L'+pos.x.toFixed(1)+','+pos.y.toFixed(1);return d}}}
  return d}
function rpState(){const R=S.replay;if(R.cache&&R.cache.T===R.T)return R.cache;const T=R.T,o={T,pos:{},path:{},U:{},n:{}};
  for(const pl of ['jeff','claude']){const tk=R.tracks[pl];const P=rpPos(tk,T);o.pos[pl]=P;o.path[pl]=rpPath(tk,T,P);
    const un=(R.doc.teams[pl].unlocks||[]).filter(u=>u[0]<=T);o.U[pl]=new Set(un.map(u=>u[1]));o.n[pl]=un.length}
  return R.cache=o}
function rpDoing(pl,T,P){const tm=S.replay.doc.teams[pl];
  if(tm.finished!=null&&T>=tm.finished)return 'Reached Wakkanai at '+fmtS(tm.finished,T);
  if(P.ride){const R=P.ride;return 'On the '+R.name+' '+sn(R.from)+' → '+sn(R.to)+', arriving '+hm(R.arr)}
  const a=(tm.attempts||[]).find(x=>x[0]<=T&&T<x[1]);if(a)return 'Attempting “'+(CH[a[2]]?CH[a[2]].name:a[2])+'” at '+sn(P.st);
  const m=((T%DAY)+DAY)%DAY;if(m<C.T_START||m>=C.T_END)return 'Night at '+sn(P.st);
  return 'At '+sn(P.st)}
function startReplay(race){const doc=S.results.find(r=>r.race===race);if(!doc)return;stopReplay(true);if(S.lp){lpStop();renderAll()}
  const tracks={jeff:rpTrack(doc.teams.jeff),claude:rpTrack(doc.teams.claude)};
  let end=doc.end||0;for(const pl of ['jeff','claude']){const tm=doc.teams[pl];if(tm.finished!=null)end=Math.max(end,tm.finished);const rs=tracks[pl].rides;if(rs.length)end=Math.max(end,rs[rs.length-1].arr)}
  const start=doc.start||C.T_START;
  S.replay={doc,tracks,start,end:Math.max(end,start+60),T:start,playing:true,speed:RP_SPEEDS[1][1],raf:null,last:null,drawn:0,cache:null,
    news:(doc.news||[]).slice().sort((a,b)=>a.t-b.t||(a.n||0)-(b.n||0))};
  S.showC=null;closeDrawer();fitAll();renderReplay();renderTray();window.scrollTo(0,0);rpTick()}
function stopReplay(quiet){const R=S.replay;if(R&&R.raf)cancelAnimationFrame(R.raf);S.replay=null;if(!quiet){renderReplay();renderTray();const m=ME();if(m)centerOn(m.at,700);else drawDynamic()}}
function renderReplayIf(){if(!S.replay&&!$('replayBox').hidden)renderReplay()}
function rpSkipNight(T){const m=((T%DAY)+DAY)%DAY;if(m>=C.T_END+C.LEEWAY)return (dayOf(T)+1)*DAY+C.T_START;if(m<C.T_START)return dayOf(T)*DAY+C.T_START;return T}
function rpTick(){const R=S.replay;if(!R||R.raf||!R.playing)return;
  R.raf=requestAnimationFrame(now=>{R.raf=null;if(S.replay!==R||!R.playing)return;
    if(R.last!==null){R.T=Math.min(R.end,rpSkipNight(R.T+Math.min(100,now-R.last)/1000*R.speed));if(R.T>=R.end){R.T=R.end;R.playing=false}}
    R.last=now;if(now-R.drawn>45||!R.playing){R.drawn=now;updateReplay()}if(R.playing)rpTick()})}
function rpSet(T){const R=S.replay;if(!R)return;R.T=Math.max(R.start,Math.min(R.end,Math.round(T)));R.playing=false;R.last=null;updateReplay()}
function rpX(t){const R=S.replay;return 8+(t-R.start)/(R.end-R.start)*(R.cw-40)}
function rpChart(){const R=S.replay,doc=R.doc;const H=118,top=10,bot=22;const mx=Math.max(5,...['jeff','claude'].map(pl=>(doc.teams[pl].unlocks||[]).length));
  const Y=n=>top+(H-top-bot)*(1-n/mx);let g='';const pxd=(R.cw-40)*DAY/(R.end-R.start);const every=pxd<24?2:1,short=pxd<56;
  for(let d=dayOf(R.start);d<=dayOf(R.end);d++){const a=Math.max(R.start,d*DAY+C.T_END),b=Math.min(R.end,(d+1)*DAY+C.T_START);if(b>a)g+='<rect class="rpnight" x="'+rpX(a).toFixed(1)+'" y="'+top+'" width="'+(rpX(b)-rpX(a)).toFixed(1)+'" height="'+(H-top-bot)+'"/>';
    const t8=d*DAY+C.T_START;if(t8>=R.start&&t8<=R.end&&d%every===0)g+='<text class="rpday" x="'+(rpX(t8)+2).toFixed(1)+'" y="'+(H-7)+'">'+(short?'D':'Day ')+(d+1)+'</text>'}
  for(const n of [0,Math.round(mx/2),mx])g+='<text class="rpday" x="'+(R.cw-4)+'" y="'+(Y(n)+3).toFixed(1)+'" text-anchor="end">'+n+'</text>';
  for(const [pl,cls] of [['claude','bot'],['jeff','you']]){const un=(doc.teams[pl].unlocks||[]).slice().sort((a,b)=>a[0]-b[0]);let d='M'+rpX(R.start).toFixed(1)+','+Y(0).toFixed(1);let n=0;
    for(const u of un){d+='H'+rpX(u[0]).toFixed(1)+'V'+Y(++n).toFixed(1)}const fin=doc.teams[pl].finished;d+='H'+rpX(fin!=null?Math.min(fin,R.end):R.end).toFixed(1);
    g+='<path class="rpline '+cls+'" d="'+d+'"/>';if(fin!=null)g+='<circle class="mk '+cls+'" cx="'+rpX(fin).toFixed(1)+'" cy="'+Y(n).toFixed(1)+'" r="5"><title>'+esc((pl==='jeff'?'You':'Claude bot')+' reached Wakkanai '+fmtT(fin))+'</title></circle>'}
  for(const e of R.news)if(e.kind==='rules')g+='<path class="rprule" d="M'+rpX(e.t).toFixed(1)+','+(top-1)+'l-4,-7h8z"><title>'+esc(fmtS(e.t)+' '+e.text)+'</title></path>';
  return '<svg viewBox="0 0 '+R.cw+' '+H+'" id="rpSvg" role="img" aria-label="Prefectures unlocked over time, both teams">'+g+'<line id="rpCur" class="rpcur" x1="0" x2="0" y1="'+(top-4)+'" y2="'+(H-bot+2)+'"/></svg>'}
function renderReplay(){const el=$('replayBox');const R=S.replay;if(!el)return;if(!R){el.hidden=true;el.innerHTML='';return}el.hidden=false;
  const r=R.doc.result||{};const res=r.winner==='tie'?'shared win':r.winner==='jeff'?'you won':'the bot won';
  el.innerHTML='<div class="spread"><div style="min-width:0"><h2>Replay of race '+esc(R.doc.race)+': '+esc(res)+'</h2><div class="rpclock mono" id="rpClock"></div></div>'+
    '<div class="row"><button class="btn add" id="rpPlay"></button><select id="rpSpeed" aria-label="Replay speed">'+RP_SPEEDS.map(([n,v])=>'<option value="'+v+'"'+(v===R.speed?' selected':'')+'>'+n+'</option>').join('')+'</select><button class="btn" id="rpExit">Exit replay</button></div></div>'+
    '<input type="range" id="rpSlider" class="rpslider" min="'+R.start+'" max="'+R.end+'" step="1" aria-label="Race time">'+
    '<div class="rpchart" id="rpChart"></div>'+
    '<div class="small muted rpkey"><span><i class="swl" style="background:var(--you)"></i>You</span><span><i class="swl" style="background:var(--bot)"></i>The bot</span><span>Prefectures unlocked; nights shaded'+(R.news.some(e=>e.kind==='rules')?'; ▾ rule change':'')+'</span></div>'+
    '<div class="rpteams" id="rpTeams"></div><div class="rpphoto photo" id="rpPhoto"></div><ul class="feed rpnews" id="rpNews"></ul>';
  $('rpPlay').onclick=()=>{if(R.playing){R.playing=false}else{if(R.T>=R.end)R.T=R.start;R.playing=true;R.last=null;rpTick()}updateReplay()};
  $('rpSpeed').onchange=e=>{R.speed=+e.target.value};$('rpExit').onclick=()=>stopReplay();
  $('rpSlider').oninput=e=>rpSet(+e.target.value);
  rpDrawChart();updateReplay()}
function rpDrawChart(){const R=S.replay,box=$('rpChart');if(!R||!box)return;R.cw=Math.max(280,Math.round(box.clientWidth||600));box.innerHTML=rpChart();
  const sv=$('rpSvg');let drag=false;const at=e=>{const b=sv.getBoundingClientRect();rpSet(R.start+((e.clientX-b.left)/b.width*R.cw-8)/(R.cw-40)*(R.end-R.start))};
  sv.addEventListener('pointerdown',e=>{drag=true;try{sv.setPointerCapture(e.pointerId)}catch(_){}at(e)});sv.addEventListener('pointermove',e=>{if(drag)at(e)});
  sv.addEventListener('pointerup',()=>{drag=false});sv.addEventListener('pointercancel',()=>{drag=false})}
window.addEventListener('resize',()=>{if(S.replay){rpDrawChart();updateReplay()}});
function updateReplay(){const R=S.replay;if(!R||!$('rpClock'))return;const T=R.T;R.cache=null;const st=rpState();
  $('rpClock').textContent=fmtT(T)+(isWe(dayOf(T))&&R.doc&&+String(R.doc.rules||'').split('-').pop()>=16?', weekend timetable':'');$('rpClock').classList.toggle('wkc',isWe(dayOf(T)));$('rpPlay').textContent=R.playing?'Pause':(T>=R.end?'Play again':'Play');
  const sl=$('rpSlider');if(+sl.value!==T)sl.value=T;$('rpCur').setAttribute('x1',rpX(T).toFixed(1));$('rpCur').setAttribute('x2',rpX(T).toFixed(1));
  $('rpTeams').innerHTML=[['jeff','you','You'],['claude','bot','Claude bot']].map(([pl,cls,nm])=>'<div class="rpteam"><span class="tdot '+cls+'"></span><b>'+nm+'</b> <span class="mono">'+st.n[pl]+'</span> <span class="muted small">unlocked</span><div class="small">'+esc(rpDoing(pl,T,st.pos[pl]))+'</div></div>').join('');
  // your photo at your latest stop (only rebuilt when the stop changes)
  if(!R.stops)R.stops=jeffStops(R.doc.teams.jeff.trail||[],null,R.doc.teams.jeff.paths);let ps=null;
  if(!st.pos.jeff.ride)for(const x of R.stops){if(x[0]<=T)ps=x;else break}
  if(ps&&ps[1]!==st.pos.jeff.st)ps=null;
  const pk=ps?ps[1]+'|'+((photoOf(ps[1])||{}).a||(photoOf(ps[1])||{}).pk||''):'';const rph=$('rpPhoto');
  if(rph&&rph.dataset.k!==pk){rph.dataset.k=pk;rph.innerHTML=ps&&hasPh(photoOf(ps[1]))?photoHtml(ps[1],ps[0],false):'';hydratePk()}
  let i=R.news.length;while(i>0&&R.news[i-1].t>T)i--;const nw=R.news.slice(Math.max(0,i-6),i).reverse();
  $('rpNews').innerHTML=nw.length?nw.map(e=>'<li><span class="tm">'+esc(fmtS(e.t))+'</span><span>'+esc(e.text)+'</span></li>').join(''):'<li><span class="tm"></span><span class="muted">The race is about to begin.</span></li>';
  drawDynamic()}
