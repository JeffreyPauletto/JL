// ---------------------------------------------------------------- plan builder
// the cards a plan spends (played at a station or carried on a train), listed next to the send buttons (24 Nov 2026, after
// an Unlock card went out by mistake in j5)
function spendList(steps){const out=[];for(const st of steps||[]){if(st.op==='play'&&st.card)out.push(cname(st.card)+(st.pref?' on '+pn(+st.pref):''));
    else if(st.op==='ride'&&st.unlock!=null)for(const c of unlockList(st))out.push(cname(c)+' (on the train)')}return out}
function spendHtml(steps){const L=spendList(steps);return '<p class="small spend" data-spend>'+(L.length?'<b>Spends</b> '+L.map(esc).join(', ')+'.':'<span class="muted">Spends no cards.</span>')+'</p>'}
// how long an attempt may go on: when they unfold (rules 25), until it is done or until you want to be asked
function chalUntilTxt(st){const u=st.until,lim=u&&u%DAY<C.T_END;if(!lvPar(st.c,st.site??-1))return u?'give up by '+hm(u):'';return st.auto?'until it’s done'+(lim?', or give up by '+hm(u):''):lim?'ask me by '+hm(u):''}
function stepText(st){if(st.op==='ride'){const L=legOf(st);return hm(L.dep)+' '+L.name+' '+sn(L.from)+' → '+sn(L.to)+' '+hm(L.arr)+(st.unlock!=null?' · plays '+unlockList(st).map(cname).join(' + ')+' on the train':'')}
  if(st.op==='chal')return 'Attempt "'+CH[st.c].name+'"'+(chalUntilTxt(st)?' ('+chalUntilTxt(st)+')':'');
  if(st.op==='play')return 'Play '+cname(st.card)+(st.pref?' on '+pn(st.pref):'')+(st.steal?' (steal '+cname(st.steal)+')':'');
  if(st.op==='wait'&&st.opp!=null)return 'Wait until the bot unlocks '+pn(+st.opp)+' (at most until '+fmtS(st.until)+')';
  if(st.op==='wait')return 'Wait until '+fmtS(st.until);return st.op}
// project first, so the decision panel's line about the drafted plan reflects the plan as it is now
// a change to the plan after it was sealed and sent re-opens sending (27 Nov 2026, Jeff's report in j9: he removed a step with
// ✕ after sealing, Seal stayed greyed and the sealed plan ran in full); the sent orders stay in force until it is sent again
function planTouched(){const sig=JSON.stringify(S.plan),t=S.V?S.V.t:null;
  if(S.planSig!==undefined&&S.planSigT===t&&sig!==S.planSig&&S.V&&myTurn()&&ordersSent()&&!S.editSent){S.editSent=true;S.sentNote=null;S.planReopened=true;S.planSig=sig;S.planSigT=t;return true}
  S.planSig=sig;S.planSigT=t;return false}
function renderPlan(){saveDraft();const t=planTouched();project();if(t)renderHeader();if(t||(S.V&&S.V.need!=='plan'&&myTurn()&&!(ordersSent()&&!S.editSent)))renderDecideInner();renderPlan0(true)}
const NEEDTXT={vote:'vote',pick:'card choice',respond:'answer',plan:'plan'};
// can the plan go now? alone (it is your move to plan) or together with the open vote, card choice or answer
function planSend(){const V=S.V,P=S.proj,live=planLive();const combo=!live&&myTurn()&&!!V.need&&V.need!=='plan';const body=combo?decisionBody():null;const clash=combo?draftClash():[];const noFrom=combo&&!draftFrom(V);
  return {live,combo,body,clash,noFrom,what:NEEDTXT[V.need]||'turn',ok:!!((live||(combo&&!!body))&&S.plan.length&&!P.errs.length&&!clash.length&&!noFrom&&!S.sending)}}
function sendPlanNow(){if(planLive())send({plan:S.plan.map(x=>Object.assign({},x))});else{const b=decisionBody();if(b&&!draftClash().length&&draftFrom(S.V))send(Object.assign(b,{plan_next:S.plan.map(x=>Object.assign({},x))}))}}
function renderPlan0(fresh){if(!fresh)project();const el=$('planPanel'),V=S.V,P=S.proj;if(!P){el.hidden=true;el.innerHTML='';renderTool();renderTray();return}
  const E=P.end,here=spref(E.at),q=planSend(),n=S.plan.length,offer=q.live&&S.keepPlanOffer&&V.plan&&V.plan.length;const tool=$('toolPanel'),y0=tool.hidden?null:tool.getBoundingClientRect().top;
  // no steps, nothing to offer: the panel stays out of the way
  el.hidden=!(n||offer);let h='';
  if(!el.hidden){
    h='<div class="spread"><h2>'+(q.live||!myTurn()?'Plan':'Next plan')+'</h2>'+(n?'<span class="small muted">Ends at '+esc(sn(E.at)+(sn(E.at)===pn(here)?'':', '+pn(here)))+' ('+(E.U.has(here)?'unlocked':'locked')+'), '+esc(fmtS(E.t,V.t))+(E.unc?' plus challenge time':'')+'</span>':'')+'</div>';
    if(offer)h+='<div class="note calm" style="margin-top:8px">You still have '+V.plan.length+' step'+(V.plan.length===1?'':'s')+' from your last plan.<div class="act" style="margin-top:8px"><button class="btn add" id="keepPlan">Keep that plan</button><button class="btn" id="editPlan">Edit it</button></div></div>';
    if(!q.live&&n)h+='<p class="small muted" style="margin-top:4px">'+(q.combo?(ordersSent()&&!S.editSent?'Your '+q.what+' is sent; this waits here for your next move.':draftFrom(V)?'Goes together with your '+q.what+', and starts '+draftFrom(V).how+'.':''):ordersSent()?'Your plan is sent. This one starts from where you are now.':'Kept here until it is your move.')+'</p>';
    if(S.planReopened&&S.editSent&&ordersSent())h+='<div class="note" style="margin-top:8px">You changed the plan you sent (#'+S.ordersDoc.seq+'). Send it again to replace it; until then the sent one stands.</div>';
    if(n){h+='<ol class="steps">'+P.recs.map((r,i)=>'<li class="'+(r.err?'bad':'')+'"><span class="nd">'+stepIcon(r)+'</span><div><div>'+stepHtml(r)+'</div>'+(r.err?'<div class="small err">'+esc(r.err)+'</div>':'')+(r.skip?'<div class="small muted">Not checked: an earlier step fails.</div>':'')+'</div><button class="x" data-rm="'+i+'" aria-label="Remove step '+(i+1)+(i<n-1?' and everything after it':'')+'">'+uico('close')+'</button></li>').join('')+'</ol>'+
      '<div class="act" style="margin-top:2px"><button class="btn primary" id="sendPlan"'+(q.ok?'':' disabled')+'>'+(q.combo?'Send '+q.what+' and plan':'Send plan')+'</button><button class="btn" id="clearPlan">Clear</button>'+(q.combo&&!q.body?'<span class="small muted">'+({vote:'Finish your vote first.',pick:'Choose your card first.',respond:'Choose your answer first.'}[V.need]||'')+'</span>':'')+'</div>'+spendHtml(S.plan)+
      (q.noFrom?'<p class="small err">'+esc(LEFT_MSG)+'</p>':q.clash.length?'<p class="small err">'+esc(clashMsg(q.clash))+'</p>':'')}}
  setHtml(el,h);bindPlan();renderTool();
  // steps added above keep the tool you are using where it is on the screen
  if(y0!==null&&!tool.hidden){const dy=tool.getBoundingClientRect().top-y0;if(Math.abs(dy)>1&&y0<stickBottom()+90)window.scrollBy(0,dy)}
  renderTray();renderRoutes();drawDynamic()}
function stepIcon(r){const st=r.st;if(st.op==='chal')return ico(ICONS.chal[st.c]);if(st.op==='play')return ico(ICONS.card[ctype(st.card)&&ctype(st.card).id]);if(st.op==='wait')return uico(st.until%DAY===C.T_START?'bed':'wait');return ''}
function kindTag(l){return '<span class="tag '+(l.kind==='sk'?'sk':l.kind==='ltd'?'ltd':l.kind==='ferry'?'ferry':'')+'">'+esc(l.name)+'</span>'}
// what a challenge pays with reward cards on: three times the cards, keep three
const rewTxt=(n,x)=>n&&x>1?cardsTxt(n*x)+', keep '+x:cardsTxt(n);
function stepHtml(r){const st=r.st;if(st.op==='ride'&&r.leg){const L=r.leg;return '<b class="mono">'+esc(fmtS(L.dep,S.V.t))+'</b> '+esc(sn(L.from))+' → <b>'+esc(sn(L.to))+'</b> <b class="mono">'+esc(fmtS(L.arr,S.V.t))+'</b><div class="small muted">'+kindTag(L)+(spref(L.from)!==spref(L.to)?' into '+esc(pn(spref(L.to))):'')+'</div>'+
    (r.unls||[]).map(u=>'<div class="small">Plays <b>'+esc(cname(u.card))+'</b> on this train: unlocks <b>'+esc(pn(u.K))+'</b> at <span class="mono">'+esc(hm(u.tk))+'</span></div>').join('')}
  if(st.op==='chal'){const c=CH[st.c];return 'Attempt <b>'+esc(c.name)+'</b> for '+rewTxt(c.reward,r.x)+(r.o?'<div class="small muted">'+esc(r.o[4]==='here'||r.o[4]==='nearby'?'From '+sn(r.at0):r.o[4]==='apprentice'?'Apprentice':r.o[4])+(r.exp!=null?', about '+dur(Math.round(r.exp))+' expected':'')+(chalUntilTxt(st)?', '+chalUntilTxt(st):'')+'</div>':'')}
  if(st.op==='play')return 'Play <b>'+esc(cname(st.card))+'</b>'+(st.pref?' on '+esc(pn(st.pref)):'')+(st.steal?', steal '+esc(cname(st.steal)):'')+(st.trip?' on the '+esc(RT[st.trip[0]][0]):'')+
    (r.passMins!=null?'<div class="small muted">Your Shinkansen pass now allows '+r.passMins+' minutes.</div>':'')+(r.lx?'<div class="small muted">Each try of your next attempt has '+(r.lx===1?'the usual chance':timesTxt(r.lx)+' the usual chance')+'.</div>':'')+(r.x>1?'<div class="small muted">Your next challenge in '+esc(pn(spref(r.at0)))+' pays '+r.x+'x.</div>':'')+(r.note?'<div class="small warn">'+esc(r.note)+'</div>':'');
  if(st.op==='wait'&&st.opp!=null)return 'Wait until the bot unlocks <b>'+esc(pn(+st.opp))+'</b>, at most until <span class="mono">'+esc(fmtS(st.until,S.V.t))+'</span>'+
    (r.oppWait?'<div class="small muted">Ends the moment the bot unlocks it; later steps are checked then.</div>':'<div class="small muted">The bot has already unlocked it: no wait.</div>');
  if(st.op==='wait')return 'Wait until <b class="mono">'+esc(fmtS(st.until,S.V.t))+'</b>'+(st.until%DAY===C.T_START?'<div class="small muted">Stop for the night</div>':'');return esc(st.op)}
