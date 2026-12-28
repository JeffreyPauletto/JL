// ---------------------------------------------------------------- route planner (what if)
// Any two stations, any start, any amount of Shinkansen: the earliest arrival for each card budget over up to RP_DAYS game
// days, under the prefecture rule with the prefectures you choose. It uses the searches Find trains uses (raptor; passSearch:
// one Shinkansen journey, at most one change between Shinkansen trains on a minute card), chained over nights by the Days
// rule: boarding 08:00–20:00, arrival by 22:00, an overrun past 20:00 comes off the next morning, a pass ends at night.
// Python reference: jn-rplan.py (page parity test pw_rplan).
const RP_DAYS=3,RP_MINS=[30,45,60,75,90,105,120,135,150];
function rpMorning(best,d){const hi=d*DAY+C.T_END,t=(d+1)*DAY+C.T_START;const o=new Float64Array(NS);
  for(let s=0;s<NS;s++){const b=best[s];o[s]=b<Infinity?t+Math.max(0,Math.ceil(b-hi)):Infinity}return o}
// a start after 20:00 is a late arrival: the next morning starts late by the overrun (at most the 2 hours a ride may run on)
function rpStart(t){let d=dayOf(t);if(t>d*DAY+C.T_END){t=(d+1)*DAY+C.T_START+Math.min(C.LEEWAY,Math.ceil(t-(d*DAY+C.T_END)));d++}return Math.max(t,d*DAY+C.T_START)}
function rpSearch(q){const t0=rpStart(q.t0),d0=dayOf(t0);const base={U:q.U,skBan:q.skBan,banned:q.banned,rounds:8};
  const opt=d=>Object.assign({},base,{tEnd:d*DAY+C.T_END+C.LEEWAY,boardEnd:d*DAY+C.T_END});const ND=[];
  const nday=j=>{while(ND.length<=j){const i=ND.length,d=d0+i;
      if(!i)ND.push({N:raptor(q.src,t0,opt(d)),o:opt(d),t:t0,src:q.src});
      else{const iN=rpMorning(ND[i-1].N.best,d-1);const o=Object.assign(opt(d),{init:iN,freeAt:iN});ND.push({N:raptor(-1,d*DAY+C.T_START,o),o,t:d*DAY+C.T_START,src:-1})}}
    return ND[j]};
  const res=q.rows.map(row=>{const hist=[];let prevP=null;
    for(let j=0;j<RP_DAYS;j++){const nd=nday(j),d=d0+j;const rec={N:nd.N};
      if(row.cfg){rec.PS=passSearch(nd.src,nd.t,nd.o,row.cfg,nd.N);
        if(j){const iP=rpMorning(prevP,d-1);rec.CR=raptor(-1,nd.t,Object.assign(opt(d),{init:iP,freeAt:iP}))}
        const P=Float64Array.from(rec.PS.best);if(rec.CR)for(let s=0;s<NS;s++)if(rec.CR.best[s]<P[s])P[s]=rec.CR.best[s];rec.P=P;prevP=P}
      hist.push(rec);const b=(row.cfg?rec.P:rec.N.best)[q.dst];
      if(b<Infinity){const days=rpRebuild(hist,j,q.dst,row.cfg?'P':'N');return days?{arr:b,days}:{arr:Infinity,days:null,err:true}}}
    return {arr:Infinity,days:null}});
  return {t0,d0,res}}
// the legs of each day, last day first: a day that used the pass came from a morning without one
function rpRebuild(hist,j,s,layer){const days=[];
  for(;;){const rec=hist[j];let L,nxt='N';
    if(layer==='N')L=rec.N.legsTo(s);else if(!rec.CR||rec.PS.best[s]<=rec.CR.best[s])L=rec.PS.legsTo(s);else{L=rec.CR.legsTo(s);nxt='P'}
    if(!L)return null;days.unshift(L.slice());if(!j)return days;if(L.length)s=L[0].from;j--;layer=nxt}}
