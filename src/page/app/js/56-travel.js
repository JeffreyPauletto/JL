// ---------------------------------------------------------------- travelling (29 Dec 2026, Jeff's request: "so it feels more like movement and
// less like teleporting"). What happened since this device last showed the race is played back in order: your rides at the replay's
// slow speed, with both teams moving on the map, and the attempts between them as in 55-live.js. S.lp.segs holds attempts
// {A,n,end,live} and stretches of travel {tv,from,to}. During travel S.lp.A is null, S.lp.x the exact time, S.lp.t its minute.
// Game minutes a second: the replay's Slow on your trains (but never under TV_MIN ms for one), its Normal while only the bot moves,
// faster when nobody does.
const TV_IDLE=300,TV_MIN=600;
const tvOn=()=>!!(S.lp&&!S.lp.A&&!S.replay);
function teamTrack(b){if(!b)return null;const tr=b.trail.slice(),w=b.where||{};if(w.mode==='ride'&&w.r!=null)tr.push([0,w.to,[w.r,w.k,w.d,w.b,w.a]]);return rpTrack({trail:tr})}
// which prefectures a team has unlocked after time T, from the news: they are not shown yet
const PF_LONG=Object.keys(PF).map(Number).sort((a,b)=>pn(b).length-pn(a).length);
function lateUnl(pl,T){const out=new Set(),after=(s,k)=>{const i=s.indexOf(k);if(i>=0){const r=s.slice(i+k.length),p=PF_LONG.find(p=>r.startsWith(pn(p)));if(p!=null)out.add(p)}};
  for(const e of NEWS()){if(!(e.t>T))continue;const x=e.text||'';
    if(e.kind==='chal_ok'){if(e.pl===pl&&e.pref!=null)out.add(e.pref)}else if(e.kind==='card'&&e.pl===pl)after(x,'unlocked ');
    else if(e.kind==='curse'&&/Magic Mirror: .* also unlocks /.test(x)&&(/Magic Mirror: Claude bot also/.test(x)?'claude':'jeff')===pl)after(x,' also unlocks ')}
  return out}
const rideNow=P=>{const [r,k,d,b,a]=P.ride.x;return {mode:'ride',from:P.ride.from,to:P.ride.to,dep:P.ride.dep,arr:P.ride.arr,name:P.ride.name,r,k,d,b,a}};
// a team as it was at time T
function teamAt(b,tk,T,pl){const P=rpPos(tk,T),late=lateUnl(pl,T),m=((T%DAY)+DAY)%DAY;
  return Object.assign({},b,{at:P.st,where:P.ride?rideNow(P):{mode:m<C.T_START||m>=C.T_END?'night':'idle',at:P.st},trail:b.trail.filter(e=>!e[0]||e[0]<=T),
    unlocked:b.unlocked.filter(p=>!late.has(p)),finished:b.finished!=null&&b.finished<=T?b.finished:null})}
// ---- what to play: the attempts not shown yet (q), and the travel before, between and after them. a: when this device last looked
function lpTimeline(a,q){const V=S.V,me=ME0(),t1=S.pub.phase==='finished'&&me.finished!=null?me.finished:V.t;if(!a||a.t>t1)return q;
  const mk=teamTrack(me),tk=teamTrack(S.pub.teams.claude),out=[];let p=a.t;
  const moves=(t,x,y)=>t.rides.filter(r=>r.dep<y&&r.arr>x);
  // worth showing: you are on a train in it, or the bot moves on the part of the map you are looking at
  const seen=(x,y)=>moves(mk,x,y).length||moves(tk,x,y).some(r=>r.pts.some(s=>s[0]>=x&&s[0]<=y&&onMap(s[1])));
  const add=(x,y)=>{if(y>x&&seen(x,y))out.push({tv:1,from:x,to:y})};
  for(const x of q){add(p,x.n?x.A.ev[x.n-1][0]:x.A.t0);out.push(x);p=Math.max(p,x.end)}
  add(p,t1);return out}