function bindPlan(){const el=$('planPanel');el.querySelectorAll('[data-rm]').forEach(b=>b.onclick=()=>{S.plan.splice(+b.dataset.rm);S.routeRes=null;renderPlan()});
  const on=(i,f)=>{const b=$(i);if(b)b.onclick=f};on('sendPlan',sendPlanNow);on('clearPlan',()=>{S.plan=[];S.routeRes=null;renderPlan()});on('keepPlan',()=>send({keep_plan:true}));
  on('editPlan',()=>{S.plan=S.V.plan.map(x=>Object.assign({},x));S.keepPlanOffer=false;renderPlan()});
  watchSend('plan',$('sendPlan'))}
// the bar above the tabs (phone): what is ready to go, while its own Send button is off the screen. First an open vote, card
// choice or answer, once it is complete; then the drafted plan.
const SENDOB={},SENDVIS={plan:false,dec:false};
function watchSend(k,b){if(SENDOB[k])SENDOB[k].disconnect();SENDVIS[k]=false;if(!b)return;
  try{const o=SENDOB[k]=new IntersectionObserver(es=>{const v=es[es.length-1].isIntersecting;if(v!==SENDVIS[k]){SENDVIS[k]=v;renderTray()}},{rootMargin:'-'+Math.round(stickBottom())+'px 0px -58px 0px'});o.observe(b)}catch(e){}}
function trayHtml(){const V=S.V;if(!planOn()||isWide()||S.replay||!S.proj)return '';const sent=ordersSent()&&!S.editSent,n=S.plan.length,q=planSend();
  const bar=(a,b,cls,go,id,dis)=>'<button class="l" id="trayGo"><b>'+a+'</b><span class="'+cls+'">'+b+'</span></button>'+(go?'<button class="btn primary" id="'+id+'"'+(dis?' disabled':'')+'>'+go+'</button>':'');
  if(myTurn()&&V.need!=='plan'&&!sent){const b=decisionBody();const src=$({vote:'sendVote',pick:'sendPick',respond:'sendResp'}[V.need]);
    if(b&&src&&!src.disabled)return SENDVIS.dec?'':bar(esc(V.need==='vote'?b.vote.length+' stamped out':src.textContent),n?draftOk()&&S.sendDraft!==false?'Your next plan goes along ('+n+' step'+(n===1?'':'s')+')':'Your next plan stays here':V.need==='vote'?esc(b.vote.map(c=>CH[c].name).join(', ')):'You can plan your next step first',n&&!draftOk()?'err':'',V.need==='vote'?'Send vote':V.need==='pick'?'Keep':'Send','trayDec');
    return n?bar(n+' step'+(n===1?'':'s')+' planned','Goes along with your '+esc(q.what),'','Back to the '+esc(q.what),'trayBack'):''}
  if(!n||SENDVIS.plan||(sent&&S.sentBody&&S.sentBody.plan))return '';
  const P=S.proj,E=P.end,sp=spendList(S.plan),bad=P.recs.findIndex(r=>r.err);
  return bar(n+' step'+(n===1?'':'s')+' planned',esc(bad>=0?'Step '+(bad+1)+' does not work: see the plan':sp.length?'Spends '+sp.join(', '):'Ends at '+sn(E.at)+' '+fmtS(E.t,S.V.t)+(E.unc?' or later':'')),bad>=0?'err':'',q.live?'Send plan':'','traySend',!q.ok)}
function renderTray(){const el=$('tray'),h=trayHtml();document.documentElement.classList.toggle('trayon',!!h);el.hidden=!h;if(el.dataset.h===h)return;el.dataset.h=h;el.innerHTML=h;
  const on=(i,f)=>{const b=$(i);if(b)b.onclick=f};on('trayGo',()=>toView(myTurn()&&S.V.need!=='plan'&&!(ordersSent()&&!S.editSent)?$('decide'):$('planPanel')));
  on('traySend',sendPlanNow);on('trayBack',()=>toView($('decide')));on('trayDec',()=>{const b=$('sendVote')||$('sendPick')||$('sendResp');if(b)b.click()})}

// ---------------------------------------------------------------- the tools: one at a time (tabs on a wide screen, the bottom bar on the phone)
const TOOLS=[['travel','Travel','travel'],['chal','Challenges','chal'],['cards','Hand','hand'],['wait','Wait','wait'],['route','Route planner','route']];
function curTool(){return planOn()?S.addTab:'route'}
function routeOn(){return !!(S.pub&&S.pub.teams&&S.pub.phase!=='setup'&&!S.lp)}
function toolBadges(){const E=endNow();if(!E)return {};const me=ME();const ids=S.pub.board.concat(me.apprentice.filter(c=>!S.pub.board.includes(c)));
  return {chal:ids.filter(c=>{const s=chalState(c,E);return s&&s.k==='ok'}).length,cards:E.hand.length}}
function renderTool(){const on=planOn(),any=on||routeOn(),tp=$('toolPanel'),tb=$('tabbar');tp.hidden=!any;tb.hidden=!on;document.documentElement.classList.toggle('nav',on);$('desk').classList.toggle('fin',!on);$('desk').classList.toggle('lvs',!on&&!!S.V&&S.V.need==='live');if(!any)return;
  const k=curTool(),B=on?toolBadges():{};
  const bdg=id=>B[id]?'<span class="bdg'+(id==='chal'?' ok':'')+'" title="'+(id==='chal'?B[id]+' doable where your plan leaves you':B[id]+' card'+(B[id]===1?'':'s'))+'">'+B[id]+'</span>':'';
  const tt=$('toolTabs');tt.hidden=!on;tt.innerHTML=on?TOOLS.map(([id,n])=>'<button role="tab" aria-selected="'+(k===id)+'" class="'+(k===id?'on':'')+'" data-tab="'+id+'">'+n+bdg(id)+'</button>').join(''):'';
  tb.innerHTML=on?TOOLS.map(([id,n,i])=>'<button class="'+(k===id?'on':'')+'" data-tab="'+id+'"'+(k===id?' aria-current="true"':'')+'><span class="ic">'+uico(i)+bdg(id)+'</span>'+n+'</button>').join(''):'';
  document.querySelectorAll('#toolTabs [data-tab]').forEach(b=>b.onclick=()=>openTool(b.dataset.tab,false));
  tb.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>openTool(b.dataset.tab,true));
  const ab=$('addBody');ab.hidden=k==='route';if(k==='route'){ab.innerHTML='';return}
  setHtml(ab,({travel:travelHtml,chal:chalHtml,cards:cardsHtml,wait:waitHtml})[k]());({travel:bindTravel,chal:bindChal,cards:bindCards,wait:bindWait})[k]();
  if(S.stripFor!==k+'|'+S.selC+'|'+S.selH){S.stripFor=k+'|'+S.selC+'|'+S.selH;stripTo(ab,'.jc.on')}}
// switch to a tool; go: bring it into view (on the phone, right under the map)
function openTool(k,go){S.addTab=k;S.stripFor=null;if(planOn()){project();renderTool();renderRoutes();renderTray();drawDynamic()}if(go)toView($('toolPanel'))}
function stickBottom(){const m=$('mapCol');return isWide()?document.querySelector('.top').getBoundingClientRect().bottom:m.getBoundingClientRect().bottom}
function toView(el){if(!el||el.hidden)return;const y=window.scrollY+el.getBoundingClientRect().top-(isWide()?stickBottom()+14:stickH()+6);const calm=window.matchMedia('(prefers-reduced-motion:reduce)').matches;window.scrollTo({top:Math.max(0,y),behavior:calm?'auto':'smooth'})}
function stickH(){return $('stats').offsetHeight+$('mapCol').offsetHeight}
function toolHead(title,ctx,right){return '<div class="toolh"><h2>'+title+'</h2><span class="ctx">'+ctx+'</span>'+(right||'')+'</div>'}
const atTxt=E=>esc(sn(E.at))+', '+esc(fmtS(E.t,S.V.t));
function goTo(st){if(!S.proj)return;S.dest=st;S.destTxt=sn(st);S.addTab='travel';S.routeRes=null;S.reachHtml='';findRoutes();renderPlan();toView($('toolPanel'))}

// ---------------------------------------------------------------- travel
function skCardsPlayable(E){return E.hand.filter(c=>ctype(c).kind==='sk')}   // "from…" conditions apply where you board; the search checks them there
function travelHtml(){const E=S.proj.end;const sks=skCardsPlayable(E);
  return toolHead('Travel','From '+atTxt(E))+
    '<div class="row nw"><input type="text" id="destIn" list="stList" class="grow" placeholder="Where to?" aria-label="Destination station" autocomplete="off" autocapitalize="words" spellcheck="false" enterkeyhint="search" value="'+esc(S.destTxt||'')+'"><button class="btn add" id="goFind">Find trains</button><datalist id="stList"></datalist></div>'+
    '<p class="small muted" style="margin-top:9px">'+(E.pass?'Your Shinkansen pass is ready'+(E.pass.t0==null&&passMins(E.pass)?' ('+passMins(E.pass)+' minutes)':'')+'.':sks.length?'<label><input type="checkbox" id="useSk"'+(S.useSk?' checked':'')+'> Use my Shinkansen cards; each route names the ones it plays</label>':'No Shinkansen card in hand.')+'</p>'+(S.routeRes||S.reachHtml?'':'<p class="small muted" style="margin-top:4px">Or tap a station on the map.</p>')+
    routeResHtml(E)+'<button class="lnk" id="reach" style="margin-top:10px">'+(S.reachHtml?'Hide where I can get to today':'Where can I get to today?')+'</button><div id="reachOut">'+(S.reachHtml||'')+'</div>'}
