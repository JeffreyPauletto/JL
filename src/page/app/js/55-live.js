// ---------------------------------------------------------------- an attempt as it unfolds (rules 25, 29 Dec 2026, Jeff's request)
// The referee stops an attempt when there is something to decide, and sends what happened since the last stop (V.live, or
// V.last once it is over). The page plays that back: the clock runs, the tries go by, the bot moves on the map. Then it puts the
// choice to the player, or, when the attempt is over, the next decision under it. S.lp: the playback; S.lvDone: the attempt that
// has just ended.
const lvTale=c=>TALE[c]||{};
const cap0=s=>s.charAt(0).toLowerCase()+s.slice(1);
const FRAC=[[.4,'2 in 5'],[.5,'1 in 2'],[.6,'3 in 5'],[.667,'2 in 3'],[.75,'3 in 4'],[.8,'4 in 5'],[.9,'9 in 10']];
function lvOdds(p){if(p>=.96)return 'almost certain';if(p<.36)return '1 in '+Math.max(3,Math.round(1/Math.max(p,.002)));return FRAC.reduce((a,b)=>Math.abs(b[0]-p)<Math.abs(a[0]-p)?b:a)[1]}
function lvBelief(par,sg,x,q){const g=[.35,.10],b=[.10,.35],k=sg>0?g:sg<0?b:[1-g[0]-b[0],1-g[1]-b[1]];const y=par.h*k[0]*Math.pow(1-q,x),n=(1-par.h)*k[1];return y/(y+n)}
// ---- both teams at the playback's clock, from their rides (teamAt, 56-travel.js)
function lpBot(){const L=S.lp;if(!L.tk)return S.pub.teams.claude;if(!L.bc||L.bt!==L.t){L.bt=L.t;L.bc=teamAt(S.pub.teams.claude,L.tk,L.t,'claude')}return L.bc}
function lpMe(m){const A=S.lp.A,T=S.lp.t;if(!A)return teamAt(m,S.lp.mk,T,'jeff');const p=spref(A.at),late=lateUnl('jeff',Math.max(T,A.end||0));return Object.assign(m,{at:A.at,where:{mode:'chal',c:A.c,at:A.at},trail:(m.trail||[]).filter(e=>!e[0]||e[0]<=A.t0),finished:null,
  unlocked:m.unlocked.filter(x=>!late.has(x)&&!(A.ok&&T<A.end&&x===p))})}
function botTxt(b){const w=b.where||{},me=ME();if(b.finished!=null)return 'Reached Wakkanai at '+hm(b.finished);
  if(w.mode==='ride')return 'On the '+(w.name||'train')+' to '+sn(w.to)+', there at '+hm(w.arr);
  return b.at===me.at&&(me.where||{}).mode!=='ride'?'Here, at your station':w.mode==='night'?'Asleep at '+sn(b.at):'At '+sn(b.at)}
// ---- what has happened since this device last showed the attempt
// the choice has been sent and the referee is at it (S.lvSent: which stop it was for)
function lvWaiting(){return !!(S.V&&(S.sending||ordersSent())&&S.lvSent===S.race+'|'+S.V.t+'|'+(S.V.oseq||0))}
function lvMarkSeen(done){const V=S.V;if(!V)return;const A=V.live||V.last;lsSet('jljn-lv-'+S.race,JSON.stringify({t:V.t,k:A?A.t0+'|'+A.c:'',n:A?A.ev.length:0,o:V.oseq||0,dn:done?1:0}))}
function lvUnseen(a){const V=S.V;if(!V||!liveOn()||!a||a.t>V.t)return [];
  const out=[];for(const A of [V.last,V.live]){if(!A||!A.ev||!A.ev.length||A.quit)continue;const n=a.k===A.t0+'|'+A.c?a.n:A.t0>=a.t?0:A.ev.length;
    if(n<A.ev.length)out.push({A,n,end:A===V.live?V.t:A.end,live:A===V.live})}return out}
