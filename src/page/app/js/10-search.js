const [OUTL,COAST,BORD]=(()=>{const Q=1e4,A=MAPA.map(f=>{const p=[];let x=f[0],y=f[1];p.push([x/Q,y/Q]);
for(let i=2;i<f.length;i+=2){x+=f[i];y+=f[i+1];p.push([x/Q,y/Q])}return p});
const use=new Array(A.length).fill(0),O={};
for(const [id,rings] of Object.entries(MAPP)){O[id]=rings.map(r=>{const out=[];r.forEach((ref,j)=>{const i=ref<0?~ref:ref;use[i]++;
const a=ref<0?A[i].slice().reverse():A[i];out.push(...(j?a.slice(1):a))});return out})}
return [O,A.filter((a,i)=>use[i]===1),A.filter((a,i)=>use[i]>1)]})();

const DAY=1440;
const NS=ST.length;
const PREFS=Object.keys(PF).map(Number);
const pn=p=>PF[p]?PF[p][0]:'?';
const sn=i=>ST[i]?ST[i][0]:'?';
const spref=i=>ST[i][4];
const NAMES={jeff:'You',claude:'Claude bot'};
const LEVELS=[['easy','Easy','Takes the obvious challenge at the station it is at, picks among its better routes at random, rarely uses the Shinkansen and never curses you.'],
  ['medium','Medium','Weighs every challenge it can reach in a prefecture, plans its route toward Wakkanai, uses Shinkansen cards and plays curses.'],
  ['hard','Hard','Medium, plus sharper judgement: values reward cards more, uses unlock cards sooner and plays curses aggressively.'],
  ['hard_sk60','Hard + Shinkansen 60','The Hard bot with a head start: it begins the race holding a Shinkansen: 60 minutes card (taken from the deck). It plays exactly as Hard.']];
const LEVELNAME={easy:'Easy',medium:'Medium',hard:'Hard',hard_sk60:'Hard + Shinkansen 60'};
const AT=['JLJN'];