function bindTravel(){const el=$('addBody');const dl=$('stList');if(dl){if(!S.stAllHtml)stAll();dl.innerHTML=S.stAllHtml}
  const inp=$('destIn');if(inp){inp.oninput=()=>{S.destTxt=inp.value};inp.onkeydown=e=>{if(e.key==='Enter'){inp.blur();findFromInput()}}}
  const gf=$('goFind');if(gf)gf.onclick=findFromInput;const us=$('useSk');if(us)us.onchange=()=>{S.useSk=us.checked;if(S.dest!=null&&S.routeRes)findRoutes();renderPlan()};
  el.querySelectorAll('[data-addr]').forEach(b=>b.onclick=()=>addRoute(+b.dataset.addr));
  el.querySelectorAll('[data-trip]').forEach(b=>{const i=+b.dataset.trip;b.onclick=()=>{S.tripSel=i;S.preview=S.routeRes.list[i].legs;showTrip(S.preview);renderPlan()}});
  const rb=$('reach');if(rb)rb.onclick=()=>{if(S.reachHtml){S.reachHtml='';renderPlan()}else reachToday()};
  el.querySelectorAll('[data-dest]').forEach(b=>b.onclick=()=>goTo(+b.dataset.dest))}
// every station name once, for the two search boxes
function stAll(){const seen=new Set(),o=[];for(let i=0;i<NS;i++){const n=ST[i][0];if(seen.has(n))continue;seen.add(n);o.push('<option value="'+esc(n)+'">')}S.stAllHtml=o.join('')}
const fold=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[\s\-]+/g,'-');
function findFromInput(){const raw=($('destIn').value||'').trim();const v=fold(raw);if(!v)return;let idx=-1;
  if(S.dest!=null&&sn(S.dest)===raw)idx=S.dest;
  if(idx<0)for(let i=0;i<NS;i++)if(fold(ST[i][0])===v||ST[i][1]===raw){idx=i;break}
  if(idx<0)for(let i=0;i<NS;i++)if(fold(ST[i][0]).startsWith(v)){idx=i;break}
  if(idx<0){S.routeRes={msg:'No station called “'+esc(raw)+'”.',list:[]};renderPlan();return}
  S.dest=idx;S.destTxt=sn(idx);S.reachHtml='';findRoutes();renderPlan()}
function routeOpts(E,sk){return {U:E.U,sk:sk,skBan:skBanFor(),banned:bannedFor(),tEnd:dayOf(E.t)*DAY+C.T_END+C.LEEWAY,boardEnd:dayOf(E.t)*DAY+C.T_END,rounds:8}}
// why no route can be offered: card minutes, no card, the prefecture rule, or simply no train today
function passCfg(E){if(!E.pass)return null;const ct=CT[E.pass.type];return {mins:passMins(E.pass),frm:E.pass.t0==null?(ct.frm||null):null,t0:E.pass.t0}}
// rule sk_stack: the card sets to try on a Shinkansen route, fewest cards first: each card alone, then minute cards played
// together (onto a minute pass you hold but have not started, if any). Sets of equal total minutes are tried once.
function cardSets(E){const sks=skCardsPlayable(E).slice().sort((a,b)=>(minsOf(a)||999)-(minsOf(b)||999)||(a<b?-1:a>b?1:0));
  const held=E.pass&&E.pass.t0==null?passMins(E.pass):null;const out=E.pass?[[]]:sks.map(c=>[c]);
  if(!stackOn()||(E.pass&&!held))return out;const mc=sks.filter(c=>minsOf(c));const n=Math.min(mc.length,6);const combos=[];
  for(let m=1;m<(1<<n);m++){const cs=mc.slice(0,n).filter((c,i)=>m>>i&1);if(!E.pass&&cs.length<2)continue;combos.push(cs)}
  combos.sort((a,b)=>a.length-b.length||a.reduce((x,c)=>x+minsOf(c),0)-b.reduce((x,c)=>x+minsOf(c),0));const seenT=new Set();
  for(const cs of combos){const tot=(held||0)+cs.reduce((x,c)=>x+minsOf(c),0);if(seenT.has(tot))continue;seenT.add(tot);out.push(cs)}
  return out}
function passCfgs(E,sks){const stk=stackOn()?cardSets(E).filter(cs=>cs.length>(E.pass?0:1)).map(cs=>({mins:(E.pass?passMins(E.pass):0)+cs.reduce((x,c)=>x+minsOf(c),0),frm:null,t0:null})):[];
  if(E.pass){const p=passCfg(E);return [p].concat(p.t0==null&&p.mins?stk:[])}const seen=new Set(),out=[];
  for(const c of sks){const ct=CT[ctype(c).id];const k=(ct.mins||0)+'|'+(ct.frm||'');if(seen.has(k))continue;seen.add(k);out.push({mins:ct.mins||0,frm:ct.frm||null,t0:null})}
  const top=out.some(c=>!c.mins)?Infinity:Math.max(0,...out.map(c=>c.mins));
  for(const c of stk)if(c.mins>top&&!out.some(o=>o.mins===c.mins&&!o.frm))out.push(c);
  return out.sort((a,b)=>(a.mins||1e9)-(b.mins||1e9))}
function noRouteWhy(E,dst,canSk,sks,dropped){const t0=Math.max(E.t,E.ready);const name=esc(sn(dst));
  const limits=' (boarding ends at '+hm(C.T_END)+' and rides must arrive by '+hm(C.T_END+C.LEEWAY)+')';
  const any=raptor(E.at,t0,routeOpts(E,true));     // with unlimited Shinkansen, prefecture rule on
  if(any.best[dst]<Infinity){const L=any.legsTo(dst)||[];const skl=L.filter(l=>l.kind==='sk');
    if(!canSk)return sks.length&&!S.useSk?'Only reachable today by Shinkansen. Tick “Use my Shinkansen cards” to see those trains.':
      'Only reachable today by Shinkansen, and you have no Shinkansen card you can play here.';
    const cf=passCfgs(E,sks);const mx=cf.some(c=>!c.mins)?0:Math.max(...cf.map(c=>c.mins));
    const span=skl.length?skl[skl.length-1].arr-skl[0].dep:0;
    if(mx&&span>mx)return 'No way to reach '+name+' today on your Shinkansen card'+(cf.length>1?'s':'')+': the quickest way needs '+dur(span)+' of Shinkansen and your '+(cf.length>1?'cards allow at most ':'card allows ')+mx+' minutes (first Shinkansen departure to last arrival), and no combination with local trains gets there in time'+limits+'.';
    if(S.dropWhy)return 'No usable way to reach '+name+' today: '+esc(S.dropWhy);
    return 'No way to reach '+name+' today that your Shinkansen card allows (one Shinkansen journey'+(cf.some(c=>c.frm)?', boarded where the card says':'')+')'+limits+'.'}
  const noRule=Object.assign(routeOpts(E,true),{U:null});const r=raptor(E.at,t0,noRule);
  if(r.best[dst]<Infinity){const L=r.legsTo(dst)||[];const ps=[];
    for(const l of L){const R=RT[l.r];for(let i=l.b;i<l.a;i++)for(const q of (R[5][i]||[]))if(!E.U.has(q)&&!ps.includes(q))ps.push(q)}
    const end=spref(dst);const extra=ps.filter(q=>q!==end&&q!==spref(E.at));
    return 'No way to reach '+name+' today within the prefecture rule'+(extra.length?': the trains that get there pass through '+extra.map(pn).join(', ')+', which you have not unlocked.':
      ': you can only ride through prefectures you have unlocked, ending in at most one new one.')}
  return 'No train gets you to '+name+' today'+limits+'.'}
// a found route is offered only if the plan checker accepts it (Shinkansen minutes, boarding-prefecture rules, curses)
// u: [{card, K, j}]: Unlock cards carried on rides j (in order of play), each of which must unlock its K
function rideCards(u,j){const cs=u.filter(x=>x.j===j).map(x=>x.card);return cs.length===1?cs[0]:cs}
function routeCheck(L,u){const E=S.proj.end;const rides=L.map(l=>({op:'ride',r:l.r,k:l.k,d:l.d,b:l.b,a:l.a}));
  if(u&&!Array.isArray(u))u=[u];if(u)for(const j of new Set(u.map(x=>x.j)))rides[j].unlock=rideCards(u,j);const n0=S.proj.errs.length;
  const unl=(P,off)=>{if(!u)return {};const tks=[];for(const j of new Set(u.map(x=>x.j))){const rec=P.recs[S.plan.length+off+j];const want=u.filter(x=>x.j===j);
      if(!rec||!rec.unls||rec.unls.length!==want.length||rec.unls.some((x,i)=>x.K!==want[i].K))return null;tks.push(...rec.unls.map(x=>x.tk))}return {tk:tks[0],tks}};
  if(!L.some(l=>l.kind==='sk')){const P=simulate(S.V,S.plan.concat(rides));const x=unl(P,0);return P.errs.length<=n0&&x?Object.assign({ok:true,card:null},x):{ok:false}}
  let why='';for(const cs of cardSets(E)){const P=simulate(S.V,S.plan.concat(cs.map(c=>({op:'play',card:c})),rides));const x=unl(P,cs.length);
    if(P.errs.length<=n0&&x)return Object.assign({ok:true,card:cs.length?cs:null},x);why=why||P.errs[P.errs.length-1]||''}
  return {ok:false,sk:true,why:why.replace(/^Step \d+: /,'')}}