function lpStart(){lpStop();S.lvDone=S.lvArm=null;S.lvMore=false;let a=null;try{a=JSON.parse(lsGet('jljn-lv-'+S.race)||'null')}catch(e){}
  if(a&&S.V&&S.V.last&&a.dn&&a.o===(S.V.oseq||0)&&a.t===S.V.t){S.lvDone=S.V.last;return}          // reopened at the same decision
  const q=lvUnseen(a),z=q[q.length-1];if(!S.V||!S.pub||!S.pub.teams)return;lvMarkSeen(!!z&&!z.live);if(z&&!z.live)S.lvDone=z.A;
  if(document.hidden||window.matchMedia('(prefers-reduced-motion:reduce)').matches)return;const segs=lpTimeline(a,q),x=segs[0];if(!x)return;
  S.lp={segs,i:0,tk:teamTrack(S.pub.teams.claude),mk:teamTrack(ME0()),t:x.tv?x.from:x.A.t0,x:x.tv?x.from:x.A.t0,A:x.A||null,mv:[]};lpSeg()}
function lpStop(){if(S.lp&&S.lp.raf)cancelAnimationFrame(S.lp.raf);S.lp=null;viewStop();drawMove()}
// every try gets a moment of its own, long waits a little more; all of it together at most about nine seconds
function lpSeg(){if(S.lp.segs[S.lp.i].tv){tvSeg();return}const L=S.lp,x=L.segs[L.i],ev=x.A.ev;L.A=x.A;L.from=x.n?ev[x.n-1][0]:x.A.t0;L.to=Math.max(L.from,x.end);
  const ts=[...new Set(ev.slice(x.n).map(e=>e[0]))].filter(t=>t>L.from&&t<L.to).concat([L.to]);let at=0,p=L.from;L.tl=[[0,p]];
  for(const t of ts){at+=Math.min(950,Math.max(380,300+14*(t-p)));L.tl.push([at,t]);p=t}
  const q=Math.min(1,8200/at);L.tl.forEach(y=>{y[0]*=q});L.ms=at*q+650;L.s=performance.now();L.t=L.from;L.k=-1;L.raf=requestAnimationFrame(lpTick)}
function lpClock(L,e){const T=L.tl;for(let i=1;i<T.length;i++)if(e<T[i][0])return Math.floor(T[i-1][1]+(T[i][1]-T[i-1][1])*(e-T[i-1][0])/(T[i][0]-T[i-1][0]));return L.to}
function lpTick(){const L=S.lp;if(!L||!L.A)return;const e=L.skip?L.ms:performance.now()-L.s,t=lpClock(L,e),k=L.A.ev.filter(x=>x[0]<=t).length;
  if(t!==L.t||k!==L.k){const more=k!==L.k;L.t=t;L.k=k;lpPaint(more)}
  if(e<L.ms){L.raf=requestAnimationFrame(lpTick);return}
  if(L.i<L.segs.length-1){L.i++;L.skip=false;L.raf=0;lpSeg();renderDecideInner();return}
  lpEnd()}
function lpEnd(){const v=tvBack(ME0().at);S.lp=null;drawMove();S.lvPress=true;renderAll();S.lvPress=false;const d=$('decide');if(d&&!isWide()&&d.getBoundingClientRect().top<stickBottom()-4)toView(d);if(v)viewTo(v,320)}
function lpPaint(more){const L=S.lp,b=document.querySelector('#stats .bclock b'),el=$('lvEl');if(b)b.textContent=hm(L.t);if(el)el.textContent=lvEl(L.A,L.t);
  if(!$('lvRun')){renderDecideInner()}else if(more||L.A.k==='step'||L.A.k==='streak'){$('lvRun').innerHTML=lvRun(L.A,L.t);const s=$('lvSay'),x=lvSay(L.A,L.t);if(s.textContent!==x)s.textContent=x;$('lvOdds').innerHTML=lvOddsHtml(L.A,L.t);$('lvN').innerHTML=lvTriesHtml(L.A,L.t)}
  const now=botTxt(BOT());if(now!==L.bot){L.bot=now;const e=$('lvBot');if(e)e.textContent=now;renderHeader();renderSide()}
  // the map only has to be drawn again when the bot has moved
  if(!L.tk)return;const ms=performance.now(),P=rpPos(L.tk,L.t),w=P.x.toFixed(1)+P.y.toFixed(1)+(L.A.ok&&L.t>=L.A.end);if(w!==L.mw&&(!L.map||ms-L.map>120)){L.map=ms;L.mw=w;drawDynamic()}}