// fewest minute cards (30, 45, 60; at most a full hand) that add up to m
const RP_COMBO={},RP_COMBO3={};[[RP_COMBO,[30,45,60]],[RP_COMBO3,[15,30,45,60,90]]].forEach(([RP_COMBO,v])=>{const rec=(i,n,acc,tot)=>{if(acc.length)(RP_COMBO[tot]=RP_COMBO[tot]||[]).push(acc.slice());if(!n)return;
  for(let k=i;k<v.length;k++){acc.push(v[k]);rec(k,n-1,acc,tot+v[k]);acc.pop()}};rec(0,C.HAND_MAX,[],0)});
function rpCards(m){const cs=(deck3On()?RP_COMBO3:RP_COMBO)[m]||[];if(!cs.length)return '';const n=Math.min(...cs.map(c=>c.length));return cs.filter(c=>c.length===n).map(c=>c.join(' + ')).join(' or ')}
function rpRows(){return [{k:'none',lab:'No Shinkansen',cfg:null}].concat((deck3On()?[15].concat(RP_MINS):RP_MINS).map(m=>({k:'m'+m,lab:m+' min',mins:m,cfg:{mins:m,frm:null,t0:null}})),
  [{k:'inf',lab:'No limit',ref:true,cfg:{mins:0,frm:null,t0:null}}],
  [['opp','sk_opp'],['landlocked','sk_land'],['ends_i','sk_i']].concat(deck3On()?[['region:Chubu','sk_chubu'],['region:Kyushu','sk_kyushu'],['ends_o','sk_o']]:[]).map(([f,id])=>{const n=(CT[id]?CT[id].name:id).replace(/^Shinkansen: unlimited /,'');
    return {k:'u_'+f,lab:'Unlimited '+n,frm:f,id,cfg:{mins:0,frm:f,t0:null}}}))}
function rpHere(){const E=S.proj&&S.proj.end;if(E)return {at:E.at,t:Math.max(E.t,E.ready),U:E.U,hand:E.hand,pass:E.pass};
  const me=ME();if(!me)return null;return {at:me.at,t:Math.max((S.V&&S.V.t)||0,(S.pub&&S.pub.now)||0),U:new Set(me.unlocked),hand:me.hand||[],pass:me.pass||null}}
// your Shinkansen cards (at the end of your plan): which rows they match
function rpHand(H){const sks=(H.hand||[]).filter(c=>ctype(c)&&ctype(c).kind==='sk');const mins=sks.map(minsOf).filter(x=>x);
  const held=H.pass&&H.pass.t0==null?passMins(H.pass):0;
  return {mins,held,tot:(stackOn()?mins.reduce((a,b)=>a+b,0):0)+held,frm:new Set(sks.map(c=>(CT[ctype(c).id]||{}).frm).filter(Boolean))}}
function rpStation(raw){raw=(raw||'').trim();const v=fold(raw);if(!v)return -1;for(let i=0;i<NS;i++)if(fold(ST[i][0])===v||ST[i][1]===raw)return i;
  for(let i=0;i<NS;i++)if(fold(ST[i][0]).startsWith(v))return i;return -1}
function rpKey(){const b=BOT();return [(b&&b.unlocked||[]).join(','),[...skBanFor()].join(','),[...bannedFor()].join(';')].join('|')}
function rpSpan(days){const sk=[];for(const L of days||[])for(const l of L)if(l.kind==='sk')sk.push(l);return sk.length?{span:sk[sk.length-1].arr-sk[0].dep,first:sk[0],last:sk[sk.length-1],n:sk.length}:null}
function renderRoutes(force){const el=$('routePanel');if(!el)return;const H=routeOn()&&curTool()==='route'?rpHere():null;el.hidden=!H;if(!H)return;
  if(!S.rp)S.rp={fromTxt:'',toTxt:'',from:null,to:null,t:null,extra:[],noRule:false,out:null,sel:null,pick:null,err:'',busy:false,open:false,all:false};
  const key=S.race+'|'+H.t+'|'+H.at+'|'+[...H.U].sort().join(',')+'|'+rpNowT();
  if(force||el.dataset.k!==key||!$('rpForm')){el.dataset.k=key;el.innerHTML=rpFormHtml(H)+'<div id="rpOut"></div>';rpBind()}
  rpOutRender()}