// rule ride_unlock: routes that play an Unlock card on the train as it enters one prefecture you have not unlocked
function unlockCards(E){return (S.pub&&S.pub.ride_unlock&&E.U.has(spref(E.at)))?E.hand.filter(c=>ctype(c).kind==='unlock'):[]}
const UNL_ORDER={opp:0,landlocked:1,kanto:2,'region:Tohoku':2,'region:Kyushu':2,'region:Kansai':2,'region:Chubu':2,'region:Chugoku|Shikoku':2,ends_a:2.5,any:3};
function cardRouteSearch(E,dst,cfgs){const cards=unlockCards(E);if(!cards.length)return [];const t00=Math.max(E.t,E.ready);
  const A0=raptor(E.at,t00,routeOpts(E,false));const Ks=[];
  // candidates also from Shinkansen reach (j18: Ōmiya -> Fukushima; by local trains Tochigi is only reachable through Ibaraki)
  const As=[A0];if(cfgs&&cfgs.length)As.push(raptor(E.at,t00,routeOpts(E,true)));
  for(const Ax of As)for(let s=0;s<NS;s++){if(Ax.best[s]===Infinity)continue;const q=spref(s);if(!E.U.has(q)&&q!==spref(dst)&&!Ks.includes(q))Ks.push(q)}
  const out=[],seen=new Set();
  for(const K of Ks){const fit=cards.filter(c=>unlockFits(c,K)).sort((a,b)=>UNL_ORDER[ctype(a).cond]-UNL_ORDER[ctype(b).cond]||(a<b?-1:a>b?1:0));if(!fit.length)continue;
    const card=fit[0];const U2=new Set(E.U);U2.add(K);const o=Object.assign(routeOpts(E,false),{U:U2});let t0=t00;
    for(let q=0;q<3;q++){let last=null;const A=raptor(E.at,t0,o);
      for(const cfg of cfgs.concat([null])){const res=cfg?passSearch(E.at,t0,o,cfg,A):A;if(res.best[dst]===Infinity)continue;
        const L=res.legsTo(dst);if(!L||!L.length)continue;last=Math.max(last??-Infinity,L[0].dep);
        const key=L.map(l=>l.r+'.'+l.k+'.'+l.d).join('|');if(seen.has(key))continue;seen.add(key);
        const j=L.findIndex(l=>{const R=RT[l.r];for(let i=l.b;i<l.a;i++)for(const p of R.pps[i])if(!E.U.has(p))return true;return false});if(j<0)continue;
        const ck=routeCheck(L,[{card,K,j}]);if(!ck.ok)continue;
        out.push({legs:L,sk:L.some(l=>l.kind==='sk'),card:ck.card,unlocks:[{card,K,j,tk:ck.tk}]})}
      if(last===null)break;t0=last+1}}
  if(multiOn()&&cards.length>=2)out.push(...chainRouteSearch(E,dst,cfgs,cards,seen));
  return out}
// rule ride_unlock_multi: routes that play two or more Unlock cards on trains. A search that counts every prefecture one of
// your cards could unlock as unlocked finds candidate routes; the prefectures each one enters are then matched to cards
// (restrictive cards first) and the plan checker confirms it. If a route needs more cards than you hold, subsets of its
// prefectures are tried as well.
function lockedSeq(L,U0,dst){const U=new Set(U0);const seq=[];
  L.forEach((l,j)=>{const R=RT[l.r];for(let i=l.b;i<l.a;i++){for(;;){const nw=[...R.pps[i]].filter(p=>!U.has(p));if(!nw.length)break;const p1=spref(R[2][i+1]);
      const K=(nw.length===1&&nw[0]===p1)?p1:Math.min(...nw.filter(p=>p!==p1));U.add(K);seq.push({j,K})}}});
  // the last ride may end in one prefecture you have not unlocked, without a card
  if(seq.length){const x=seq[seq.length-1];if(x.j===L.length-1&&x.K===spref(L[L.length-1].to))seq.pop()}
  return seq}
function matchCards(seq,cards){const order=cards.slice().sort((a,b)=>UNL_ORDER[ctype(a).cond]-UNL_ORDER[ctype(b).cond]||(a<b?-1:a>b?1:0));
  const used=new Set();const pick=[];
  const go=i=>{if(i===seq.length)return true;for(const c of order){if(used.has(c)||!unlockFits(c,seq[i].K))continue;used.add(c);pick[i]=c;if(go(i+1))return true;used.delete(c)}return false};
  return go(0)?seq.map((x,i)=>({j:x.j,K:x.K,card:pick[i]})):null}
function chainRouteSearch(E,dst,cfgs,cards,seen){const t00=Math.max(E.t,E.ready);const out=[];
  const fitAll=PREFS.filter(q=>!E.U.has(q)&&cards.some(c=>unlockFits(c,q)));
  const tried=new Set();const sets=[fitAll];
  const runSet=T=>{const key=T.slice().sort((a,b)=>a-b).join(',');if(tried.has(key))return [];tried.add(key);const U2=new Set(E.U);for(const q of T)U2.add(q);
    const o=Object.assign(routeOpts(E,false),{U:U2});let t0=t00;const found=[];
    for(let q=0;q<3;q++){let last=null;const A=raptor(E.at,t0,o);
      for(const cfg of cfgs.concat([null])){const res=cfg?passSearch(E.at,t0,o,cfg,A):A;if(res.best[dst]===Infinity)continue;
        const L=res.legsTo(dst);if(!L||!L.length)continue;last=Math.max(last??-Infinity,L[0].dep);found.push(L)}
      if(last===null)break;t0=last+1}
    return found};
  const handle=L=>{const seq=lockedSeq(L,E.U,dst);if(seq.length<2)return seq;const m=seq.length<=cards.length?matchCards(seq,cards):null;
    const key=L.map(l=>l.r+'.'+l.k+'.'+l.d).join('|')+'#'+seq.map(x=>x.K).join(',');
    if(m&&!seen.has(key)){seen.add(key);const ck=routeCheck(L,m);if(ck.ok)out.push({legs:L,sk:L.some(l=>l.kind==='sk'),card:ck.card,unlocks:m.map((x,i)=>Object.assign({},x,{tk:ck.tks[i]}))})}
    return seq};
  const more=[];
  for(const L of runSet(fitAll)){const seq=handle(L);if(seq.length>=2)more.push([...new Set(seq.map(x=>x.K))].filter(q=>cards.some(c=>unlockFits(c,q))))}
  // smaller sets drawn from the prefectures those routes enter (at most 5 each, so at most 26 more searches per route)
  for(const ks of more.slice(0,2)){const K5=ks.slice(0,5);const n=K5.length;
    for(let m=1;m<(1<<n);m++){const T=K5.filter((_,i)=>m&(1<<i));if(T.length<2||T.length>cards.length)continue;for(const L of runSet(T))handle(L)}}
  return out}
function findRoutes(){const E=S.proj.end;const dst=S.dest;if(dst==null)return;const sks=skCardsPlayable(E);const canSk=!!E.pass||(S.useSk&&sks.length>0);S.tripSel=0;
  if(dst===E.at){S.routeRes={list:[],msg:'You will already be at '+esc(sn(dst))+'.'};S.preview=null;return}
  const list=[];const seen=new Set();let t0=Math.max(E.t,E.ready);let dropped=0;S.dropWhy='';
  const cfgs=canSk?passCfgs(E,sks):[];
  for(let q=0;q<6&&list.length<5;q++){let last=null;const A=raptor(E.at,t0,routeOpts(E,false));
    for(const cfg of cfgs.concat([null])){const res=cfg?passSearch(E.at,t0,routeOpts(E,false),cfg,A):A;if(res.best[dst]===Infinity)continue;
      const L=res.legsTo(dst);if(!L||!L.length)continue;last=Math.max(last??-Infinity,L[0].dep);const key=L.map(l=>l.r+'.'+l.k+'.'+l.d).join('|');if(seen.has(key))continue;seen.add(key);
      const ck=routeCheck(L);if(!ck.ok){if(ck.sk){dropped++;S.dropWhy=S.dropWhy||ck.why}continue}list.push({legs:L,sk:L.some(l=>l.kind==='sk'),card:ck.card})}
    if(last===null)break;t0=last+1}
  const arrOf=R=>R.legs[R.legs.length-1].arr;const byArr=(a,b)=>arrOf(a)-arrOf(b)||a.legs[0].dep-b.legs[0].dep;
  // with an Unlock card played on the train: only routes that beat every route without it
  const plainBest=list.length?Math.min(...list.map(arrOf)):Infinity;const triedCard=unlockCards(E).length>0;
  const cr=triedCard?cardRouteSearch(E,dst,cfgs).filter(R=>arrOf(R)<plainBest).sort(byArr).slice(0,3):[];
  list.push(...cr);list.sort(byArr);
  S.routeRes={list,dropped,msg:list.length?'':noRouteWhy(E,dst,canSk,sks,dropped)+(triedCard?' Playing your Unlock card on the train does not open a way there today either.':'')};S.preview=list[0]?list[0].legs:null;showTrip(S.preview)}
// the trains found: the picked one spelled out, the others on one line each
function routeResHtml(E){const R=S.routeRes;if(!R)return '';if(!R.list.length)return '<p class="err" style="margin-top:12px">'+R.msg+'</p>';
  return '<div class="stack trips">'+R.list.map((x,i)=>tripHtml(x,i,E)).join('')+'</div>'+(R.dropped?'<p class="small muted" style="margin-top:8px">Faster Shinkansen routes need more Shinkansen time than your card allows.</p>':'')}
function cardUse(R,E){if(!R.card)return R.sk&&!E.pass&&skCardsPlayable(E).length?'plays '+cname(skCardsPlayable(E)[0]):'';const m=R.card.map(c=>minsOf(c)).join(' + ');
  return E.pass?'adds '+m+' min to your pass':R.card.length>1?'plays '+R.card.length+' cards, '+m+' min':'plays '+cname(R.card[0])}