// ---- the sheet: what has happened up to time T
const evTo=(A,T)=>A.ev.filter(e=>e[0]<=T);
const ORD=['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth'],lvNamed=A=>!!A.lb&&!['here','nearby','apprentice'].includes(A.lb);
// what to call the place it is at: its name, or “the second park”
function lvSpot(A,T,i,nm){if(nm)return nm;if(!i&&lvNamed(A))return A.lb;const x=lvTale(A.c).x||'the next place';return 'The '+(ORD[i]||(i+1)+'th')+' '+(x.startsWith('the next ')?x.slice(9):'spot')}
function lvRun(A,T){const ev=evTo(A,T),par=lvPar(A.c,A.site!=null?A.site:-1)||{},k=A.k;
  if(k==='step'||k==='streak')return lvClimb(A,ev,par,T);
  if(k==='trains'){const tr=ev.filter(e=>e[1]==='tr'),n=par.n||1;
    return tr.length?'<ul class="lv-tr">'+tr.slice(-4).map(e=>'<li><b>'+hm(e[0])+'</b><span>'+esc(e[2])+(e[3]?'':' <i>running through</i>')+'</span>'+(e[4]?'<b class="o">○</b>':'<b class="x">×</b>')+'</li>').join('')+'</ul>'+(tr.length>4?'<p class="lv-more">'+(tr.length-4)+' earlier</p>':''):'<p class="lv-empty">Waiting for the first train.</p>'}
  if(k==='spots'||k==='visit'){const rows=[];let nm='';for(const e of ev){if(e[1]==='mv')nm=e[3]||'';
      if(e[1]==='at'||(k==='visit'&&(e[1]==='go'||e[1]==='mv')))rows.push({nm:lvSpot(A,T,rows.length,rows.length||e[1]!=='at'?nm:''),sg:k==='spots'?e[3]:0,m:''});
      const r=rows[rows.length-1];if(!r)continue;if(e[1]==='x')r.m+='<span>×</span>';if(e[1]==='o')r.m+='<b class="o">○</b>';if(e[1]==='shut')r.m='<em>shut until '+hm(e[2])+'</em>'}
    if(!rows.length)return '<p class="lv-empty">On the way: '+A.acc+' min.</p>';const cut=Math.max(0,rows.length-4);
    return (cut?'<p class="lv-more">'+cut+' earlier</p>':'')+'<ul class="lv-sp">'+rows.slice(cut).map((r,i)=>'<li class="'+(i+cut===rows.length-1?'now':'')+'"><span class="nm">'+esc(r.nm)+(r.sg?'<i class="'+(r.sg>0?'up':'dn')+'">'+(r.sg>0?'looks good':'looks poor')+'</i>':'')+'</span><span class="mks">'+r.m+'</span></li>').join('')+'</ul>'}
  const m=ev.filter(e=>e[1]==='x'||e[1]==='o');if(!m.length)return '<p class="lv-empty">'+(T<A.t0+A.acc?'On the way: '+A.acc+' min.':'')+'</p>';const cut=Math.max(0,m.length-60);
  return (cut?'<p class="lv-more">'+cut+' earlier tries</p>':'')+'<div class="lv-marks">'+m.slice(cut).map(e=>e[1]==='o'?'<b class="o">○</b>':'<span>×</span>').join('')+'</div>'}
// a wait or a collection: the line climbs towards the top, which is success
function lvClimb(A,ev,par,T){const K=par.K||1,p=ev.filter(e=>['at','s','x','o'].includes(e[1])).map(e=>[e[0],e[1]==='o'?K:e[2]]);if(!p.length)return '<p class="lv-empty">On the way: '+A.acc+' min.</p>';
  const W=320,H=74,t0=p[0][0],t1=Math.max(t0+30,T,p[p.length-1][0]),X=t=>4+(W-12)*(t-t0)/(t1-t0),Y=s=>H-8-(H-20)*s/K;let d='M'+X(t0).toFixed(1)+' '+Y(p[0][1]).toFixed(1);
  for(let i=1;i<p.length;i++)d+='H'+X(p[i][0]).toFixed(1)+'V'+Y(p[i][1]).toFixed(1);const z=p[p.length-1];if(z[1]<K)d+='H'+X(Math.min(T,t1)).toFixed(1);let g='';for(let s=0;s<=K;s++)g+='<line x1="0" x2="'+W+'" y1="'+Y(s)+'" y2="'+Y(s)+'" class="'+(s===K?'goal':'')+'"/>';
  return '<svg class="lv-cl" viewBox="0 0 '+W+' '+H+'" aria-hidden="true">'+g+'<path d="'+d+'"/><circle cx="'+X(z[1]<K?Math.min(T,t1):z[0]).toFixed(1)+'" cy="'+Y(z[1]).toFixed(1)+'" r="4.5" class="'+(z[1]===K?'o':'')+'"/></svg>'+(z[1]===K?'':'<p class="lv-stage">'+esc(lvStage(A,z[1],K))+'</p>')}