// a "Now" button by the Leave clock (Jeff's request of 1 Dec 2026): sets it to the race clock at your current decision,
// not where your plan ends
function rpNowT(){return Math.max((S.V&&S.V.t)||0,(S.pub&&S.pub.now)||0)}
function rpT0(H){return S.rp.t??H.t}
function rpFormHtml(H){const R=S.rp;const from=R.from??H.at;const t=rpT0(H);const nT=rpNowT();const dNow=Math.min(dayOf(H.t),dayOf(nT));const d=Math.max(dayOf(t),dNow);const moved=from!==H.at||(R.fromTxt&&R.fromTxt!==sn(H.at));
  const locked=RAILP.filter(p=>!H.U.has(p)&&!R.extra.includes(p)).sort(abc);if(!S.stAllHtml)stAll();
  const inp=(id,v,l)=>'<input type="text" id="'+id+'" list="stAll" placeholder="Station" autocomplete="off" autocapitalize="words" spellcheck="false" enterkeyhint="'+(id==='rpTo'?'search':'next')+'" aria-label="'+l+'" value="'+esc(v)+'"';
  const pin=(id,k,l)=>'<button class="btn ib'+((R.pick||'to')===k?' on':'')+'" id="'+id+'" aria-pressed="'+((R.pick||'to')===k)+'" aria-label="'+l+'" title="'+l+'">'+uico('pin')+'</button>';
  return '<div id="rpForm">'+toolHead('Route planner','Any trip, any amount of Shinkansen')+'<datalist id="stAll">'+S.stAllHtml+'</datalist>'+
    '<div class="od"><label for="rpFrom">From</label>'+inp('rpFrom',R.fromTxt||sn(from),'From')+(moved?'>':' style="grid-column:span 2">')+(moved?'<button class="btn" id="rpHere" title="Where your plan leaves you, and when">You</button>':'')+pin('rpPickF','from','Set the start by tapping the map')+
      '<label for="rpTo">To</label>'+inp('rpTo',R.toTxt||'','To')+'><button class="btn ib" id="rpSwap" aria-label="Swap from and to" title="Swap">'+uico('swap')+'</button>'+pin('rpPickT','to','Set the end by tapping the map')+'</div>'+
    '<p class="rpwhen">Leaves <b>Day '+(dayOf(t)+1)+' '+hm(t)+'</b>'+(R.noRule?', no prefecture rule':' through your '+H.U.size+' prefectures'+(R.extra.length?' plus '+esc(R.extra.map(pn).join(', ')):''))+'<button class="lnk" id="rpOpen" aria-expanded="'+!!R.open+'">'+(R.open?'Done':'Change')+'</button></p>'+
    (R.open?'<div class="rpopt"><div class="f"><b>Leave</b><div class="row"><select id="rpDay" aria-label="Day">'+[0,1,2].map(i=>dNow+i).map(x=>'<option value="'+x+'"'+(x===d?' selected':'')+'>'+esc(dayLabel(x)+(isWe(x)?' (weekend)':''))+'</option>').join('')+'</select><input type="time" id="rpTime" aria-label="Time" value="'+hm(t)+'"><button class="btn" id="rpNow" title="The race clock now: '+esc(fmtT(nT))+'">Now</button></div></div>'+
      '<div class="f"><b>Prefecture rule</b><label><input type="radio" name="rpRule" value="mine"'+(R.noRule?'':' checked')+'> My '+H.U.size+' unlocked prefectures'+(R.extra.length?', plus:':'')+'</label>'+
        (R.noRule?'':'<div class="row">'+R.extra.map(p=>'<span class="chip">'+esc(pn(p))+'<button data-rpx="'+p+'" aria-label="Remove '+esc(pn(p))+'">'+uico('close')+'</button></span>').join('')+
          '<select id="rpAdd" aria-label="Also count as unlocked"><option value="">'+(R.extra.length?'Add another…':'Also count as unlocked…')+'</option>'+locked.map(p=>'<option value="'+p+'">'+esc(pn(p))+'</option>').join('')+'</select></div>')+
        '<label><input type="radio" name="rpRule" value="none"'+(R.noRule?' checked':'')+'> No prefecture rule</label><p class="small muted">Count a prefecture you will unlock on the way.</p></div></div>':'')+
    '<div class="act"><button class="btn primary" id="rpGo">Find routes</button><button class="btn" id="rpClear"'+(R.out||R.toTxt?'':' hidden')+'>Clear</button></div></div>'}