function tripHtml(R,i,E){const L=R.legs,a=L[L.length-1].arr,us=R.unlocks||[],on=i===(S.tripSel||0);const ch=L.length-1;const use=cardUse(R,E);
  return '<div class="item trip'+(on?' sel':'')+'"><button class="triph" data-trip="'+i+'" aria-expanded="'+on+'"><span class="t">'+esc(fmtS(L[0].dep,S.V.t))+' → '+esc(fmtS(a,S.V.t))+'</span><span class="sum">'+dur(a-L[0].dep)+', '+(ch?ch+' change'+(ch===1?'':'s'):'direct')+'</span>'+
      (on?'':'<span class="via">'+L.map(kindTag).join(' ')+'</span>')+'</button><button class="btn'+(on?' add':'')+'" data-addr="'+i+'" aria-label="Add the '+esc(hm(L[0].dep))+' to the plan">Add</button>'+
    (use||us.length?'<div class="use small">'+(use?cap1(esc(use)).replace(esc(R.card&&R.card.length===1&&!E.pass?cname(R.card[0]):'\u0000'),m=>'<b>'+m+'</b>')+'. ':'')+
      us.map(x=>'Plays <b>'+esc(cname(x.card))+'</b> on the '+esc(hm(L[x.j].dep))+' '+esc(L[x.j].name)+' as it enters <b>'+esc(pn(x.K))+'</b> ('+esc(hm(x.tk))+'), so you can ride through. ').join('')+'</div>':'')+
    (on?'<div class="leg">'+L.map(l=>'<span class="tm">'+hm(l.dep)+'</span><span>'+kindTag(l)+' '+esc(sn(l.from))+' → '+esc(sn(l.to))+'</span><span class="tm">'+hm(l.arr)+'</span>').join('')+'</div>':'')+'</div>'}
function addRoute(i){const R=S.routeRes.list[i];if(!R)return;const E=S.proj.end;
  if(R.sk){const cs=R.card?[].concat(R.card):(!E.pass&&skCardsPlayable(E).length?[skCardsPlayable(E)[0]]:[]);for(const c of cs)S.plan.push({op:'play',card:c})}
  const us=R.unlocks||[];R.legs.forEach((l,n)=>S.plan.push(Object.assign({op:'ride',r:l.r,k:l.k,d:l.d,b:l.b,a:l.a},us.some(x=>x.j===n)?{unlock:rideCards(us,n)}:{})));
  S.routeRes=null;S.preview=null;S.reachHtml='';S.dest=null;S.destTxt='';afterRide()}
// a ride that ends in a locked prefecture: next you will want one of the challenges you can do there
function afterRide(){project();const E=S.proj.end;if(!S.proj.errs.length&&!E.U.has(spref(E.at))&&toolBadges().chal){S.addTab='chal';S.selC=null;S.stripFor=null}renderPlan()}
let REACH_CACHE=null;
function reachFrom(E){const t0=Math.max(E.t,E.ready);const key=[E.at,t0,[...E.U].sort().join(','),E.pass?E.pass.type+'@'+E.pass.t0:'',BOT().unlocked.join(','),[...skBanFor()].join(','),[...bannedFor()].join(';')].join('|');
  if(REACH_CACHE&&REACH_CACHE.key===key)return REACH_CACHE.res;const cfg=passCfg(E);const res=cfg?passSearch(E.at,t0,routeOpts(E,false),cfg):raptor(E.at,t0,routeOpts(E,false));REACH_CACHE={key,res};return res}
// earliest station in the current (locked) prefecture, reachable today, where a challenge can be attempted (not: a station to leave out)
function nearestDoable(cid,E,res,not){const here=spref(E.at);let best=null;
  for(let s=0;s<NS;s++){if(s===not||res.best[s]===Infinity||spref(s)!==here)continue;if(!optionsAt(cid,s).length)continue;if(!best||res.best[s]<best[1])best=[s,res.best[s]]}
  return best}
function reachToday(){const E=S.proj.end;const res=reachFrom(E);const here=spref(E.at);const row=(a,s,t)=>'<tr>'+(a?'<td class="wrap">'+esc(a)+'</td>':'')+'<td class="wrap">'+esc(sn(s))+'</td><td class="mono">'+esc(fmtS(t,S.V.t))+'</td><td><button class="btn sm" data-dest="'+s+'">Trains</button></td></tr>';
  if(!E.U.has(here)){let n=0;const main=[];for(let s=0;s<NS;s++)if(res.best[s]<Infinity&&s!==E.at){n++;if(spref(s)===here)main.push(s)}
    main.sort((a,b)=>IMP[b]-IMP[a]);const top=main.slice(0,8).sort((a,b)=>res.best[a]-res.best[b]);
    S.reachHtml='<p class="small" style="margin-top:6px">'+esc(pn(here))+' is locked for you: you can ride anywhere inside it ('+n+' stations today) but not leave until you complete a challenge here or play an Unlock card. Challenges shows the nearest place for each one.</p>'+
      (top.length?'<div class="tscroll"><table class="t"><tr><th>Main stations</th><th>Arrive</th><th></th></tr>'+top.map(s=>row('',s,res.best[s])).join('')+'</table></div>':'');renderPlan();return}
  const byP=new Map();
  for(let s=0;s<NS;s++){if(res.best[s]===Infinity||s===E.at)continue;const p=spref(s);if(E.U.has(p))continue;const cur=byP.get(p);
    const score=res.best[s]-ST[s][5]*2;if(!cur||score<cur[1])byP.set(p,[s,score,res.best[s]])}
  const rows=[...byP.entries()].sort((a,b)=>a[1][2]-b[1][2]);
  S.reachHtml=rows.length?'<div class="tscroll"><table class="t" style="margin-top:6px"><tr><th>New prefecture</th><th>Station</th><th>Arrive</th><th></th></tr>'+rows.map(([p,[s,,a]])=>row(pn(p),s,a)).join('')+'</table></div>'+
    '<p class="small muted" style="margin-top:6px">One well-connected station for each. Tap any station on the map for others.</p>':
    '<p class="small muted" style="margin-top:6px">No new prefecture is reachable today from here.</p>';renderPlan()}
// ---------------------------------------------------------------- challenges: the board's cards, and the picked one spelled out
// where on the map can a challenge be done: highlight its stations, and list the soonest-reachable ones in a chosen prefecture
const QST={};
// an Apprentice challenge (taken from the other team, no longer on the board) can be attempted at any station in a
// prefecture you have not unlocked (by the end of your drafted plan), like the planner and the referee allow
function apprOnly(cid){const me=ME();return !!(me&&S.pub&&me.apprentice.includes(cid)&&!S.pub.board.includes(cid))}
function curU(){const me=ME();return S.proj&&S.proj.end?S.proj.end.U:new Set(me?me.unlocked:[])}
function qStations(cid){if(apprOnly(cid)){const U=curU();const out=[];for(let s=0;s<NS;s++)if(!U.has(spref(s)))out.push(s);return out}
  const k=cid+(liveOn()?'*':'');if(QST[k])return QST[k];const out=[];if(CH[cid].where.kind!=='ferry')for(let s=0;s<NS;s++)if(optionsAt(cid,s).length)out.push(s);return QST[k]=out}
function boardIds(){const me=ME();return S.pub.board.concat(me?me.apprentice.filter(c=>!S.pub.board.includes(c)):[])}
function boardOrder(E,deep){const ids=boardIds(),st={},rank={ok:0,near:1,mute:2,no:3};ids.forEach(c=>{st[c]=chalState(c,E,deep)});
  return {st,ids:ids.map((c,i)=>[c,i]).sort((a,b)=>rank[st[a[0]].k]-rank[st[b[0]].k]||a[1]-b[1]).map(x=>x[0])}}
function plannedChals(){return new Set(S.plan.filter(s=>s.op==='chal').map(s=>s.c))}
function chalHtml(){const E=S.proj.end,here=spref(E.at),un=E.U.has(here);const {st,ids}=boardOrder(E,true);const sel=ids.includes(S.selC)?S.selC:ids[0];const pl=plannedChals();
  return toolHead('Challenges',un?'They count only in a new prefecture':'From '+atTxt(E),isWide()?'<span class="ctx">'+(S.pub.deck_left||0)+' more in the deck</span>':'')+
    strip('chal',ids.map(c=>chalFace(c,{attrs:'data-selc="'+c+'" aria-pressed="'+(c===sel)+'"',on:c===sel,st:st[c],mark:pl.has(c)?'<span class="mark plan">In plan</span>':''})))+
    (sel?chalDetail(sel,E,st[sel]):'')}
function chalDetail(cid,E,st){const c=CH[cid],set=apprOnly(cid)?new Set(RAILP.filter(p=>!E.U.has(p))):prefsFor(cid);
  return '<div class="cdet ink-'+inkOf(c)+'" id="chalDet"><h3>'+esc(c.name)+'</h3><p class="dtext">'+esc(c.text)+'</p>'+chalDo(cid,E,st)+
    '<div class="facts"><div class="stack"><dl>'+chalFacts(cid).map(([k,v])=>'<dt>'+k+'</dt><dd>'+v+'</dd>').join('')+'</dl>'+whereTools(cid,E)+'</div>'+miniMap(set,'Prefectures where it can be done')+'</div>'+(+S.whereP[cid]&&set.has(+S.whereP[cid])?whereList(cid,+S.whereP[cid]):'')+'</div>'}
// how to attempt it where the plan leaves you, or how to get to where you can
function chalDo(cid,E,st){const c=CH[cid],me=ME(),here=spref(E.at),P=esc(pn(here));const appr=me.apprentice.includes(cid),onB=S.pub.board.includes(cid);const p=(t,k)=>'<p class="'+(k||'')+'">'+t+'</p>';
  if(me.forbidden.includes(cid)&&!appr)return p('Blocked for you.','err');
  if(me.once.includes(cid))return p('Your one attempt is used.','err');
  if(E.U.has(here))return '';
  const x=multX(E.mu||[],here),pay=x>1&&c.reward?p('Your reward cards make it <b>'+x+'x</b> here: draw '+c.reward*x+', keep '+x+'.'):'';
  return pay+luckTxt(E,p)+chalDo1(cid,E,st)}