function lvStage(A,s,K){const w=lvTale(A.c).s;if(s>=K)return Array.isArray(w)?'Now':A.k==='streak'?K+' in a row':'All '+K;if(Array.isArray(w))return w[s];if(A.k==='streak')return s?s+(w==='in a row'?'':' '+w)+' in a row, of '+K:'None in a row yet';return s+' of '+K+' '+(w||'')}
// what the sheet says: the latest thing that happened
// (a step up in a wait shows in the line under the chart, so the words stay on what was said before)
const NUMW=['none','one','two','three','four','five','six','seven','eight','nine','ten'];
function lvSay(A,T){const ev=evTo(A,T),t=lvTale(A.c),words=Array.isArray(t.s)||A.k==='streak';const down=i=>{for(let j=i-1;j>=0;j--)if(ev[j][1]==='s'||ev[j][1]==='at')return ev[i][2]<ev[j][2];return false};
  let i=ev.length-1;while(i>=0&&(ev[i][1]==='ask'||ev[i][1]==='s'&&words&&!down(i)))i--;const e=ev[i];if(!e)return t.g||'';const ms=t.m||[];
  const nth=ev.filter(x=>x[1]===e[1]&&(e[1]!=='tr'||!x[4])).length-1,miss=ms.length?ms[nth%ms.length]:'';
  switch(e[1]){case 'go':return t.g||(A.k==='visit'?'You set off for '+lvSpot(A,T,0,'')+'.':'');
    case 'at':return A.k==='spots'?(e[3]>0?t.y:e[3]<0?t.n:e[2]&&ev.some(x=>x[1]==='mv')?'You start again at '+(ev.filter(x=>x[1]==='mv').pop()[3]||t.x||'the next one')+'.':t.g)||'':t.g||'';
    case 'x':return miss;case 's':return down(i)?t.d||'It slips back.':'That makes '+(NUMW[e[2]]||e[2])+'.';
    case 'tr':return e[4]&&e===ev[ev.length-1]&&A.ok&&T>=A.end?t.w:(lvPar(A.c)||{}).m==='each'?e[2]+'. '+miss:e[2]+'. '+cap1(lvStage(A,ev.filter(x=>x[1]==='tr'&&x[4]).length,(lvPar(A.c)||{}).n))+'.';
    case 'shut':return (t.h||'Shut until {T}.').replace('{T}',hm(e[2]));case 'mv':return 'On to '+(e[3]||t.x||'the next one')+', '+e[2]+' min.';
    case 'o':return t.w||'Done.';case 'lost':return 'The bot has done it first, and the card is gone.';case 'gone':return 'The board has been reshuffled, and this one is gone.'}return ''}
// practising and searching: the chance of the next try, given what has happened so far
function lvNextP(A,ev,par){const m=A.m||1;if(A.k==='prac')return Math.min(.95,Math.min(par.cap,par.p0+par.g*ev.filter(e=>e[1]==='x').length)*m);
  const i=ev.map(e=>e[1]).lastIndexOf('at');if(i<0)return null;const q=Math.min(.95,par.q*m);
  return lvBelief(par,ev[i][3],ev.slice(i).filter(e=>e[1]==='x').length+(ev.some(e=>e[1]==='mv')?0:A.x0||0),q)*q}
// the odds as they stand at time T
function lvOddsHtml(A,T){const ev=evTo(A,T),par=lvPar(A.c,A.site!=null?A.site:-1);const z=ev[ev.length-1];if(!par||z&&['o','lost','gone'].includes(z[1])||A.ok&&T>=A.end)return '';const m=A.m||1;let a='Next try',b='';
  if(A.k==='prac'||A.k==='spots'){const p=lvNextP(A,ev,par);if(p==null)return '';b=lvOdds(p)}
  else if(A.k==='trains'){const n=lvTrains(par,A.at,T+1)[0];if(!n)return '';a='Next train';b=hm(n[0])+' '+n[1]}
  else if(A.k==='visit'){const i=ev.map(e=>e[1]).lastIndexOf('shut'),mv=ev.map(e=>e[1]).lastIndexOf('mv');if(i<0||mv>i){const nr=(A.near||[])[0];if(ev.some(e=>e[1]==='mv')||!nr&&A.lb==='here')return '';a='That it is open';b=lvOdds(Math.min(.95,par.h[nr&&nr[1]?1:0]*m))}else return ''}
  else return '';
  return '<dt>'+a+'</dt><dd>'+esc(b)+'</dd>'}