const onMap=s=>{const x=SX(s),y=SY(s);return x>=VIEW.x&&x<=VIEW.x+VIEW.w&&y>=VIEW.y&&y<=VIEW.y+VIEW.h};
// comfortably on the map: clear of its edges and of the buttons at the top
const wellOn=(x0,y0,x1,y1)=>x0>=VIEW.x+VIEW.w*.1&&x1<=VIEW.x+VIEW.w*.9&&y0>=VIEW.y+VIEW.h*.2&&y1<=VIEW.y+VIEW.h*.88;
// ---- one stretch of travel
function tvSeg(){const L=S.lp,x=L.segs[L.i];Object.assign(L,{A:null,x:x.from,t:Math.floor(x.from),last:0,hold:0,key:'',mv:L.mk.rides.filter(r=>r.dep<x.to&&r.arr>x.from)});L.bt=null;
  const v=L.held?null:tvFrame(L.mv,x.from,x.to);const go=()=>{if(S.lp===L&&L.segs[L.i]===x&&!L.raf)L.raf=requestAnimationFrame(tvTick)};
  drawDynamic();drawMove();if(v){if(L.w0==null)L.w0=VIEW.w;viewTo(v,420,go)}else go()}
// the view that shows the whole trip; null when the present one already does
function tvFrame(rides,t0,t1){const p=[];for(const r of rides)r.pts.forEach((s,j)=>{const nx=r.pts[j+1],pv=r.pts[j-1];if((!nx||nx[0]>=t0)&&(!pv||pv[0]<=t1))p.push(s[1])});if(!p.length)return null;
  const X=p.map(SX),Y=p.map(SY),x0=Math.min(...X),x1=Math.max(...X),y0=Math.min(...Y),y1=Math.max(...Y);if(wellOn(x0,y0,x1,y1))return null;
  const w=Math.max(VIEW.w,(x1-x0)/.78,(y1-y0)/.66*VIEW.w/VIEW.h),h=w*VIEW.h/VIEW.w;return {cx:(x0+x1)/2,cy:(y0+y1)/2-h*.04,w}}
// how fast the clock runs at time T, and the moment the pace changes next
function tvPace(L,T,to){const my=L.mv.find(r=>r.dep<=T&&T<r.arr);if(my)return [Math.min(RP_SPEEDS[0][1],(my.arr-my.dep)*1000/TV_MIN),my.arr];
  const nx=L.mv.find(r=>r.dep>T),e=nx?nx.dep:to;if(e-T<=30)return [RP_SPEEDS[0][1],e];
  const P=rpPos(L.tk,T);if(P.ride&&onMap(P.st))return [RP_SPEEDS[1][1],Math.min(e,P.ride.arr)];const bn=L.tk.rides.find(r=>r.dep>T);return [TV_IDLE,Math.min(e,bn?bn.dep:e)]}
function tvTick(now){const L=S.lp;if(!L||L.A)return;L.raf=0;const x=L.segs[L.i];
  if(L.skip){L.x=x.to;L.hold=1e9}
  else if(L.last&&L.x<x.to){let left=Math.min(100,now-L.last)/1000;for(let g=0;left>1e-6&&L.x<x.to&&g<8;g++){const [v,e]=tvPace(L,L.x,x.to),lim=Math.min(e,x.to),d=Math.min(left,(lim-L.x)/v);L.x=d<left?lim:L.x+d*v;left-=Math.max(d,1e-4);
      const n=rpSkipNight(L.x);if(n!==L.x)L.x=Math.min(x.to,n)}}
  else if(L.x>=x.to)L.hold+=L.last?Math.min(100,now-L.last):0;
  L.last=now;L.t=Math.floor(L.x);tvPaint();
  if(L.x<x.to||L.hold<380){L.raf=requestAnimationFrame(tvTick);return}
  if(L.i<L.segs.length-1){L.i++;L.skip=false;const back=L.segs[L.i].tv?null:tvBack(L.segs[L.i].A.at);lpSeg();renderHeader();renderDecideInner();drawDynamic();drawMove();if(back)viewTo(back,320);return}
  lpEnd()}