function rpBind(){const R=S.rp;const f=$('rpFrom'),t=$('rpTo');const on=(i,g)=>{const b=$(i);if(b)b.onclick=g};
  f.oninput=()=>{R.fromTxt=f.value;R.from=null};t.oninput=()=>{R.toTxt=t.value;R.to=null};
  f.onkeydown=e=>{if(e.key==='Enter'){if($('rpTo').value.trim())rpFind();else $('rpTo').focus()}};t.onkeydown=e=>{if(e.key==='Enter'){t.blur();rpFind()}};
  const time=()=>{const v=$('rpTime').value||'08:00';R.t=toAbs(v,+$('rpDay').value*DAY);renderRoutes(true)};['rpDay','rpTime'].forEach(i=>{const x=$(i);if(x)x.onchange=time});
  on('rpNow',()=>{R.t=rpNowT();renderRoutes(true)});on('rpHere',()=>{R.from=null;R.fromTxt='';R.t=null;renderRoutes(true)});on('rpOpen',()=>{R.open=!R.open;renderRoutes(true)});
  on('rpSwap',()=>{const H=rpHere(),a=R.from??(R.fromTxt?null:H.at),at=R.fromTxt||sn(H.at);R.from=R.to;R.fromTxt=R.toTxt;R.to=a;R.toTxt=at;R.out=null;S.rpPrev=null;renderRoutes(true);drawDynamic()});
  on('rpPickF',()=>{R.pick=R.pick==='from'?null:'from';renderRoutes(true)});on('rpPickT',()=>{R.pick=null;renderRoutes(true)});
  document.querySelectorAll('input[name=rpRule]').forEach(b=>b.onchange=()=>{R.noRule=b.value==='none';renderRoutes(true)});
  const a=$('rpAdd');if(a)a.onchange=()=>{const p=+a.value;if(p&&!R.extra.includes(p))R.extra.push(p);renderRoutes(true)};
  document.querySelectorAll('[data-rpx]').forEach(b=>b.onclick=()=>{R.extra=R.extra.filter(p=>p!==+b.dataset.rpx);renderRoutes(true)});
  on('rpGo',rpFind);on('rpClear',()=>{R.out=null;R.err='';R.why=null;R.to=null;R.toTxt='';R.sel=null;R.all=false;S.rpPrev=null;renderRoutes(true);drawDynamic()})}