// how many tries, and how many of them led nowhere (31 Dec 2026, Jeff's request): the count beside the marks or the climbing line.
// In a row of several, a miss breaks the row or keeps it from starting; waiting has looks, but no misses
function lvTally(A,T){const ev=evTo(A,T),k=A.k;if(k==='visit'||k==='once')return null;if(k==='trains'){const tr=ev.filter(e=>e[1]==='tr');return {n:tr.length,x:tr.filter(e=>!e[4]).length,w:'train'}}
  let n=0,x=0,s=0;for(const e of ev){if(e[1]==='at'&&(k==='step'||k==='streak'))s=e[2];else if(e[1]==='x'){n++;x++}else if(e[1]==='o')n++;else if(e[1]==='s'){n++;if(e[2]<s)x++;s=e[2]}}
  return {n,x:k==='step'?0:x,w:'try'}}
const lvTries=(c,run)=>!c||!c.n?'':(run?c.n:c.n+' '+(c.w==='train'?(c.n===1?'train':'trains'):c.n===1?'try':'tries'))+(c.x?c.x===c.n?c.n===1?', missed':', all missed':', '+c.x+' missed':'');
const lvTriesHtml=(A,T)=>{const c=lvTally(A,T),t=lvTries(c,true);return t?'<dt>'+(c.w==='train'?'Trains':A.k==='step'?'Looks':'Tries')+'</dt><dd>'+t+'</dd>':''};
const lvEl=(A,T)=>{const m=Math.max(0,Math.round(T-A.t0));return Math.floor(m/60)+':'+String(m%60).padStart(2,'0')};
function lvSub(A,T,mode){const pl=lvNamed(A)?A.lb:sn(A.at);
  if(mode==='done'){const t=lvTries(lvTally(A,A.end)),tx=t?', '+t:'';return esc(pl)+'<br>'+(A.ok?'Done at ':'Over at ')+hm(A.end)+tx}
  return esc(pl)+'<br>Since '+hm(A.t0)}
// mode: run (playing), ask (a choice to make), sent, done (over; the next decision follows)
function lvHtml(A,T,mode){const o=S.V.opts||{},done=mode==='done',ok=done&&A.ok,b=BOT();
  let h='<div class="lv ink-'+inkOf(CH[A.c])+(done?' done':mode==='run'?' run':'')+'"><div class="lv-h">'+'<span class="lv-st'+(ok?' on':'')+(ok&&S.lvPress?' press':'')+'">'+stampHtml(A.c)+'</span><div><h2>'+esc(CH[A.c].name)+'</h2><p>'+lvSub(A,T,mode)+'</p></div><div class="lv-el"><b id="lvEl">'+lvEl(A,T)+'</b><span>'+(done?'in all':'so far')+'</span></div></div>'+
    '<div class="lv-run" id="lvRun">'+lvRun(A,T)+'</div>';
  const say='<p class="lv-say" id="lvSay" aria-live="'+(mode==='run'?'off':'polite')+'">'+esc(mode==='ask'||mode==='sent'?lvWhy(A,o):done&&!A.ok&&!A.lost&&!A.gone?'No time left for another go today. You head back.':lvSay(A,T))+'</p>';
  if(done)return h+say+'</div>';
  h+=(mode==='run'?'<div class="lv-row">'+say+'<button class="btn" id="lvSkip">Skip ahead</button></div>':say)+
    '<dl class="lv-kv"><div id="lvN">'+lvTriesHtml(A,T)+'</div>'+(mode==='run'?'<div id="lvOdds">'+lvOddsHtml(A,T)+'</div>':'')+'<div><dt>Bot</dt><dd id="lvBot">'+esc(botTxt(b))+'</dd></div>'+(mode==='run'?'':lvLeaving(A,T+(o.bk||0)))+'</dl>';
  if(mode==='run')return h+'</div>';
  if(mode==='sent'){const b=S.lvSentB||{},p=b.plan&&b.plan[0];return h+'<p class="muted lv-go">'+esc(b.live==='stop'?p&&p.op==='chal'?'On to “'+CH[p.c].name+'”…':p&&p.op==='play'?'You play the card…':'You stop…':b.live==='move'?'On your way…':'You carry on…')+'</p></div>'}
  const ch=lvChoices(A,o);return h+'<div class="lv-ways">'+ch.map((c,i)=>'<button class="lv-way'+(c.cls?' '+c.cls:'')+(S.lvArm===c.id?' arm':'')+'" data-lv="'+i+'"><b>'+esc(S.lvArm===c.id?c.sure:c.t)+'</b>'+(S.lvArm===c.id?(c.more1?'<span>'+esc(c.more1)+'</span>':'')+'<span>Tap again to confirm.</span>':c.s?'<span>'+esc(c.s)+'</span>':'')+'</button>').join('')+'</div></div>'}