// the header clock, both markers and the line at the desk every frame; the rest only when something has changed
function tvPaint(){const L=S.lp,b=document.querySelector('#stats .bclock b');if(b)b.textContent=hm(L.t);
  const me=ME(),bot=BOT(),k=[me.where.mode,me.where.dep||'',me.trail.length,me.unlocked.length,spref(me.at),bot.where.mode,bot.where.dep||'',bot.trail.length,bot.unlocked.length,dayOf(L.t)].join('|');
  if(k!==L.key){L.key=k;renderHeader();renderSide();const el=$('tvBox');if(el)el.outerHTML=tvHtml();else renderDecideInner();lvBind();drawDynamic()}
  tvLine();drawMove()}
// once it is over: your own zoom back, unless you moved the map yourself
function tvBack(at){const L=S.lp,w=L.w0;if(L.held)return null;
  if(w!=null){L.w0=null;return {cx:SX(at),cy:SY(at),w}}return wellOn(SX(at),SY(at),SX(at),SY(at))?null:{cx:SX(at),cy:SY(at),w:VIEW.w}}
function mapHeld(){if(S.lp)S.lp.held=true;viewStop()}
// ---- the desk while you travel: which train, how far along it is, the next stop
function tvHtml(){const L=S.lp,me=ME(),w=me.where,R=w.mode==='ride'?L.mv.find(r=>r.dep===w.dep):null,nx=R?null:L.mv.find(r=>r.dep>=L.t),Q=R||nx||L.mv[L.mv.length-1];let ic='pin',t=sn(me.at),s='';
  if(R){ic=R.kind==='ferry'?'ferry':R.kind==='sk'?'sk':'train';t='To '+sn(R.to);s=esc(R.name)+' from '+esc(sn(R.from))+', there at '+hm(R.arr)}
  else if(me.finished!=null){ic='flag';s='Reached at '+hm(me.finished)}
  else if(w.mode==='night'){ic='bed';s='Asleep until 08:00'}
  else if(nx&&nx.dep-L.t<=180)s='Next: '+esc(nx.name)+' to '+esc(sn(nx.to))+', '+hm(nx.dep);
  let bar='';if(Q){const f=x=>(100*(x-Q.dep)/Math.max(1,Q.arr-Q.dep)).toFixed(2)+'%',at=nx||R?'0':'100%';const st=Q.pts.filter((p,j)=>j&&j<Q.pts.length-1&&j%2===1);
    bar='<div class="tv-run"><div class="tv-line"><i id="tvFill" style="width:'+at+'"></i>'+(st.length<=24?st.map(p=>'<b style="left:'+f(p[0])+'"></b>').join(''):'')+'<b class="end" style="left:0"></b><b class="end" style="left:100%"></b><em id="tvDot" style="left:'+at+'"></em></div><div class="tv-ends"><span>'+esc(sn(Q.from))+'</span><span>'+esc(sn(Q.to))+'</span></div></div>'}
  return '<div class="lv run tv" id="tvBox"><div class="lv-h"><span class="tv-ic" aria-hidden="true">'+uico(ic)+'</span><div><h2>'+esc(t)+'</h2><p>'+(s||'&nbsp;')+'</p></div></div>'+bar+
    '<div class="lv-row"><p class="lv-say" id="tvSay"></p><button class="btn" id="lvSkip">Skip ahead</button></div><dl class="lv-kv"><div><dt>Bot</dt><dd>'+esc(botTxt(BOT()))+'</dd></div></dl></div>'}
function tvLine(){const L=S.lp,R=L.mv.find(r=>r.dep<=L.x&&L.x<r.arr),say=$('tvSay');if(!say)return;if(!R){if(say.textContent)say.textContent='';return}
  const q=(100*(L.x-R.dep)/Math.max(1,R.arr-R.dep)).toFixed(2)+'%',f=$('tvFill'),d=$('tvDot');if(f)f.style.width=q;if(d)d.style.left=q;
  const n=R.pts.find((p,j)=>j%2===1&&p[0]>=L.x)||R.pts[R.pts.length-1],x=n[1]===R.to?'Arriving at '+hm(R.arr):'Next stop '+sn(n[1])+', '+hm(n[0]);if(say.textContent!==x)say.textContent=x}