// a station tapped on the map while the route planner is open: the end of the trip, or its start if that pin is on
function rpMapTap(i){const R=S.rp;if(R.pick==='from'){R.from=i;R.fromTxt=sn(i);R.pick=null}else{R.to=i;R.toTxt=sn(i)}R.out=null;R.err='';S.rpPrev=null;renderRoutes(true);drawDynamic()}
function rpFind(){const R=S.rp,H=rpHere();if(!H)return;R.err='';R.why=null;R.pick=null;R.all=false;
  const f=R.from!=null&&sn(R.from)===$('rpFrom').value?R.from:rpStation($('rpFrom').value||sn(H.at));const to=R.to!=null&&sn(R.to)===$('rpTo').value?R.to:rpStation($('rpTo').value);
  if(f<0)R.err='No station called “'+$('rpFrom').value+'”.';else if(to<0)R.err=$('rpTo').value.trim()?'No station called “'+$('rpTo').value+'”.':'Choose where to go.';else if(f===to)R.err='That is where you start.';
  if(R.err){R.out=null;S.rpPrev=null;rpOutRender();drawDynamic();return}
  R.from=f;R.to=to;R.fromTxt=sn(f);R.toTxt=sn(to);$('rpFrom').value=sn(f);$('rpTo').value=sn(to);
  const t0=rpT0(H);const U=R.noRule?null:new Set([...H.U,...R.extra]);const rows=rpRows();
  R.busy=true;R.out=null;S.rpPrev=null;rpOutRender();
  setTimeout(()=>{try{const q={src:f,t0,dst:to,U,skBan:skBanFor(),banned:bannedFor(),rows};const t1=performance.now();const r=rpSearch(q);
      R.out=Object.assign(r,{rows,q,key:rpKey(),ms:Math.round(performance.now()-t1)});R.sel=rpDefault(R.out);if(r.res.every(x=>x.arr===Infinity))R.why=rpWhy(q)}
    catch(e){R.err='The search failed ('+(e&&e.message)+').'}
    R.busy=false;const c=$('rpClear');if(c)c.hidden=false;rpOutRender();showTrip(S.rpPrev);drawDynamic();nearView($('rpRes'))},20)}
function rpBest(O){let b=Infinity,k=-1;O.rows.forEach((r,i)=>{if((r.mins||r.k==='none')&&O.res[i].arr<b){b=O.res[i].arr;k=i}});return k}
function rpDefault(O){const k=rpBest(O);return k>=0?k:O.res.findIndex(x=>x.arr<Infinity)}
// nothing reachable: is it the prefecture rule?
function rpWhy(q){const lim='within '+RP_DAYS+' days';if(!q.U)return {msg:'No way there '+lim+', even with unlimited Shinkansen.'};
  const r=rpSearch(Object.assign({},q,{U:null,rows:[{k:'inf',cfg:{mins:0,frm:null,t0:null}}]})).res[0];
  if(!r.days)return {msg:'No way there '+lim+', even with unlimited Shinkansen and no prefecture rule.'};
  const ps=[];for(const L of r.days)for(const l of L){const T=RT[l.r];for(let i=l.b;i<l.a;i++)for(const p of T.pps[i])if(!q.U.has(p)&&!ps.includes(p))ps.push(p)}
  const block=ps.filter(p=>p!==spref(q.dst));const here=spref(q.src);
  return {msg:(!q.U.has(here)?'You have not unlocked '+pn(here)+', so from '+sn(q.src)+' you can only travel inside it. ':'')+
    (block.length?'The way there crosses '+block.map(pn).join(', ')+', which '+(block.length>1?'are':'is')+' not counted as unlocked.':'The prefecture rule blocks it: a ride may end in only one new prefecture.'),add:block}}
function rpOutRender(){const el=$('rpOut');if(!el)return;const O=S.rp.out,sel=O&&S.rp.sel!=null&&O.res[S.rp.sel];S.rpPrev=sel&&sel.days?[].concat(...sel.days):null;el.innerHTML=rpOutHtml();
  el.querySelectorAll('[data-rpsel]').forEach(b=>b.onclick=()=>{S.rp.sel=+b.dataset.rpsel;rpOutRender();showTrip(S.rpPrev);drawDynamic()});
  el.querySelectorAll('[data-rpadd]').forEach(b=>b.onclick=()=>{for(const p of b.dataset.rpadd.split(',').map(Number))if(!S.rp.extra.includes(p))S.rp.extra.push(p);S.rp.noRule=false;renderRoutes(true);rpFind()});
  const al=$('rpAll');if(al)al.onclick=()=>{S.rp.all=!S.rp.all;rpOutRender()};
  const pl=$('rpPlan');if(pl)pl.onclick=()=>{S.useSk=true;goTo(S.rp.to)}}