// the next few trains worth knowing about, once you are back at the station
function lvLeaving(A,t){const out=[];for(const [rid,i] of AT_ST[A.at]){const R=RT[rid];if(i>=R[2].length-1)continue;for(const x of TRd(R,dayOf(t))){const dep=dayOf(t)*DAY+x+R[4][i];if(dep>=t&&dep<=t+100&&dep<=bounds(t)[1])out.push([dep,R[0],R[2][R[2].length-1],R[1]==='local'?1:0,R[1]])}}
  if(!out.length)return '';const big=out.filter(x=>!x[3]);const L=(big.length>=2?big:out).sort((a,b)=>a[0]-b[0]).filter((x,i,a)=>a.findIndex(y=>y[2]===x[2])===i).slice(0,3);
  return '<div><dt>Leaving</dt><dd>'+L.map(x=>'<span class="nb">'+hm(x[0])+' to '+esc(sn(x[2]).replace(/ \(.*\)$/,''))+(x[4]==='sk'?' <i class="skd" title="Shinkansen"></i>':'')+'</span>').join(', ')+'</dd></div>'}
// why it has stopped
function lvWhy(A,o){const w=(o.why||[])[0],x=(o.why||[])[1],t=lvTale(A.c),V=S.V,m=V.t-A.t0;
  if(w==='fresh'&&CH[x])return 'New on the board: “'+CH[x].name+'”. You could do it from here.';
  if(w==='check')return 'You wanted to be asked in time to be back by now.';
  if(w==='shut')return lvSay(A,V.t);if(w==='sign')return t.n||'It does not look promising.';if(w==='back')return t.d||'Back to where you started.';
  if(w==='wait')return o.go?'The next train is not until '+hm(o.go.end)+'.':'No more trains today.';
  if(w==='cold')return lvSay(A,V.t)+' You start to wonder about this place.';
  return dur(m)+' in, and not there yet.'}