function chalDo1(cid,E,st){const c=CH[cid],me=ME(),here=spref(E.at),P=esc(pn(here));const appr=me.apprentice.includes(cid),onB=S.pub.board.includes(cid);const p=(t,k)=>'<p class="'+(k||'')+'">'+t+'</p>';
  if(c.needs_card&&!E.hand.length)return p('You need a card in your hand to eat.','muted');
  let opts=optionsAt(cid,E.at);if(appr&&!onB)opts=[[-1,30,10,0.5,'apprentice']];
  const used=c.retry==='new_station'&&(me.tried[cid]||[]).includes(E.at);
  if(!opts.length||used){const ss=used?null:sitesInPref(cid,here);
    if(c.where.kind==='ferry')return p(prefsFor(cid).has(here)?'Only by arriving in '+P+' on a ferry ride of an hour or more.':'Not possible in '+P+': no ferry of an hour or more arrives here.',prefsFor(cid).has(here)?'':'err');
    if(!prefsFor(cid).has(here))return p('Not possible anywhere in '+P+'.','err');
    const nd=nearestDoable(cid,E,reachFrom(E),used?E.at:-1);const btn=s=>'<button class="btn" data-dest="'+s+'">'+esc(sn(s))+'</button>';
    return p((used?'Already tried from '+esc(sn(E.at))+'; it needs another station. ':'Not from '+esc(sn(E.at))+'. ')+(nd?'The nearest place in '+P+' is '+esc(sn(nd[0]))+', '+esc(fmtS(nd[1],S.V.t))+' at the earliest.':'It is possible elsewhere in '+P+', but nowhere you can reach today.'))+
      (nd?'<div class="do"><button class="btn add" data-dest="'+nd[0]+'">Find trains to '+esc(sn(nd[0]))+'</button>'+(ss&&ss.length>1?'<span class="small muted">or from</span> '+ss.filter(s=>s!==nd[0]).slice(0,5).map(btn).join(' '):'')+'</div>':ss&&ss.length?'<div class="do">'+ss.slice(0,6).map(btn).join(' ')+'</div>':'')}
  if(lvPar(cid,opts[0][0]))return lvDo(cid,E,opts);
  const hi=bounds(E.t)[1];
  return eatHtml(cid,E)+
    opts.map(o=>{const ex=expectMins(cid,o,E.at),key=cid+'|'+o[0],u=S.chalUntil[key]||hm(hi);const e=E.unc?null:chalTimeCheck(cid,o,E.at,E.t,Math.min(toAbs(u,E.t),hi));
      const sp=c.retry==='sunset'?'sunset '+hm(dayOf(E.t)*DAY+sunset(ST[E.at][2],ST[E.at][3],dayOf(E.t))):c.retry==='game'?(()=>{const g=gameTime(o[0],dayOf(E.t));return g===null?'no game today':'game at '+hm(g)})():
        c.retry==='office'?(()=>{const x=c.where.sites[o[0]];const w=officeWin(cid,o[0],dayOf(E.t));return 'office '+hm(x[5])+'–'+hm(x[6])+' '+DAYS_TXT[x[7]]+(w?'':' (closed today)')})():'';
      return '<div class="opt"><p><b>'+esc(o[4]==='here'?'From this station':o[4]==='nearby'?'Nearby':o[4]==='apprentice'?'From any station here':o[4])+'</b><span class="muted">: '+[o[1]?o[1]+' min each way':'right at the station',Math.round(o[3]*100)+'% a try',ex!=null?'about '+dur(ex)+' in all':'',sp].filter(Boolean).join(', ')+'</span></p>'+
        '<div class="do"><label>Give up by <input type="time" data-until="'+key+'" value="'+u+'"></label><button class="btn add" data-addc="'+cid+'|'+o[0]+'"'+(e?' disabled title="'+esc(e)+'"':'')+'>Add to plan</button>'+(e?'<span class="small err">'+esc(e)+'</span>':'')+'</div></div>'}).join('')}
// the same when attempts unfold (rules 25): the places near here, and whether you want to be asked on the way
function eatHtml(cid,E){return CH[cid].needs_card?'<div class="do"><label>Eat <select data-eat="'+cid+'">'+E.hand.map(x=>'<option value="'+x+'"'+(S.eat===x?' selected':'')+'>'+esc(cname(x))+'</option>').join('')+'</select></label></div>':''}
function lvDo(cid,E,opts){const auto=!!S.chalAuto[cid],u=S.chalUntil[cid+'|lv']||'',lim=lvUntil(cid,E);
  return eatHtml(cid,E)+'<div class="lvopts">'+opts.map(o=>{const ex=expectMins(cid,o,E.at,E.t),e=E.unc?null:chalTimeCheck(cid,o,E.at,E.t,lim),T=shutTill(cid,o,E.at,E.t),pr=lvPar(cid,o[0]);
      return '<div class="lvopt"><p><b>'+esc(o[4]==='here'?'From this station':o[4]==='nearby'?'Nearby':o[4])+'</b><span class="muted">'+[o[1]?o[1]+' min each way':'right at the station',ex!=null?'about '+dur(Math.max(5,Math.round(ex/5)*5))+' in all':'',
          T?'shut until '+hm(T):pr.k==='visit'&&o[0]<=-11?lvOdds(o[3])+' that it is open':''].filter(Boolean).join(', ')+'</span>'+(e?'<span class="err">'+esc(e)+'</span>':'')+'</p><button class="btn add" data-addc="'+cid+'|'+o[0]+'"'+(e?' disabled':'')+'>Add to plan</button></div>'}).join('')+'</div>'+
    '<div class="lvask"><label><input type="checkbox" data-lvauto="'+cid+'"'+(auto?' checked':'')+'> <span>Run until it’s done, don’t ask me</span></label><label><span>'+(auto?'Give up by':'Ask me by')+'</span> <input type="time" data-lvuntil="'+cid+'" value="'+u+'" aria-describedby="lvMsg"></label><p class="small err" id="lvMsg" role="status"></p></div>'}
// the end of an attempt as set there: a time only counts as an end together with “run until it’s done”
function lvUntil(cid,E){const hi=bounds(E.t)[1],u=S.chalUntil[cid+'|lv'];return S.chalAuto[cid]&&u?Math.min(toAbs(u,E.t),hi):hi}
function lvUntilErr(cid,E){const u=S.chalUntil[cid+'|lv'];return u?untilErr(cid,u,E.t,S.chalAuto[cid]?'Give up by':'Ask me by'):null}
const abc=(a,b)=>pn(a).localeCompare(pn(b),'en',{sensitivity:'base'});
function chalFacts(cid){const c=CH[cid],wh=c.where,out=[];const many=(head,list)=>'<details><summary>'+head+'</summary><span class="small">'+list+'</span></details>';
  if(apprOnly(cid))out.push(['Where','Your Apprentice challenge: at any station in a prefecture you have not unlocked, about 30 min each way plus the attempt. Its usual places don’t apply.']);
  else if(c.slot==='any'){const x=expectMins(cid,[-1,wh.access||0,c.attempt,c.p],0);out.push(['Where','Any station in any prefecture'+(x!=null?', about '+dur(Math.round(x))+' on average':'')])}
  else if(lvPlace(cid))out.push(['Where','Near a'+(/^[aeiou]/i.test(lvPlace(cid))?'n ':' ')+lvPlace(cid)+', '+(n=>n>=RAILP.length?'in every prefecture':'in '+n+' prefectures')(prefsFor(cid).size)+' but not at every station']);
  else if(wh.kind==='sites'){const pl=[...new Set(wh.sites.map(x=>x[0]+'|'+x[4]))].length,st=new Set(wh.sites.map(x=>x[3])).size;const also=wh.also?'. Also '+({rural:'rural stations',urban:'big cities'}[wh.also.kind]||wh.also.kind)+(wh.also.prefs&&wh.also.prefs.length===1?' in '+pn(wh.also.prefs[0]):''):'';
    if(c.retry==='office')out.push(['Where',pl+' dams hand out cards, reached from '+st+' stations']);
    else{const list=wh.sites.map(x=>esc(x[0])+' ('+esc(sn(x[3]))+')').join('; ')+also;out.push(['Where',wh.sites.length>3?many(pl+' places'+(wh.also?', or nearby':''),list):list])}}
  else if(wh.kind==='ferry')out.push(['Where','Where a ferry ride of an hour or more ends']);
  else{const ps=prefsFor(cid);const miss=RAILP.filter(q=>!ps.has(q)).sort(abc).map(pn);const w={any:'Any station',urban:'Towns and cities',rural:'Rural stations',coastal:'Coastal stations',sk:'Shinkansen stations'}[wh.kind];
    out.push(['Where',w+(ps.size>=RAILP.length?', in every prefecture':miss.length<=6?', except in '+esc(miss.join(', ')):ps.size<=6?' in '+esc([...ps].sort(abc).map(pn).join(', ')):many('in '+ps.size+' prefectures',esc([...ps].sort(abc).map(pn).join(', '))))])}
  out.push(liveOn()&&LV[cid]?['Attempt',lvHow(cid)]:['Retry',esc(cap1(retryText(c)))]);if(c.water)out.push(['Kind','Water challenge']);
  if(c.source)out.push(['Origin',/^adapted/.test(c.source)?'Adapted from an earlier Jet Lag season':'Made up for this game']);
  return out}
function whereTools(cid,E){const ap=apprOnly(cid);const set=ap?new Set(RAILP.filter(q=>!E.U.has(q))):prefsFor(cid);
  if(!set.size||(!ap&&CH[cid].where.kind==='ferry'))return '';const every=!ap&&qStations(cid).length>=NS*0.9;const wp=+(S.whereP[cid]||0);
  return '<div class="do">'+(every?'':'<button class="btn'+(S.showC===cid?' on':'')+'" data-showc="'+cid+'">'+(S.showC===cid?'Hide on the map':'Show on the map')+'</button>')+
    '<select data-wherep="'+cid+'" aria-label="Where in a prefecture"><option value="">Where in…</option>'+[...set].sort(abc).map(q=>'<option value="'+q+'"'+(wp===q?' selected':'')+'>'+esc(pn(q))+'</option>').join('')+'</select></div>'}
function whereList(cid,p){const st=qStations(cid).filter(s=>spref(s)===p);const E=S.proj&&S.proj.end;const res=E?reachFrom(E):null;const me=ME();
  const U=E?E.U:new Set(me?me.unlocked:[]);const arr=s=>res?res.best[s]:Infinity;
  st.sort((a,b)=>{const ra=arr(a),rb=arr(b);if(ra!==rb)return ra<rb?-1:1;return IMP[b]-IMP[a]});const top=st.slice(0,6);
  const off=CH[cid].retry==='office';const offTxt=s=>{const ii=siteIdx(cid).get(s)||[];return ii.length?'<div class="small muted">'+ii.map(i=>{const x=CH[cid].where.sites[i];return esc(x[0])+', '+x[2]+' min each way, '+hm(x[5])+'–'+hm(x[6])+' '+DAYS_TXT[x[7]]}).join('<br>')+'</div>':''};
  return '<div><p class="small">'+(U.has(p)?'<span class="err">You have unlocked '+esc(pn(p))+', so it would not count there.</span> ':'')+st.length+' station'+(st.length===1?'':'s')+' in '+esc(pn(p))+(st.length>top.length?', all marked on the map. The '+top.length+' you can reach soonest:':':')+'</p>'+
    '<div class="tscroll"><table class="t"><tr><th>Station</th><th>Arrive today</th><th></th></tr>'+top.map(s=>'<tr><td class="wrap">'+esc(sn(s))+(off?offTxt(s):'')+'</td><td class="mono">'+(arr(s)<Infinity?esc(fmtS(arr(s),S.V.t)):'<span class="muted">not today</span>')+'</td><td>'+(E?'<button class="btn sm" data-dest="'+s+'">Trains</button>':'')+'</td></tr>').join('')+'</table></div></div>'}