function rpWhen(t,O){return fmtS(t,O.t0)}
// the Shinkansen minutes your cards make: each alone, and any of them together (on top of a pass not yet started)
function rpSums(hand){const out=new Set();const m=hand.mins.slice(0,8),n=m.length;for(let b=hand.held?0:1;b<(1<<n);b++){let s=hand.held||0,k=0;for(let i=0;i<n;i++)if(b>>i&1){s+=m[i];k++}if(!stackOn()&&k+(hand.held?1:0)>1)continue;out.add(s)}return out}
// one row per amount of Shinkansen that changes the arrival, plus those your own cards make; the rest on request
function rpOutHtml(){const R=S.rp,O=R.out;
  if(R.busy)return '<p class="muted" style="margin-top:12px">Searching every amount of Shinkansen…</p>';
  if(R.err)return '<p class="err" style="margin-top:12px">'+esc(R.err)+'</p>';
  if(R.pick==='from')return '<p class="small muted" style="margin-top:12px">Tap a station on the map for where you start.</p>';
  if(!O)return '<p class="small muted" style="margin-top:12px">Type a station or tap it on the map. You get the earliest arrival with no Shinkansen, with every amount of Shinkansen minutes, and with each unlimited card, over up to '+RP_DAYS+' days.</p>';
  const H=rpHere(),q=O.q,hand=H?rpHand(H):{mins:[],tot:0,held:0,frm:new Set()},sums=rpSums(hand);let h='<div id="rpRes">';
  if(O.t0!==q.t0)h+='<p class="small muted" style="margin-top:12px">Starts '+esc(fmtT(O.t0))+': '+(q.t0%DAY>C.T_END?'the overrun after '+hm(C.T_END)+' comes off that morning':'trains can be boarded from '+hm(C.T_START)+' to '+hm(C.T_END))+'.</p>';
  if(O.key!==rpKey())h+='<p class="small warn" style="margin-top:12px">The race has moved on since this search. Press Find routes again.</p>';
  if(R.why){const A=R.why.add||[];return h+'<p class="err" style="margin-top:12px">'+esc(R.why.msg)+'</p>'+(A.length?'<div class="act"><button class="btn add" data-rpadd="'+A.join(',')+'">Count '+(A.length>1?'all '+A.length:esc(pn(A[0])))+' as unlocked</button></div>'+(A.length>1?'<div class="row" style="margin-top:10px;gap:6px"><span class="small muted">or only</span>'+A.map(p=>'<button class="btn sm" data-rpadd="'+p+'">'+esc(pn(p))+'</button>').join('')+'</div>':''):'')+'</div>'}
  const none=O.res[0].arr,bk=rpBest(O),best=bk>=0?O.res[bk].arr:Infinity;let prev=null,hid=0;
  // sooner than what: than without Shinkansen or, when that does not get there, than the least that does
  const bi=O.res.findIndex((x,i)=>x.arr<Infinity&&(O.rows[i].k==='none'||O.rows[i].mins)),base=bi>=0?O.res[bi].arr:Infinity;const rows=[];
  O.rows.forEach((r,i)=>{const x=O.res[i],sp=rpSpan(x.days);const mine=(r.mins&&sums.has(r.mins))||(r.frm&&hand.frm.has(r.frm));let show;
    if(r.k==='none'){show=true;prev=x.arr}else if(r.mins){show=x.arr<prev;if(show)prev=x.arr}else if(r.ref)show=x.arr<best;else show=false;
    if(!(show||mine||i===R.sel||R.all)){hid++;return}
    const gain=x.arr===Infinity?'no way within '+RP_DAYS+' days':r.k==='none'?'no card':i===bi?'the least that works':base===Infinity?'the only way':x.arr<base?dur(base-x.arr)+' sooner':'no sooner';
    const cards=r.mins?rpCards(r.mins).split(' or ').slice(0,2).join(' or ')+(rpCards(r.mins)?' min card'+(/\+/.test(rpCards(r.mins))?'s':''):''):r.ref?(sp?dur(sp.span)+' of Shinkansen; no such card':'no such card'):r.frm?'one card':'';
    rows.push('<li class="'+(show||mine?'':'flat')+'"><button data-rpsel="'+i+'" aria-pressed="'+(i===R.sel)+'"><span class="w">'+esc(r.k==='none'?'No Shinkansen':r.ref?'Unlimited':r.lab)+(mine?' <span class="tag util">your cards</span>':'')+(i===bk&&best<none?' <span class="tag sk">fastest</span>':'')+'</span><span class="a">'+(x.arr<Infinity?esc(rpWhen(x.arr,O)):'–')+'</span><span class="c">'+esc(cards)+'</span><span class="s">'+gain+'</span></button></li>')});
  const xi=O.res[O.rows.findIndex(r=>r.ref)];
  if(none<Infinity&&best>=none)h+='<p class="small" style="margin-top:12px">'+(xi.arr<none?'No minute card up to '+RP_MINS[RP_MINS.length-1]+' minutes gets you there sooner.':'No amount of Shinkansen gets you there sooner.')+'</p>';
  h+='<ul class="ladder">'+rows.join('')+'</ul>';
  if(hid||R.all)h+='<button class="lnk small" id="rpAll" style="margin-top:6px">'+(R.all?'Show only what makes a difference':'Show all amounts and cards ('+hid+' more)')+'</button>';
  const sel=R.sel!=null?O.res[R.sel]:null;if(sel)h+=rpRouteHtml(sel,O.rows[R.sel],O,H);
  return h+'</div>'}