// ---------------------------------------------------------------- time
const DOW=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const D0=new Date(C.DAY0+'T00:00:00Z');
function dateOf(d){return new Date(D0.getTime()+d*864e5)}
const dayOf=t=>Math.floor(t/DAY);
const HOL=new Set(C.HOL||[]);
// JR runs one timetable on weekdays and another on Saturdays, Sundays and holidays (rules 16 data: RT[r][7])
function isWe(d){const x=dateOf(d);const w=x.getUTCDay();return w===0||w===6||HOL.has(x.toISOString().slice(0,10))}
function TRd(r,d){return (r[7]&&isWe(d))?r[7]:r[6]}
const HAS_WE=RT.some(r=>r[7]);           // this data has weekend trip lists (rules 16)
function weName(d){const x=dateOf(d);return HOL.has(x.toISOString().slice(0,10))&&x.getUTCDay()%6?'Holiday':x.getUTCDay()===6?'Saturday':'Sunday'}
function hm(t){const m=((Math.round(t)%DAY)+DAY)%DAY;return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')}
function dayLabel(d){const x=dateOf(d);return 'Day '+(d+1)+', '+DOW[(x.getUTCDay()+6)%7]+' '+x.getUTCDate()+' '+MON[x.getUTCMonth()]}
function fmtT(t){return dayLabel(dayOf(t))+' '+hm(t)}
function fmtS(t,ref){return (ref!==undefined&&dayOf(t)===dayOf(ref))?hm(t):('D'+(dayOf(t)+1)+' '+hm(t))}
function dur(m){m=Math.round(m);return m>=60?Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')+'m':m+' min'}
function bounds(t){const d=dayOf(t);return [d*DAY+C.T_START,d*DAY+C.T_END]}
function nightNow(t){const [a,b]=bounds(t);return t>=b||t<a}
function sunset(lat,lon,day){const x=dateOf(day);const n=Math.round((x-new Date(Date.UTC(x.getUTCFullYear(),0,1)))/864e5)+1;
  const g=2*Math.PI/365*(n-1);const eqt=229.18*(0.000075+0.001868*Math.cos(g)-0.032077*Math.sin(g)-0.014615*Math.cos(2*g)-0.040849*Math.sin(2*g));
  const dec=0.006918-0.399912*Math.cos(g)+0.070257*Math.sin(g)-0.006758*Math.cos(2*g)+0.000907*Math.sin(2*g)-0.002697*Math.cos(3*g)+0.00148*Math.sin(3*g);
  const la=lat*Math.PI/180;const ha=Math.acos(Math.cos(90.833*Math.PI/180)/(Math.cos(la)*Math.cos(dec))-Math.tan(la)*Math.tan(dec))*180/Math.PI;
  return Math.round(720-4*(lon-ha)-eqt+540)}
function gameTime(site,day){const x=dateOf(day);const wd=(x.getUTCDay()+6)%7;if(wd===0||(day+site)%2)return null;return day*DAY+(wd>=5?14*60:18*60)}
function hav(a,b){const R=Math.PI/180,la1=ST[a][2]*R,la2=ST[b][2]*R,dl=(ST[b][3]-ST[a][3])*R;const h=Math.sin((la2-la1)/2)**2+Math.cos(la1)*Math.cos(la2)*Math.sin(dl/2)**2;return 2*6371*Math.asin(Math.sqrt(h))}

// ---------------------------------------------------------------- challenges (mirror of engine/game.py)
function genericOk(blk,s){const p=spref(s);if(blk.prefs&&!blk.prefs.includes(p))return false;if(blk.exclude&&blk.exclude.includes(p))return false;
  if(blk.east_of&&ST[s][3]<blk.east_of)return false;const k=blk.kind;
  if(k==='any')return true;if(k==='urban')return ST[s][5]>=(blk.min_u??5);if(k==='rural')return ST[s][5]<=(blk.max_u??2);
  if(k==='coastal')return !!ST[s][6];if(k==='sk')return ST[s][7]>0;return false}
const SIDX={};function siteIdx(cid){if(SIDX[cid])return SIDX[cid];const ix=new Map();CH[cid].where.sites.forEach((x,i)=>{if(!ix.has(x[3]))ix.set(x[3],[]);ix.get(x[3]).push(i)});return SIDX[cid]=ix}
function officeWin(cid,site,day){const x=CH[cid].where.sites[site];const wd=new Date(Date.parse(C.DAY0+'T12:00:00Z')+day*864e5).getUTCDay();const we=wd===0||wd===6;
  if((x[7]==='wkd'&&we)||(x[7]==='we'&&!we))return null;return [day*DAY+x[5],day*DAY+x[6]]}
const DAYS_TXT={all:'every day',wkd:'weekdays only',we:'weekends only'};
// ---- attempts that unfold (rules 25; mirror of the live attempt helpers in engine/game.py). LV: how each challenge behaves
// (data/live.json); PLC: the real places near each station (places.json, loaded before the page first draws).
let PLC={types:{},at:{},through:{}};
function liveOn(){return !!(S.pub&&S.pub.live)}
function lvPar(cid,site){const p=liveOn()?LV[cid]:null;if(!p||!p.alt)return p||null;return Object.assign({},p,p.alt[site>=0?'site':String(site)]||{})}
function wayMins(a,b){const la=(a[0]+b[0])/200000*0.017453292519943295,q=la*la,c=1-q/2*(1-q/12*(1-q/30*(1-q/56*(1-q/90))));
  const dx=(a[1]-b[1])/100000*111.32*c,dy=(a[0]-b[0])/100000*110.95,km=Math.sqrt(dx*dx+dy*dy);return Math.max(2,Math.floor(Math.min(km*15.625,10+2.4*km)+0.5))}
const NEARC=new Map();
function placesNear(pl,s){const k=pl+'|'+s;let r=NEARC.get(k);if(r)return r;const T=PLC.types[pl]||[],xy=[Math.round(ST[s][2]*1e5),Math.round(ST[s][3]*1e5)];
  r=((PLC.at[pl]||{})[s]||[]).map(i=>[i,wayMins(xy,[T[i][1],T[i][2]]),T[i][0],!!T[i][3]]).sort((a,b)=>a[1]-b[1]||a[0]-b[0]);NEARC.set(k,r);return r}
// where a visit can go: [[minutes from the station, known, [minutes to the others], key, name], ...] and the first one
function lvNear(par,site,access,label,s){if(site<=-11){const pl=placesNear(par.pl,s).slice(0,4),T=PLC.types[par.pl];
    return [pl.map(([i,m,nm,kn])=>[m,kn,pl.map(([k])=>i===k?0:wayMins([T[i][1],T[i][2]],[T[k][1],T[k][2]])),par.pl+':'+i,nm]),-11-site]}
  return [[[access,site>=0,[],site>=0?'s'+site:'',site>=0?label:'']],0]}
const PLTXT={temple:'temple','temple+':'well-known temple',shrine:'shrine','shrine+':'well-known shrine',inari:'Inari shrine',beach:'beach',cape:'cape',lighthouse:'lighthouse',waterfall:'waterfall',bath:'public bath',brewery:'sake brewery',viewpoint:'viewpoint',peak:'summit',garden:'garden',post:'post office',bowling:'bowling alley',arcade:'arcade',karaoke:'karaoke place',ferris:'Ferris wheel'};
// the kind of real place a challenge needs, if it can only be done near one
function lvPlace(cid){const lv=liveOn()?LV[cid]:null;return lv&&lv.pl&&!lv.gen&&CH[cid].where.kind!=='sites'?PLTXT[lv.pl]:''}
const LV_WAITS=[43,66,88,111];
function lvVisitLeft(par,near,j,seen){const h=Math.min(.95,par.h[near[j][1]?1:0]),here=par.att+near[j][0];let on=[];
  if(seen.length<3)on=near.map((_,k)=>k).filter(k=>k!==j&&!seen.includes(k)&&near[j][2].length).map(k=>near[j][2][k]+lvVisitLeft(par,near,k,seen.concat([j])));
  if(!near[j][2].length&&par.mv)on=[par.mv+(h*here+(1-h)*(LV_WAITS[1]+here))];const alt=on.length?Math.min(...on):1e9;
  return h*here+(1-h)*LV_WAITS.reduce((a,x)=>a+Math.min(x+here,alt),0)/4}
const CALLC=new Map();
function lvCalls(s,what,day){const k=s+'|'+what+'|'+(isWe(day)?1:0);let r=CALLC.get(k);if(r)return r;r=[];
  for(const [rid,i] of AT_ST[s]){const R=RT[rid];if((R[1]==='sk')!==(what==='sk')||['ferry','bus','brt'].includes(R[1]))continue;if(what==='dep'&&i===R[2].length-1)continue;
    const off=i&&what!=='dep'?R[3][i]:R[4][i];for(const x of TRd(R,day))r.push([x+off,R[0],1])}
  if(what==='sk')for(const [rid,off] of (PLC.through||{})[s]||[])for(const x of TRd(RT[rid],day))r.push([x+off,RT[rid][0],0]);
  r.sort((a,b)=>a[0]-b[0]||(a[1]<b[1]?-1:a[1]>b[1]?1:0)||a[2]-b[2]);r=r.filter((x,i)=>!i||x[0]!==r[i-1][0]||x[1]!==r[i-1][1]||x[2]!==r[i-1][2]);CALLC.set(k,r);return r}
function lvTrains(par,s,t){const base=dayOf(t)*DAY,out=[];let last=null;for(const [x,nm,sp] of lvCalls(s,par.what,dayOf(t))){if(base+x<t)continue;if(par.m==='count'&&last!==null&&x-last<3)continue;if(par.stop&&!sp)continue;last=x;out.push([base+x,nm,sp])}return out}
// [expected minutes, least minutes] to do a challenge by option o from station s and be back, setting off at t; null: no train that counts any more today
const LVTC=new Map();
function lvTotal(cid,o,s,t){const par=lvPar(cid,o[0]),a=o[1],hi=dayOf(t)*DAY+C.T_END;
  if(par.k==='trains'){const w=Math.max(1,a),L=lvTrains(par,s,t+w).filter(x=>x[0]<=hi);if(!L.length)return null;
    if(par.m==='each'){let tot=0,q=1,tl=t+w;for(const x of L){tl=x[0];tot+=q*par.p*(x[0]-t-w);q*=1-par.p;if(q<0.02)break}return [w+a+tot+q*(tl-t-w+60),w+a+L[0][0]-t-w]}
    const seen=new Set();let n=par.n;for(const x of L){if(par.m==='kinds'){if(seen.has(x[1]))continue;seen.add(x[1])}if(!--n)return [a+x[0]-t,a+x[0]-t]}return null}
  if(par.k==='visit'){const key=cid+'|'+o[0]+'|'+a+'|'+s;let r=LVTC.get(key);if(!r){const [near,j]=lvNear(par,o[0],a,'',s);r=[a+lvVisitLeft(par,near,j,[]),2*a+par.att];LVTC.set(key,r)}
    const T=shutTill(cid,o,s,t);if(T){const w=Math.max(t+a,T)-t+par.att+a;return [w,w]}return r}
  const c=par.att+par.w;return [2*a+par.e,2*a+(par.k==='step'||par.k==='streak'?(par.K-(par.s0||[1]).length+1)*c-par.w:par.att)]}
// a place you found shut earlier today: when it opens
function shutTill(cid,o,s,t){const V=S.V;if(!V||!V.shut)return null;const par=lvPar(cid,o[0]);if(!par||par.k!=='visit')return null;const [near,j]=lvNear(par,o[0],o[1],o[4],s);
  const T=V.shut[cid+'|'+(near[j][3]||'u0@'+s)+'|'+dayOf(t)];return T&&T>t+o[1]?T:null}
function optionsAt(cid,s){const c=CH[cid],wh=c.where,out=[];const lv=liveOn()?LV[cid]:null;
  if(lv&&lv.pl&&wh.kind!=='sites'){placesNear(lv.pl,s).slice(0,lv.tour?1:3).forEach(([i,m,nm,kn],j)=>out.push([-11-j,m,lv.att,lv.k==='visit'?lv.h[kn?1:0]:c.p,nm]));if(out.length||!lv.gen)return out}
  if(wh.kind==='sites'){(siteIdx(cid).get(s)||[]).forEach(i=>{const x=wh.sites[i];out.push([i,x[2],c.attempt,c.p,x[0]])});
    [['also',-1],['also2',-2]].forEach(([k,code])=>{if(wh[k]&&genericOk(wh[k],s)){const a=wh[k];out.push([code,a.access||0,a.attempt??c.attempt,a.p??c.p,'nearby'])}})}
  else if(wh.kind!=='ferry'&&genericOk(wh,s))out.push([-1,wh.access||0,c.attempt,c.p,'here']);
  return out}
const PREF_OK={};
function prefsFor(cid){const pk=cid+(liveOn()?'*':'');if(PREF_OK[pk])return PREF_OK[pk];const set=new Set();const wh=CH[cid].where;
  if(wh.kind==='ferry'){RT.forEach(r=>{if(r[1]!=='ferry')return;const st=r[2],ar=r[3],dp=r[4];   // a ferry ride of an hour or more ending there
    for(let i=0;i<st.length;i++)for(let j=i+1;j<st.length;j++)if(ar[j]-dp[i]>=60)set.add(spref(st[j]))})}
  else for(let s=0;s<NS;s++){const q=spref(s);if(!set.has(q)&&optionsAt(cid,s).length)set.add(q)}
  return PREF_OK[pk]=set}
const RAILP=PREFS.filter(q=>ST.some(s=>s[4]===q));   // prefectures with stations (not Okinawa)
function sitesInPref(cid,p){const wh=CH[cid].where;if(lvPlace(cid)){const L=Object.keys(PLC.at[LV[cid].pl]||{}).map(Number).filter(s=>spref(s)===p);return L.length>8?null:L}if(wh.kind!=='sites')return null;return [...new Set(wh.sites.filter(x=>x[4]===p).map(x=>x[3]))]}
function chalTimeCheck(cid,o,at,t,until){const c=CH[cid];const [site,access,att0]=o;let att=att0;const [lo,hi]=bounds(t);
  if(t<lo||t>=hi)return 'Challenges can only be attempted between 08:00 and 20:00.';const r=c.retry;
  if(lvPar(cid,site)){const x=lvTotal(cid,o,at,t);if(!x)return 'No more trains that count call at '+sn(at)+' today.';const lim=Math.min(until||hi,hi);return t+x[1]>lim?'Not enough time '+(lim<hi?'before '+hm(lim):'left today')+' for "'+c.name+'" from '+sn(at)+' (needs at least '+dur(x[1])+').':null}
  if(r==='sunset'){const ss=dayOf(t)*DAY+sunset(ST[at][2],ST[at][3],dayOf(t));if(t+access>ss)return 'You cannot reach a sunset spot before sunset ('+hm(ss)+') today.';return null}
  if(r==='game'){const g=gameTime(site,dayOf(t));const nm=c.where.sites[site][0];if(g===null)return 'No game at '+nm+' today.';
    if(Math.max(t+access,g)>g+150||Math.max(t+access,g)+att+access>until)return 'You cannot make the '+nm+' game (starts '+hm(g)+').';return null}
  if(r==='office'){const w=officeWin(cid,site,dayOf(t));const nm=c.where.sites[site][0];if(!w)return 'The dam card office for '+nm+' is closed today.';
    const st0=Math.max(t+access,w[0]);if(st0+att>w[1]||st0+att+access>until)return 'You cannot reach the dam card office for '+nm+' while it is open ('+hm(w[0])+'-'+hm(w[1])+').';return null}
  if(r==='garden')att=10;if(r==='per_train')att=Math.max(3,Math.round(60/Math.max(0.5,ST[at][7])));
  if(t+access+att+access>until)return 'Not enough time left today for "'+c.name+'" from '+sn(at)+' (needs about '+dur(access*2+att)+').';return null}
function expectMins(cid,o,at,t){const c=CH[cid];const [site,access,att0,p]=o;let att=att0;const r=c.retry;
  if(lvPar(cid,site)){const x=lvTotal(cid,o,at,t!=null?t:S.proj&&S.proj.end?S.proj.end.t:600);return x?x[0]:null}
  if(r==='garden')return 2*access+10+0.45*6.5*6;if(r==='per_train')att=Math.max(3,Math.round(60/Math.max(0.5,ST[at][7])));
  if(r==='sunset'||r==='game')return null;if(r==='office')return 2*access+att;
  let wait=0;if(r.startsWith('wait')||r.startsWith('new_place'))wait=+r.split(' ')[1];
  if(['once','new_station','once_here'].includes(r))return 2*access+att;
  return 2*access+att+(1/Math.max(p,0.01)-1)*(att+wait)}
function retryText(c){const r=c.retry;if(r==='office')return 'during office hours';if(r.startsWith('wait'))return +r.split(' ')[1]?'retry after '+r.split(' ')[1]+' min':'retry at once';
  if(r.startsWith('new_place'))return 'retry elsewhere (+'+r.split(' ')[1]+' min)';
  return {new_station:'retry only from a different station',once:'one attempt, ever',once_here:'instant',garden:'always succeeds; late = penalty wait',
    game:'needs a game in progress',sunset:'be there at sunset',per_train:'one photo per passing train'}[r]||r}

// ---------------------------------------------------------------- routing (mirror of engine/router.py)
const AT_ST=Array.from({length:NS},()=>[]);
RT.forEach((r,rid)=>r[2].forEach((s,i)=>AT_ST[s].push([rid,i])));
RT.forEach(r=>{r.pps=r[5].map(a=>new Set(a))});
function setEq1(s,p){return s.size===1&&s.has(p)}
function segOk(r,i,U,skBan){const pp=r.pps[i];
  if(r[1]==='sk'&&skBan&&skBan.size){for(const p of pp)if(skBan.has(p))return false}
  if(!U)return true;const p0=spref(r[2][i]),p1=spref(r[2][i+1]);
  if(U.has(p0)){const nw=[...pp].filter(p=>!U.has(p));return nw.length===0||(nw.length===1&&nw[0]===p1)}
  return setEq1(pp,p0)}
// rule weave (mirror of router.weave_step / ride_ok): a ride may touch at most one locked prefecture K and must then end
// in it; unlocked prefectures may be crossed before and after (a line weaving across a border)
function weaveOn(){return !!(S.pub&&S.pub.weave)}
function weaveStep(r,i,U,skBan,K){const pp=r.pps[i];
  if(r[1]==='sk'&&skBan&&skBan.size){for(const p of pp)if(skBan.has(p))return [false,K]}
  if(!U)return [true,K];const lk=[...pp].filter(p=>!U.has(p));
  if(K!==null)return [lk.every(p=>p===K),K];if(lk.length>1)return [false,K];return [true,lk.length?lk[0]:null]}
function rideOk(r,b,a,U,skBan){const p0=spref(r[2][b]);let K=(!U||U.has(p0))?null:p0;
  for(let i=b;i<a;i++){const w=weaveStep(r,i,U,skBan,K);if(!w[0])return false;K=w[1]}return K===null||spref(r[2][a])===K}
function bsearch(a,x){let lo=0,hi=a.length;while(lo<hi){const m=(lo+hi)>>1;if(a[m]<x)lo=m+1;else hi=m}return lo}
function raptor(src,t0,o){o=o||{};const U=o.U||null,sk=!!o.sk,skBan=o.skBan||null,banned=o.banned||new Set(),rounds=o.rounds||8,boardEnd=o.boardEnd??Infinity;
  const day=dayOf(t0);const tEnd=o.tEnd??((day+1)*DAY+120);
  const init=o.init||null,fr=o.freeAt||null;const best=init?Float64Array.from(init):new Float64Array(NS).fill(Infinity);if(!init)best[src]=t0;let prev=Float64Array.from(best);
  const parent=[];const labs=[prev];let marked=new Set([src]);if(init){marked=new Set();for(let s=0;s<NS;s++)if(init[s]<Infinity)marked.add(s)}
  for(let k=1;k<=rounds;k++){const cur=Float64Array.from(prev);const par=new Map();const q=new Map();
    for(const s of marked)for(const [rid,i] of AT_ST[s])if(!q.has(rid)||i<q.get(rid))q.set(rid,i);
    marked=new Set();
    for(const [rid,i0] of q){const r=RT[rid];if(r[1]==='sk'&&!sk)continue;if(o.only==='sk'&&r[1]!=='sk')continue;const TR0=TRd(r,day),TR1=TRd(r,day+1),stops=r[2],arr=r[3],dep=r[4];const TRx=d=>d===day?TR0:TR1;
      let trip=null,bi=null;const wv=weaveOn()&&!!U;let K=null;
      for(let i=i0;i<stops.length;i++){const s=stops[i];
        if(trip&&!(wv&&K!==null&&spref(s)!==K)){const ta=trip[1]*DAY+TRx(trip[1])[trip[0]]+arr[i];if(ta<=tEnd&&ta<cur[s]&&ta<best[s]){cur[s]=ta;best[s]=ta;par.set(s,[rid,trip[0],bi,i,trip[1]]);marked.add(s)}}
        if(i<stops.length-1&&prev[s]<Infinity){const ready=prev[s]+(((k===1&&s===src)||(fr&&fr[s]===prev[s]))?0:ST[s][8]);
          for(const d of [day,day+1]){const trips=TRx(d);let j=bsearch(trips,ready-d*DAY-dep[i]);while(j<trips.length&&banned.has(rid+','+j+','+d))j++;
            if(j<trips.length){if(d*DAY+trips[j]+dep[i]>boardEnd)break;const Kn=(!wv||U.has(spref(s)))?null:spref(s);
              if(!trip||d*DAY+trips[j]<trip[1]*DAY+TRx(trip[1])[trip[0]]||(wv&&trip[0]===j&&trip[1]===d&&K!==null&&Kn===null)){trip=[j,d];bi=i;K=Kn}break}}}
        if(trip&&i<stops.length-1){if(wv){const w=weaveStep(r,i,U,skBan,K);if(!w[0]){trip=null;K=null}else K=w[1]}else if(!segOk(r,i,U,skBan))trip=null}}}
    parent.push(par);labs.push(cur);prev=cur;if(!marked.size)break}
  function legsTo(s){const out=[];let x=s,k=labs.length-1;
    while(init||x!==src){let kk=null;for(let j=k;j>=1;j--){if(parent[j-1].has(x)&&labs[j][x]===labs[k][x]){kk=j;break}}
      if(kk===null){if(init&&labs[0][x]<Infinity)break;return null}
      const [rid,tk,bi,ai,d]=parent[kk-1].get(x);const r=RT[rid];
      out.push({r:rid,k:tk,d,b:bi,a:ai,from:r[2][bi],to:r[2][ai],dep:d*DAY+TRd(r,d)[tk]+r[4][bi],arr:d*DAY+TRd(r,d)[tk]+r[3][ai],kind:r[1],name:r[0]});
      x=r[2][bi];k=kk-1}
    out.reverse();out.src0=x;return out}
  return {best,legsTo}}
// ---- search that obeys a Shinkansen card (page only; the referee checks plans step by step):
// local trains, then ONE Shinkansen journey (changes between Shinkansen trains allowed), then local trains.
// cfg = {mins: minutes allowed from first Shinkansen departure to last arrival (0 = no limit), frm: where it must be boarded, t0: start of a journey already under way}
// o.freeAt (route planner only): a team's morning start label per station; boarding there at that label needs no transfer time
const SK_RIDS=[];RT.forEach((r,i)=>{if(r[1]==='sk')SK_RIDS.push(i)});
const SK_AT=AT_ST.map(a=>a.filter(([rid,i])=>RT[rid][1]==='sk'&&i<RT[rid][2].length-1));
// rules 23 (deck3): card conditions shared by Unlock cards ('cond'), Shinkansen cards ('frm') and 2x Reward ('in')
function prefFits(cond,p,OU){if(!cond||cond==='any')return true;if(cond==='opp'){const b=BOT();return !!(b&&b.unlocked.includes(p))||!!(OU&&OU.has(p))}
  if(cond==='landlocked')return !!PF[p][2];if(cond==='kanto')return !!PF[p][3];if(cond.startsWith('ends_'))return PF[p][4]===cond.slice(5);
  if(cond.startsWith('region:'))return cond.slice(7).split('|').includes(PF[p][5]);return false}
function condPhrase(cond){if(cond.startsWith('ends_'))return 'in a prefecture ending in '+cond.slice(5).toUpperCase();if(cond.startsWith('region:'))return 'in '+cond.slice(7).split('|').join(' or ');return cond}
function condRefusal(cond,p){if(cond==='opp')return 'The bot has not unlocked '+pn(p);if(cond==='landlocked')return pn(p)+' is not landlocked';if(cond==='kanto')return pn(p)+' is not in Kanto';
  if(cond.startsWith('ends_'))return pn(p)+' does not end in '+cond.slice(5).toUpperCase();return pn(p)+' is not '+condPhrase(cond)}
function frmTxt(f){const old={opp:'from an opponent prefecture',landlocked:'from a landlocked prefecture',ends_i:'from a prefecture ending in I'};if(old[f])return old[f];
  const t=Object.values(CT).find(x=>x.kind==='sk'&&x.frm===f);return t?t.name.replace(/^Shinkansen: unlimited /,''):'from '+condPhrase(f)}
function deck3On(){return !!(S.pub&&S.pub.deck3)}
function lateExtra(){return 60*effectsOn('jeff','late').length}
function skBoardOk(cfg,p){if(cfg.t0!=null||!cfg.frm)return true;if(cfg.frm==='opp')return BOT().unlocked.includes(p);if(cfg.frm==='landlocked')return !!PF[p][2];if(cfg.frm==='ends_i')return PF[p][4]==='i';return prefFits(cfg.frm,p)}
function passSearch(src,t0,o,cfg,A0){const day=dayOf(t0);const started=cfg.t0!=null;o=Object.assign({},o,{sk:false});
  const A=started?null:(A0||raptor(src,t0,o));let bestA;if(A)bestA=A.best;else{bestA=new Float64Array(NS).fill(Infinity);bestA[src]=t0}
  const U=o.U||null,skBan=o.skBan||null,banned=o.banned||new Set(),boardEnd=o.boardEnd??Infinity,tEnd=o.tEnd??((day+1)*DAY+120);
  let bestB,legsB;
  if(cfg.mins){bestB=new Float64Array(NS).fill(Infinity);const parB=new Map();
    for(const rid of SK_RIDS){const r=RT[rid],stops=r[2],arr=r[3],dep=r[4],trips=TRd(r,day);
      for(let i=0;i<stops.length-1;i++){const X=stops[i];if(bestA[X]===Infinity||!skBoardOk(cfg,spref(X)))continue;
        const ready=bestA[X]+((X===src||(o.freeAt&&o.freeAt[X]===bestA[X]))?0:ST[X][8]);
        for(let k=bsearch(trips,ready-day*DAY-dep[i]);k<trips.length;k++){const d=day*DAY+trips[k]+dep[i];if(d>boardEnd)break;if(banned.has(rid+','+k+','+day))continue;
          const limit=Math.min((started?cfg.t0:d)+cfg.mins,tEnd);const wv=weaveOn()&&!!U;let K1=(!wv||U.has(spref(X)))?null:spref(X);
          for(let j=i+1;j<stops.length;j++){if(wv){const w=weaveStep(r,j-1,U,skBan,K1);if(!w[0])break;K1=w[1]}else if(!segOk(r,j-1,U,skBan))break;const a=day*DAY+trips[k]+arr[j];if(a>limit)break;const Y=stops[j];
            if(wv&&K1!==null&&spref(Y)!==K1)continue;
            if(a<bestB[Y]){bestB[Y]=a;parB.set(Y,[[rid,k,i,j]])}
            for(const [r2,i2] of SK_AT[Y]){if(r2===rid)continue;const q=RT[r2],qt=TRd(q,day);let k2=bsearch(qt,a+ST[Y][8]-day*DAY-q[4][i2]);while(k2<qt.length&&banned.has(r2+','+k2+','+day))k2++;
              if(k2>=qt.length)continue;const d2=day*DAY+qt[k2]+q[4][i2];if(d2>boardEnd||d2>=limit)continue;
              let K2=(!wv||U.has(spref(Y)))?null:spref(Y);
              for(let j2=i2+1;j2<q[2].length;j2++){if(wv){const w=weaveStep(q,j2-1,U,skBan,K2);if(!w[0])break;K2=w[1]}else if(!segOk(q,j2-1,U,skBan))break;const a2=day*DAY+qt[k2]+q[3][j2];if(a2>limit)break;const Z=q[2][j2];
                if(wv&&K2!==null&&spref(Z)!==K2)continue;
                if(a2<bestB[Z]){bestB[Z]=a2;parB.set(Z,[[rid,k,i,j],[r2,k2,i2,j2]])}}}}}}}
    legsB=s=>{const pb=parB.get(s);return pb?pb.map(([rid,k,b,a])=>legOf({r:rid,k,d:day,b,a})):null}}
  else{const initB=new Float64Array(NS).fill(Infinity);for(let s=0;s<NS;s++)if(bestA[s]<Infinity&&SK_AT[s].length&&skBoardOk(cfg,spref(s)))initB[s]=bestA[s];
    const B=raptor(src,t0,Object.assign({},o,{sk:true,only:'sk',init:initB}));bestB=B.best;legsB=s=>B.legsTo(s)}
  const initC=new Float64Array(NS).fill(Infinity);let any=false;for(let s=0;s<NS;s++)if(bestB[s]<bestA[s]){initC[s]=bestB[s];any=true}
  const Cc=any?raptor(-1,t0,Object.assign({},o,{init:initC,freeAt:null})):null;
  const best=Float64Array.from(bestA);if(Cc)for(let s=0;s<NS;s++)if(Cc.best[s]<best[s])best[s]=Cc.best[s];
  function legsTo(s){if(!Cc||bestA[s]<=Cc.best[s])return A?A.legsTo(s):(s===src?[]:null);
    const lc=Cc.legsTo(s);if(!lc)return null;const lb=legsB(lc.src0);if(!lb||!lb.length)return null;const la=A?A.legsTo(lb[0].from):[];if(!la)return null;return la.concat(lb,lc)}
  return {best,legsTo}}
function legOf(st){const r=RT[st.r];return {r:st.r,k:st.k,d:st.d,b:st.b,a:st.a,from:r[2][st.b],to:r[2][st.a],dep:st.d*DAY+TRd(r,st.d)[st.k]+r[4][st.b],arr:st.d*DAY+TRd(r,st.d)[st.k]+r[3][st.a],kind:r[1],name:r[0]}}