function fitStations(list){if(!list.length)return;let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
  for(const s of list){const x=SX(s),y=SY(s);x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)}
  const r=$('mapSvg').getBoundingClientRect();const asp=r.width&&r.height?r.width/r.height:1.2;setView({cx:(x0+x1)/2,cy:(y0+y1)/2,w:Math.max(90,(x1-x0)*1.3,(y1-y0)*1.3*asp)})}
function toAbs(hhmm,ref){const [h,m]=String(hhmm).split(':').map(Number);return dayOf(ref)*DAY+h*60+m}
function untilErr(cid,v,ref,lab){if(!v)return null;lab=(lab||'Give up by')+' ';const [h,m]=String(v).split(':').map(Number);if(isNaN(h)||isNaN(m))return null;const mins=h*60+m;if(CH[cid]&&CH[cid].retry!=='sunset'&&mins>C.T_END){const alt=mins-720;return lab+v+' is after 20:00, when challenges stop for the night.'+(alt>ref%DAY?' Did you mean '+hm(alt)+'?':'')}if(dayOf(ref)*DAY+mins<=ref)return lab+v+' is not after '+hm(ref)+', when this step starts.';return null}
function untilShow(inp){const key=inp.dataset.until;const btn=[...document.querySelectorAll('[data-addc]')].find(x=>x.dataset.addc===key);if(!btn)return;if(btn.dataset.dis0===undefined)btn.dataset.dis0=btn.disabled?'1':'';let sp=btn.parentNode.querySelector('.untilErr');const e=S.proj&&S.proj.end?untilErr(key.split('|')[0],inp.value,S.proj.end.t):null;if(e){if(!sp){sp=document.createElement('span');sp.className='small err untilErr';btn.after(sp)}sp.textContent=e;btn.disabled=true}else{if(sp)sp.remove();btn.disabled=!!btn.dataset.dis0}}
function bindChal(){const el=$('addBody'),all=(q,f)=>el.querySelectorAll(q).forEach(f);
  all('[data-selc]',b=>b.onclick=()=>{S.selC=b.dataset.selc;S.stripFor='chal|'+S.selC+'|'+S.selH;if(S.showC&&S.showC!==S.selC)S.showC=S.selC;renderTool();drawDynamic();nearView($('chalDet'))});
  all('[data-showc]',b=>b.onclick=()=>{const c=b.dataset.showc;S.selC=c;S.showC=S.showC===c?null:c;
    if(S.showC&&!qStations(c).some(s=>SX(s)>VIEW.x&&SX(s)<VIEW.x+VIEW.w&&SY(s)>VIEW.y&&SY(s)<VIEW.y+VIEW.h))fitAll();   // none in view: the whole country
    renderTool();drawDynamic()});
  all('[data-wherep]',b=>b.onchange=()=>{const c=b.dataset.wherep;S.selC=c;S.whereP[c]=b.value;if(b.value){S.showC=c;fitStations(qStations(c).filter(s=>spref(s)===+b.value))}renderTool();drawDynamic()});
  all('[data-until]',b=>{b.onchange=b.oninput=()=>{if(b.value)S.chalUntil[b.dataset.until]=b.value;untilShow(b)};untilShow(b)});
  all('[data-eat]',b=>b.onchange=()=>{S.eat=b.value});
  all('[data-lvauto]',b=>b.onchange=()=>{S.chalAuto[b.dataset.lvauto]=b.checked;renderTool();refocus('[data-lvauto="'+b.dataset.lvauto+'"]')});
  all('[data-lvuntil]',b=>{const c=b.dataset.lvuntil,show=()=>{const e=lvUntilErr(c,S.proj.end);$('lvMsg').textContent=e||'';all('[data-addc]',x=>{if(x.dataset.dis0===undefined)x.dataset.dis0=x.disabled?'1':'';x.disabled=!!e||!!x.dataset.dis0})};
    b.oninput=()=>{S.chalUntil[c+'|lv']=b.value;show()};b.onchange=()=>{S.chalUntil[c+'|lv']=b.value;if(document.activeElement===b)show();else renderTool()};if(b.value)show()});
  all('[data-dest]',b=>b.onclick=()=>goTo(+b.dataset.dest));
  all('[data-addc]',b=>b.onclick=()=>{const [cid,site]=b.dataset.addc.split('|');const E=S.proj.end;const key=cid+'|'+site;
    if(lvPar(cid,+site)){if(lvUntilErr(cid,E))return;const u=S.chalUntil[key.split('|')[0]+'|lv'],hi=bounds(E.t)[1];addChal(E,Object.assign({op:'chal',c:cid,site:+site,until:u?Math.min(toAbs(u,E.t),hi):hi},S.chalAuto[cid]?{auto:true}:{}));return}
    const inp=[...el.querySelectorAll('[data-until]')].find(x=>x.dataset.until===key);if(inp&&inp.value)S.chalUntil[key]=inp.value;
    if(untilErr(cid,S.chalUntil[key],E.t)){if(inp)untilShow(inp);return}
    const u=Math.min(toAbs(S.chalUntil[key]||hm(bounds(E.t)[1]),E.t),bounds(E.t)[1]);addChal(E,{op:'chal',c:cid,site:+site,until:u})})}
function addChal(E,st){if(CH[st.c].needs_card){const h=E.hand;if(h.length)st.eat=h.includes(S.eat)?S.eat:h[0]}
  const tri=E.hand.find(c=>ctype(c).id==='triple');if(tri&&PF[spref(E.at)][4]==='e'&&multX(E.mu||[],spref(E.at))===1)S.plan.push({op:'play',card:tri});
  if(nightFirst(E))S.plan.push({op:'wait',until:dayOf(E.t)*DAY+C.T_START});
  S.plan.push(st);renderPlan()}
// You arrived just before 20:00 and the transfer here ends after it: the planner’s clock is at the next morning already, but the referee
// would start an attempt at once, find it too late for today and end the plan. So the night goes into the plan first (28 Dec 2026).
function nightFirst(E){const V=S.V;return V.need==='plan'&&V.t%DAY<C.T_END&&dayOf(E.t)>dayOf(V.t)&&S.plan.every(s=>s.op==='play')}
// bring the picked card's details up into view if they are hidden below
function nearView(el){if(!el||isWide())return;const r=el.getBoundingClientRect(),lim=window.innerHeight-(document.documentElement.classList.contains('trayon')?64:0)-66,top=stickBottom()+8;
  if(r.bottom>lim)window.scrollBy({top:Math.min(r.bottom-lim,r.top-top-70),behavior:window.matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})}
// ---------------------------------------------------------------- your hand: the power-up cards, and the picked one with its choices
function planCards(){const out=[];for(const st of S.plan){if(st.op==='play'&&st.card)out.push(st.card);else if(st.op==='ride')out.push(...unlockList(st));if(st.op==='chal'&&st.eat)out.push(st.eat)}return out}
// Lucky Charms and Butterfingers on the next attempt, as the plan leaves them
function luckTxt(E,p){const n=E.lu||0,b=E.bu===false?0:effectsOn('jeff','butter').length;if(!n&&!b)return '';const x=E.bu===false?1+.5*n:luckX(n);
  return p([n?(n>1&&luckStack()?n+' Lucky Charms':'Lucky Charm'):'',b?(b>1?b+' Curses of Butterfingers':'Curse of Butterfingers'):''].filter(Boolean).join(' and ')+': each try of your next attempt has <b>'+(x===1?'just':timesTxt(x))+'</b> the usual chance'+(x>1?' (at most 95%)':'')+'.','small')}
function multTxt(L){return [['o',c=>!!ctype(c).mult],['e',c=>!ctype(c).mult]].map(([v,f])=>{const g=L.filter(f);if(!g.length)return '';const x=g.reduce((a,c)=>a+(ctype(c).mult||3)-1,1);
  return '<p class="small" style="margin-top:4px"><span class="tag">'+esc(cname(g[0]))+(g.length>1?', '+g.length+' cards':'')+'</span> Your next challenge in a prefecture ending in '+v.toUpperCase()+' pays '+x+'x.</p>'}).join('')}
function cardsHtml(){const E=S.proj.end,bot=BOT();const used=planCards().filter(c=>!E.hand.includes(c));const ids=E.hand.concat(used);const sel=ids.includes(S.selH)?S.selH:ids[0];
  const pass=E.pass?'<p class="small" style="margin-top:4px"><span class="tag sk">Shinkansen pass</span> '+(passMins(E.pass)?passMins(E.pass)+' minutes':esc(CT[E.pass.type].name.replace('Shinkansen: ','')))+(E.pass.t0!=null?', in use since '+esc(hm(E.pass.t0)):', ready. It starts when you board')+'.</p>':'';
  const mult=multTxt(E.mu||[])+luckTxt(E,t=>'<p class="small" style="margin-top:4px">'+t+'</p>');
  return toolHead('Hand','At '+atTxt(E),'<span class="ctx">'+E.hand.length+' of '+C.HAND_MAX+'</span>')+pass+mult+
    (ids.length?strip('hand',ids.map(c=>{const u=!E.hand.includes(c);return puFace(c,{attrs:'data-selh="'+c+'" aria-pressed="'+(c===sel)+'"',on:c===sel,cls:u?'used':'',st:u?{k:'mute',t:'In your plan'}:cardState(c,E),mark:u?'<span class="mark plan">In plan</span>':''})}))+handDetail(sel,E,!E.hand.includes(sel)):
      '<p class="cards-none">No cards yet. Complete challenges to draw some.</p>')+
    (SECRET()||!bot?'':'<details style="margin-top:12px"><summary>The bot’s hand ('+(bot.hand||[]).length+')</summary><p class="small" style="margin-top:4px">'+((bot.hand||[]).map(c=>esc(cname(c))).join(', ')||'Empty')+'</p></details>')}