// ---- both teams on the map, drawn over everything else and on their own, so the map underneath stays still
function drawMove(){const g=$('gMove');if(!g)return;if(!tvOn()){if(g.firstChild)g.innerHTML='';return}
  const L=S.lp,ppu=($('mapSvg').getBoundingClientRect().width||1000)/VIEW.w,U=px=>px/ppu,LT=initials();let h='',m='';
  for(const [tk,cls,txt,sg] of [[L.tk,'bot',LT.bot,-1],[L.mk,'you',LT.you,1]]){if(!tk||tk.start==null)continue;const P=rpPos(tk,L.x),x=P.x,y=P.y,o=sg*U(5);let lab=sn(P.st);
    if(P.ride){let d='',r='M'+x.toFixed(2)+','+y.toFixed(2);for(const [t,s] of P.ride.pts){const q=SX(s).toFixed(1)+','+SY(s).toFixed(1);if(t<=L.x)d+=(d?'L':'M')+q;else r+='L'+q}
      h+='<path d="'+r+'" class="mvp '+cls+'" stroke-width="'+U(2).toFixed(2)+'" stroke-dasharray="'+U(4).toFixed(1)+' '+U(3).toFixed(1)+'"/><path class="trail '+cls+'" d="'+d+'L'+x.toFixed(2)+','+y.toFixed(2)+'" stroke-width="'+U(3.2).toFixed(2)+'"/>';lab='→ '+sn(P.ride.to)+' '+hm(P.ride.arr)}
    // the label goes to the team's own side, or to the other when it would run off the map
    const w=U(lab.length*7),right=sg>0?x+U(15)+w<VIEW.x+VIEW.w:x-U(15)-w<VIEW.x,lx=x+o+(right?U(14):-U(14));
    m+='<text class="lab" x="'+lx.toFixed(2)+'" y="'+y.toFixed(2)+'" text-anchor="'+(right?'start':'end')+'" dominant-baseline="central" font-size="'+U(12).toFixed(2)+'" stroke-width="'+U(3.5).toFixed(2)+'">'+esc(lab)+'</text>'+
      '<circle class="mk '+cls+'" cx="'+(x+o).toFixed(2)+'" cy="'+y.toFixed(2)+'" r="'+U(9).toFixed(2)+'" stroke-width="'+U(2).toFixed(2)+'"/><text class="mkt" x="'+(x+o).toFixed(2)+'" y="'+y.toFixed(2)+'" font-size="'+U(11).toFixed(2)+'">'+esc(txt)+'</text>'}
  g.innerHTML=h+m}
// a smooth change of view (the labels are laid out again when it is there)
let viewRaf=0,viewDone=null;
function viewStop(){if(!viewRaf)return;cancelAnimationFrame(viewRaf);viewRaf=0;const f=viewDone;viewDone=null;drawDynamic();drawMove();if(f)f()}
function viewTo(v,ms,done){viewStop();const a={cx:VIEW.x+VIEW.w/2,cy:VIEW.y+VIEW.h/2,w:VIEW.w};let t0=0;viewDone=done||null;
  const end=()=>{viewRaf=0;const f=viewDone;viewDone=null;setView(v);drawMove();if(f)f()};
  const step=now=>{t0=t0||now;const q=(now-t0)/ms;if(q>=1){end();return}const e=q<.5?2*q*q:1-2*(1-q)*(1-q);setBox({cx:a.cx+(v.cx-a.cx)*e,cy:a.cy+(v.cy-a.cy)*e,w:a.w*Math.pow(v.w/a.w,e)});drawMove();viewRaf=requestAnimationFrame(step)};
  viewRaf=requestAnimationFrame(step)}