function rpRouteHtml(x,row,O,H){if(!x.days)return '<p class="muted" style="margin-top:12px">'+esc(row.lab)+': no way there within '+RP_DAYS+' days.</p>';
  const sp=rpSpan(x.days);let h='<div class="rproute"><h3>'+esc(row.ref?'Unlimited Shinkansen':row.k==='none'?'Without Shinkansen':'With '+row.lab.replace(/^U/,'u'))+': '+esc(rpWhen(x.arr,O))+'</h3>'+(sp?'<p class="small muted">Shinkansen '+esc(sn(sp.first.from))+' '+hm(sp.first.dep)+' → '+esc(sn(sp.last.to))+' '+hm(sp.last.arr)+', '+dur(sp.span)+(sp.n>1?', '+(sp.n-1)+' change'+(sp.n>2?'s':''):'')+'</p>':'');
  x.days.forEach((L,i)=>{const d=O.d0+i;
    if(i){const P=x.days[i-1];const at=L.length?L[0].from:(P.length?P[P.length-1].to:O.q.src);const a=P.length?P[P.length-1].arr:null;const over=a!=null?Math.max(0,Math.ceil(a-((d-1)*DAY+C.T_END))):0;
      h+='<div class="rpstay">'+uico('bed')+' Night at <b>'+esc(sn(at))+'</b>'+(a!=null?' (arrive '+hm(a)+(over?', '+over+' min after '+hm(C.T_END):'')+')':'')+'. '+esc('Day '+(d+1))+' starts '+hm(C.T_START+over)+'.</div>'}
    if(x.days.length>1||isWe(d))h+='<div class="rpday2">'+esc(dayLabel(d))+(isWe(d)?' <span class="wk">weekend timetable</span>':'')+'</div>';
    h+=L.length?'<div class="leg" style="margin-top:6px">'+L.map(l=>'<span class="tm">'+hm(l.dep)+'</span><span>'+kindTag(l)+' '+esc(sn(l.from))+' → '+esc(sn(l.to))+(spref(l.from)!==spref(l.to)?' <span class="muted">into '+esc(pn(spref(l.to)))+'</span>':'')+'</span><span class="tm">'+hm(l.arr)+'</span>').join('')+'</div>':'<div class="small muted">No trains this day.</div>'});
  const live=!!(H&&planOn()&&S.proj&&S.proj.end&&O.q.src===H.at&&rpStart(H.t)===O.t0&&x.days.length===1);
  if(live)h+='<div class="act"><button class="btn add" id="rpPlan">Plan this trip</button><span class="small muted">Travel then finds it with the cards you hold.</span></div>';
  return h+'</div>'}