function handDetail(c,E,used){const ty=ctype(c),P=S.cardParams[c]||{},bot=BOT();let extra='';const p=(t,k)=>'<p class="'+(k||'')+'">'+t+'</p>';
  const head='<div class="cdet" id="handDet"><h3>'+esc(ty.name)+'</h3><p class="dtext">'+esc(ty.text)+'</p>';
  if(used)return head+p('Already in your plan.','muted')+'</div>';
  if(ty.needs)extra='<select data-cpref="'+c+'" aria-label="Prefecture"><option value="">Which prefecture?</option>'+PREFS.slice().sort(abc).map(q=>'<option value="'+q+'"'+(+P.pref===q?' selected':'')+'>'+esc(pn(q))+'</option>').join('')+'</select>';
  if(ty.id==='burglar'&&!SECRET())extra='<select data-csteal="'+c+'" aria-label="Card to steal"><option value="">Steal which card?</option>'+bot.hand.map(x=>'<option value="'+x+'"'+(P.steal===x?' selected':'')+'>'+esc(cname(x))+'</option>').join('')+'</select>';
  if(ty.id==='golden'){const outs=[];for(const [rid,i] of AT_ST[E.at]){const r=RT[rid];if(i>=r[2].length-1)continue;const tl=TRd(r,dayOf(E.t));for(let k=0;k<tl.length;k++){const dep=dayOf(E.t)*DAY+tl[k]+r[4][i];if(dep>=E.t&&dep<=bounds(E.t)[1])outs.push([dep,rid,k])}}
    outs.sort((a,b)=>a[0]-b[0]);extra='<select data-ctrip="'+c+'" aria-label="Train"><option value="">Which train?</option>'+outs.slice(0,30).map(([dep,rid,k])=>'<option value="'+rid+','+k+','+dayOf(E.t)+'"'+(P.trip===rid+','+k+','+dayOf(E.t)?' selected':'')+'>'+hm(dep)+' '+esc(RT[rid][0])+' → '+esc(sn(RT[rid][2][RT[rid][2].length-1]))+'</option>').join('')+'</select>'}
  const e=cardErr(c,E),here=spref(E.at);const resp=ty.response||ty.id==='reverse';const set=cardPrefs(ty);const hints=[];
  if(ty.kind==='sk')hints.push(ty.frm&&!prefFits(ty.frm,here,E.OU)?'It only works if you board '+(ty.frm==='opp'?'where the bot has unlocked':'in one of the marked prefectures')+', not in '+esc(pn(here))+'.':'Travel plays it for you when a route needs it.');
  if(ty.kind==='unlock'&&S.pub&&S.pub.ride_unlock)hints.push('It can also be played on a train: in Travel, find trains to a station beyond a locked prefecture and pick a route that plays it.');
  if(e&&ty.kind==='unlock'&&ty.cond==='opp'&&waitOppOn()&&!E.U.has(here))hints.push('To play it once the bot unlocks '+esc(pn(here))+', first add “Wait for the bot” under Wait.');
  return head+(resp?p(esc(e),'muted'):'<div class="do">'+extra+'<button class="btn add" data-play="'+c+'"'+(e?' disabled':'')+'>Add to plan</button></div>'+(e?p(esc(e),extra&&!P.pref&&!P.steal&&!P.trip?'muted':'err'):''))+
    (hints.length||(set&&ty.kind!=='util')?'<div class="facts k-'+ty.kind+'"><div class="small muted">'+hints.join(' ')+'</div>'+(set?miniMap(set,'Prefectures it works in'):'')+'</div>':'')+'</div>'}
function bindCards(){const el=$('addBody'),set=(k,f)=>el.querySelectorAll('[data-'+k+']').forEach(b=>b.onchange=()=>{const c=b.dataset[k];(S.cardParams[c]=S.cardParams[c]||{})[f]=b.value;renderPlan()});
  set('cpref','pref');set('csteal','steal');set('ctrip','trip');
  el.querySelectorAll('[data-selh]').forEach(b=>b.onclick=()=>{S.selH=b.dataset.selh;S.stripFor='cards|'+S.selC+'|'+S.selH;renderTool();nearView($('handDet'))});
  el.querySelectorAll('[data-play]').forEach(b=>b.onclick=()=>{S.plan.push(cardParams(b.dataset.play));renderPlan()})}
// ---------------------------------------------------------------- wait
// the planner's clock (E.t) has already moved to the next morning when the plan, or the decision itself, reaches the night
// (e.g. arriving at 19:59 with a transfer that ends after 20:00): then "the next morning" is E.t itself, not the day after
function waitRolled(E){return E.t%DAY===C.T_START&&dayOf(E.t)>dayOf(S.V.t)}
function waitHtml(){const E=S.proj.end;const [lo,hi]=bounds(E.t);const rolled=waitRolled(E);
  const morn=rolled?E.t:(dayOf(E.t)+1)*DAY+C.T_START;const b=(t,n)=>'<button class="btn" data-w="'+t+'">'+n+'</button>';
  return toolHead('Wait','At '+atTxt(E))+(rolled?'<p class="small" style="margin-bottom:8px">Your plan already reaches the night: its next step would start at '+esc(fmtT(E.t))+'.</p>':'')+
    '<div class="row"><button class="btn add" data-w="'+morn+'">'+uico('bed')+' Stop for the night (until '+esc(fmtS(morn,S.V.t))+(isWe(dayOf(morn))?', '+esc(weName(dayOf(morn))):'')+')</button></div>'+
    '<div class="row" style="margin-top:10px">'+b(E.t+30,'30 min')+b(E.t+60,'1 hour')+b(E.t+120,'2 hours')+(E.t<hi&&!rolled?b(hi,'Until 20:00'):'')+'</div>'+
    '<div class="row" style="margin-top:10px"><label>Until <input type="time" id="waitT"></label><button class="btn" id="waitAdd">Add to plan</button></div><div class="small" id="waitMsg" role="status" style="margin-top:4px"></div>'+
    (lateMorning(E)&&!S.plan.length&&overranTo(E.t)?'<p class="small muted" style="margin-top:4px">Your day starts at '+esc(hm(E.t))+': you arrived after 20:00, and the overrun comes off this morning.</p>':'')+
    waitOppHtml(E,hi)+
    '<p class="small muted" style="margin-top:10px">A plan that ends with nothing to do hands the turn back to you.</p>'}
// rule wait_opp: wait until the bot unlocks the prefecture your plan ends in (useful before “Unlock: your opponent’s prefecture”)
function waitOppHtml(E,hi){if(!waitOppOn())return '';const q=spref(E.at);const bot=BOT();if(!bot||E.U.has(q)||bot.unlocked.includes(q))return '';
  const w=bot.where||{};const busy=w.mode!=='ride'&&spref(bot.at)===q?'The bot is here too, at '+esc(sn(bot.at))+'. ':'';
  const dflt=E.t<hi?hi:(dayOf(E.t)+1)*DAY+C.T_END;
  return '<div class="note calm" style="margin-top:12px"><h3>Wait for the bot to unlock '+esc(pn(q))+'</h3><p class="small" style="margin:4px 0 8px">'+busy+
    'Ends the moment the bot unlocks '+esc(pn(q))+', or at your time limit. Then your next step runs, for example Unlock: your opponents’ prefecture.</p>'+
    '<div class="row"><label>At most until <input type="time" id="waitOppT" value="'+esc(hm(dflt))+'"></label><button class="btn" id="waitOppAdd" data-q="'+q+'">Add to plan</button></div></div>'}
function bindWait(){$('addBody').querySelectorAll('[data-w]').forEach(b=>b.onclick=()=>{S.plan.push({op:'wait',until:+b.dataset.w});renderPlan()});
  const wo=$('waitOppAdd');if(wo)wo.onclick=()=>{const v=$('waitOppT').value;if(!v)return;const E=S.proj.end;let u=toAbs(v,E.t);if(u<=E.t&&lateMorning(E)&&u>=dayOf(E.t)*DAY+C.T_START){$('waitMsg').textContent='Your plan’s next step starts at '+hm(E.t)+', so the wait cannot end at '+v+' this morning. Nothing was added.';return}if(u<=E.t)u+=DAY;S.plan.push({op:'wait',until:u,opp:+wo.dataset.q});renderPlan()};
  const a=$('waitAdd');if(a)a.onclick=()=>{const v=$('waitT').value;if(!v)return;const E=S.proj.end;let u=toAbs(v,E.t);
    if(u<E.t&&lateMorning(E)&&u>=dayOf(E.t)*DAY+C.T_START){$('waitMsg').textContent='Your plan’s next step starts at '+hm(E.t)+', so you cannot wait until '+v+' this morning. Nothing was added. (For tomorrow, use the next-morning button and a wait after it.)';return}
    const t0=(!S.plan.length&&S.V.need==='plan')?Math.min(E.t,Math.max(S.V.t,wakeT(S.V))):E.t;
    if(u<t0||(u===t0&&!waitRolled(E)))u+=DAY;S.plan.push({op:'wait',until:u});renderPlan();
    if(u<E.t){const m=$('waitMsg');if(m)m.textContent='Added. You can wait until '+v+', but the transfer here means you cannot board a train before '+hm(E.t)+'.'}}}
// the plan's next step starts on a late morning (after an overrun): a typed time between 08:00 and then means this morning, not tomorrow
// Jeff's last ride arrived after 20:00 the evening before t, so his day starts late by the overrun
function overranTo(t){const tr=((S.pub&&S.pub.teams&&S.pub.teams.jeff)||{}).trail||[];const e=tr[tr.length-1];return !!e&&e[0]%DAY>C.T_END&&dayOf(e[0])+1===dayOf(t)&&t%DAY===C.T_START+(e[0]%DAY-C.T_END)}
function lateMorning(E){const m=E.t%DAY;return m>C.T_START&&m<=C.T_START+C.LEEWAY}