// what you can do about it
function lvChoices(A,o){const V=S.V,t=lvTale(A.c),me=ME(),here=spref(A.at),back=V.t+(o.bk||0),k=A.k,out=[],ab=x=>'about '+dur(Math.max(5,Math.round(x/5)*5));
  if(o.go&&!(o.go.p<.01&&(o.mv||[]).length)){const g=o.go,par=lvPar(A.c,A.site!=null?A.site:-1)||{};out.push({id:'go',t:t.v||'Carry on',s:k==='visit'?'Open at '+hm(A.T||g.end)+', done by '+hm(g.end)+'.':k==='trains'?g.name+' at '+hm(g.end)+(par.m==='each'?', '+lvOdds(g.p)+'. ':'. ')+cap1(ab(g.left))+' more on average.':
      k==='step'||k==='streak'?cap1(ab(g.left))+' more on average.':cap1(lvOdds(g.p))+(k==='prac'?(par.g&&g.p<par.cap*.98?' on the next try, and better with each one. ':' on each try. '):' on the next try here. ')+cap1(ab(g.left))+' more on average.',body:{live:'go'}})}
  for(const m of (o.mv||[]).slice(0,2))out.push({id:'mv'+m.to,t:'On to '+(m.name||t.x||'the next one'),s:m.mins+' min away. '+(k==='visit'?(m.p>=1?'It should be open by now. ':cap1(lvOdds(m.p))+' that it is open. '):cap1(lvOdds(m.p))+' on the first try. ')+cap1(ab(m.left))+' in all.',body:{live:'move',to:m.to}});
  for(const c of me.hand.filter(c=>ctype(c).kind==='unlock'&&!playCheck({op:'play',card:c},back,A.at,new Set(me.unlocked),new Set(BOT().unlocked))).slice(0,1))
    out.push({id:'card',cls:'card',t:'Play '+cname(c),sure:'Play the card and stop?',more1:'You give up this attempt and unlock '+pn(here)+' with the card.',s:pn(here)+' is unlocked at '+hm(back)+', and you can move on.',body:{live:'stop',plan:[{op:'play',card:c}]}});
  const left=Math.min(...[o.go].concat(o.mv||[]).filter(Boolean).map(x=>x.left),1e9),alts=(o.alts||[]).filter(a=>a.mins<=300),near=a=>a.mins<1.3*left||(o.why||[])[0]==='fresh'&&o.why[1]===a.c;
  for(const a of alts.filter(near).slice(0,2).concat(S.lvMore?alts.filter(a=>!near(a)):[])){const c=CH[a.c];out.push({id:'alt'+a.c,t:'Switch to “'+c.name+'”',sure:'Give this up for “'+c.name+'”?',more1:c.text,s:[a.lb&&!['here','nearby','apprentice'].includes(a.lb)?a.lb:'',ab(a.mins)+' in all',cardsTxt(c.reward)].filter(Boolean).join(', ').replace(/^a/,'A')+'.',
      body:{live:'stop',plan:[Object.assign({op:'chal',c:a.c,site:a.site,until:bounds(V.t)[1]},c.needs_card?{eat:me.hand[0]}:{})]}})}
  out.push({id:'stop',t:'Stop and plan something else',sure:k==='prac'||k==='step'||k==='streak'?'Stop? You lose what you have built up.':'Stop here?',s:o.bk?'Back at the station at '+hm(back)+'.':'You are at the station.',body:{live:'stop'}});
  if(o.go||(o.mv||[]).length)out.push({id:'auto',cls:'quiet',t:'Carry on, don’t ask again',s:'',body:{live:'auto'}});
  if(!S.lvMore&&alts.some(a=>!near(a)))out.push({id:'more',cls:'quiet',t:'Other challenges here',s:'',more:1});
  return out}
function lvBind(){const s=$('lvSkip');if(s)s.onclick=()=>{if(S.lp)S.lp.skip=true};if(!S.V||S.V.need!=='live'||S.lp)return;const ch=lvChoices(S.V.live,S.V.opts||{});
  document.querySelectorAll('[data-lv]').forEach(b=>b.onclick=()=>{const c=ch[+b.dataset.lv];if(!c||S.sending)return;if(c.more){S.lvMore=true;renderDecideInner();return}if(c.sure&&S.lvArm!==c.id){S.lvArm=c.id;renderDecideInner();const n=document.querySelector('.lv-way.arm');if(n)n.focus({preventScroll:true});return}S.lvArm=null;send(c.body)})}
// the attempt that has just ended, above the decision that follows it
function lvLead(){const A=S.lvDone;return A&&!S.lp&&S.V&&!(ordersSent()&&!S.editSent)?lvHtml(A,A.end,'done'):''}
// how a challenge goes, for its details in the planner
function lvHow(cid,site){const p=lvPar(cid,site==null?-1:site);if(!p)return '';const m=x=>dur(Math.max(1,x));
  if(p.k==='prac')return p.g?'<b>Practising.</b> '+cap1(lvOdds(p.p0))+' on the first try and better with every miss, up to '+lvOdds(p.cap)+'. Leave, and you start again from nothing.':'<b>Luck.</b> '+cap1(lvOdds(p.p0))+' on every try, '+m(p.att)+' each.';
  if(p.k==='streak')return '<b>A run of luck.</b> '+p.K+' in a row. A miss puts you back to none.';
  if(p.k==='step')return p.way==='S'?'<b>Searching</b> for '+p.K+'. What you have found counts until you leave.':'<b>Waiting.</b> It builds up in '+p.K+' stages'+(p.b?', and can slip back':'')+'. Leave, and you lose your place.';
  if(p.k==='spots')return '<b>Searching.</b> You can’t know whether it is there at all. Every miss makes that less likely, and then it is time for the next spot'+(p.tour?'':', about '+m(p.mv)+' on')+'.';
  if(p.k==='trains')return '<b>Waiting for trains</b>, at the times they call here'+(p.m==='each'?': '+lvOdds(p.p)+' per train.':'.');
  return '<b>Visiting.</b> '+(p.pl?'It may be shut when you get there; then a note says when it opens.':'It may not work out just when you get there; then you learn when it will.')}
