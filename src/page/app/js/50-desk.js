// ---------------------------------------------------------------- render: the departure board (clock, you, the bot)
function initials(){const n=(profCur().p.name||'J').trim();const a=(n.charAt(0)||'J').toUpperCase();return {you:a,bot:a==='C'?'B':'C'}}
function renderHeader(){const p=S.pub,V=S.V,me=ME(),bot=BOT(),st=$('stats');
  $('raceId').textContent=p?'Race '+p.race+(p.level&&LEVELNAME[p.level]?', '+LEVELNAME[p.level]+' bot':''):'';
  if(!me){st.innerHTML='<span class="wide1">'+esc(p&&p.phase==='setup'?'Pick the bot you want to race.':APP.ready?'No race open.':'Loading the referee…')+'</span>';measure();return}
  // finished race: the clock shows the finish time, not Jeff's last decision (j8 close-out)
  const fin=p.phase==='finished',t=S.lp?S.lp.t:fin&&p.result&&p.result.t!=null?p.result.t:V?V.t:p.now,d=dayOf(t),I=initials();
  const spot=(x,own)=>{const w=x.where||{},q=spref(x.at),un=x.unlocked.includes(q),lk=sn(x.at)===pn(q)&&own?(un?'unlocked':'locked'):sn(x.at)===pn(q)?'':pn(q);
    if(x.finished!=null)return ['Finished','day '+(dayOf(x.finished)+1)+' at '+hm(x.finished)];
    if(w.mode==='ride')return ['→ '+sn(w.to),'arrives '+hm(w.arr),'',true];
    if(own&&w.mode==='chal')return [sn(x.at),'on “'+CH[w.c].name+'”'];
    if(w.mode==='done')return [sn(x.at),'finished'];
    return [sn(x.at),lk,own?(un?'unlock':'lock'):'']};
  const row=(cls,l,x,own,extra)=>{const [a,b,k,fix]=spot(x,own);return '<div class="bteam '+cls+'"><span class="who" aria-hidden="true">'+esc(l)+'</span><span class="at'+(fix?' ride':'')+'" title="'+esc(a+(b?', '+b:'')+(k&&b.indexOf('locked')<0?(k==='lock'?', locked':', unlocked'):''))+'"><b>'+esc(a)+'</b><span'+(fix?' class="fix"':'')+'>'+(k?'<span class="lk '+k+'" role="img" aria-label="'+(k==='lock'?'Locked':'Unlocked')+'">'+uico(k)+'</span>':'')+(fix?esc(b).replace('arrives ','<span class="w">arrives </span>'):esc(b))+'</span></span><span class="n" title="Prefectures unlocked">'+(extra||'')+'<b>'+x.unlocked.length+'</b>/47</span></div>'};
  const ps=me.pass?'<span class="bpass" title="Your Shinkansen pass: '+esc(me.pass.mins!=null?me.pass.mins+' minutes':CT[me.pass.type].name.replace('Shinkansen: ',''))+(me.pass.t0!=null?', in use':', ready')+'">'+uico('sk')+(passMins(me.pass)?passMins(me.pass)+' min':'pass')+'</span>':'';
  st.innerHTML='<div class="bclock'+(isWe(d)?' we':'')+'"><b>'+hm(t)+'</b><span>'+esc(dayLabel(d))+'</span></div><div class="bteams">'+row('you',I.you,me,true,ps)+row('bot',I.bot,bot,false,'')+'</div>';measure()}

// ---------------------------------------------------------------- render: decision desk
// the planner is on, unless an attempt is playing back or waits for your choice
function planOn(){return !!(S.V&&S.key&&S.pub&&S.pub.phase==='running'&&!S.lp&&S.V.need!=='live'&&ME())}
function renderDecide(){saveDraft();if(planOn()){if(planTouched())renderHeader();project()}renderDecideInner();if(planOn())renderPlan0(true);else{$('planPanel').hidden=true;renderTool();renderTray()}}
function planLive(){return !!(myTurn()&&S.V&&S.V.need==='plan'&&(!ordersSent()||S.editSent))}
// the station photo beside the decision; tap it for the full picture
function headHtml(title,sub,noPh){const me=ME(),P=me&&S.V&&!noPh?photoOf(me.at):null;const ph=hasPh(P)?'<button class="dphoto" id="decPhoto" aria-label="Photo of '+esc(sn(me.at))+' station"><img src="'+esc(P.u||'')+'" alt="" onerror="this.parentNode.hidden=true"><span>'+esc(sn(me.at))+'</span></button>':'';
  return '<div class="dhead'+(ph?'':' nop')+'">'+ph+'<div><h2>'+title+'</h2>'+(sub?'<p>'+sub+'</p>':'')+(S.V&&S.pub&&S.pub.phase==='running'?weTag(S.V.t):'')+'</div></div>'}
// the weekend timetable applies today, or will tomorrow
function weTag(t){if(!HAS_WE)return '';const d=dayOf(t),tip='Some trains run only on weekdays, others only at weekends. Find trains and the route planner already use it.';
  if(isWe(d))return '<p class="wkl"><span class="wk" title="'+tip+'">'+esc(weName(d))+': weekend timetable</span></p>';
  if(isWe(d+1)&&t%DAY>=16*60)return '<p class="wkl"><span class="wk" title="'+tip+'">Tomorrow is a '+esc(weName(d+1))+': weekend timetable</span></p>';return ''}
function reasonTxt(V){const r=V.reason||'';if(r==='Plan complete')return V.log&&V.log.length?'Your plan is done. What next?':'';if(r==='Your move')return '';return r.replace(/\.$/,'')+'.'}
function errsHtml(V){return ((V.errors||[]).length?'<div class="note bad" style="margin-top:10px"><b>The referee rejected your last orders:</b><br>'+V.errors.map(esc).join('<br>')+'</div>':'')+((V.warnings||[]).length?'<div class="note" style="margin-top:10px">'+V.warnings.map(esc).join('<br>')+'</div>':'')}
function renderDecideInner(){const el=$('decide');const p=S.pub,V=S.V;const put=h=>{setHtml(el,h);const b=$('decPhoto');if(b)b.onclick=()=>openPhoto(ME().at,V&&V.t);watchSend('dec',$('sendVote')||$('sendPick')||$('sendResp'))};
  if(S.decErr&&!V){put('<h2>Your race key</h2><div class="note bad" style="margin-top:8px">'+esc(S.decErr)+'</div>');return}
  if(!p){put(appNoRaceHtml());bindAppNoRace();return}
  if(p.phase==='setup'){put(renderJoin());bindJoin();return}
  if(!S.key){put('<h2>Restore your key</h2><p style="margin-top:4px">Your private view is sealed with the key from when you joined. Paste your recovery code under Recovery code below.</p>');return}
  if(!V){put('<h2>Waiting for your view…</h2>'+(S.decErr?'<div class="note bad">'+esc(S.decErr)+'</div>':''));return}
  if(S.lp){put(S.lp.A?lvHtml(S.lp.A,S.lp.t,'run'):tvHtml());lvBind();return}
  if(p.phase==='finished'){put(finHtml());bindFin();return}
  if(V.need==='live'&&V.live&&myTurn()){put(lvHtml(V.live,V.t,lvWaiting()?'sent':'ask')+(lvWaiting()?'':errsHtml(V)+(S.sentNote?'<div class="note" style="margin-top:10px">'+esc(S.sentNote)+'</div>':'')));lvBind();return}
  if(!myTurn()){put(headHtml('The referee is working',ordersSent()?'Running your orders.':'Waiting for the next decision.')+renderPlanSummary());return}
  if(ordersSent()&&!S.editSent){const what=({plan:'plan',vote:'vote',pick:'card choice',respond:'response'})[V.need]||'orders';
    put(headHtml('Sent','Your '+what+' is sealed (#'+S.ordersDoc.seq+') and the referee is running it.')+(sentSummary()?'<p class="small" style="margin-top:10px">'+esc(sentSummary())+'</p>':'')+
      '<div class="act"><button class="btn" id="editSent">Change it</button><span class="small muted">Sending again replaces it, as long as the referee has not run it yet.</span></div>');
    $('editSent').onclick=()=>{S.editSent=true;S.sentNote=null;renderAll()};return}
  const lead=lvLead(),tail=errsHtml(V)+(S.sentNote?'<div class="note" style="margin-top:10px">'+esc(S.sentNote)+'</div>':'');
  if(V.need==='vote'){const n=Math.min(C.VOTES,p.board.length);put(lead+headHtml('Morning vote','Stamp out '+n+'. A challenge goes if the bot votes for it too.',true)+tail+renderVote());bindVote();return}
  if(V.need==='pick'){const pk=V.pick||{drawn:[],n:1};const n=Math.min(pk.n,pk.drawn.length);put(lead+headHtml(pk.drawn.length===1?'You drew a card':n===1?'Keep one card':'Keep '+n+' cards',pk.why?esc(quoteTxt(cap1(pk.why)))+'.':'',true)+tail+renderPick());bindPick();return}
  if(V.need==='respond'){put(lead+headHtml(V.opts&&V.opts.kind==='curse'?(V.opts.curse&&V.opts.curse.reversed?'Your curse came back':'The bot cursed you'):'New challenge','You can answer now, or let it stand.',true)+tail+renderRespond());bindRespond();return}
  put(lead+headHtml('Your move',lead?'':esc(reasonTxt(V)))+tail+digestHtml(lead));const m=$('digMore');if(m)m.onclick=()=>{S.sideTab='news';renderSide();toView($('sidePanel'))}}
function renderPlanSummary(){const V=S.V;if(!V||!V.plan||!V.plan.length)return '';return '<details style="margin-top:10px"><summary>Your remaining plan ('+V.plan.length+' steps)</summary><ol class="small">'+V.plan.map(st=>'<li>'+esc(stepText(st))+'</li>').join('')+'</ol></details>'}

// what happened since your last move: your own log and the bot's public news. The point you left off is noted when you send.
function markSeen(){const V=S.V;if(!V)return;lsSet('jljn-seen-'+S.race,JSON.stringify({t:V.t,m:(V.log||[]).filter(e=>e.t===V.t).map(e=>e.msg),b:botNews().filter(e=>e.t>=V.t).map(e=>e.t+'|'+e.text)}))}
const botNews=()=>NEWS().filter(e=>e.pl==='claude');
function digest(){const V=S.V,lg=V.log||[],nw=botNews();let a=null;try{a=JSON.parse(lsGet('jljn-seen-'+S.race)||'null')}catch(e){}
  if(a&&!(a.t<=V.t))a=null;const mine=a?lg.filter(e=>e.t>a.t||(e.t===a.t&&!a.m.includes(e.msg))):lg.slice(-4);const t0=mine.length?mine[0].t:V.t-120;
  const bot=nw.filter(e=>(a?e.t>=a.t&&!(a.b||[]).includes(e.t+'|'+e.text):e.t>=t0)&&!(e.kind==='curse'&&mine.some(m=>m.k==='curse'&&m.t===e.t)));
  return mine.map((e,i)=>({t:e.t,o:i,txt:logTxt(e),k:e.k})).concat(bot.map(e=>({t:e.t,o:1e5+e.n,txt:e.text.replace(/^Claude bot /,'Bot ').replace(/ \(([^)]*)\)\.$/,', $1.'),k:'bot'}))).sort((x,y)=>y.t-x.t||y.o-x.o)}
const quoteTxt=s=>s.replace(/"([^"]*)"/g,'“$1”');
// tries and misses of your attempts in this race, kept as they are seen: the referee gives the full story of the latest one only
function tallies(){const A=S.V&&S.V.last,k='jljn-tr-'+S.race;let M={};try{M=JSON.parse(lsGet(k)||'{}')||{}}catch(e){}
  if(A&&CH[A.c]){const c=lvTally(A,A.end),id=A.end+'|'+CH[A.c].name;if(c&&c.n&&!M[id]){M[id]=lvTries(c);lsSet(k,JSON.stringify(M))}}return M}
const logName=txt=>(txt.match(/"([^"]*)"/)||[])[1];
// your own log line about a failure, with its misses: “(45 tries, 26 missed)”, also when the bot was first or the board changed
function logTxt(e){if(e.k!=='fail')return e.msg;const v=tallies()[e.t+'|'+logName(e.msg)];if(!v)return e.msg;
  return /\(\d+ (?:try|tries)\)/.test(e.msg)?e.msg.replace(/\(\d+ (?:try|tries)\)/,'('+v+')'):e.msg.replace(/your attempt stops\.$/,'your attempt stops ('+v+').')}
// the news tells that you failed, gave up or completed a challenge, not after how many tries: that is in your own log
function newsTries(e){if(e.pl!=='jeff'||e.kind!=='chal_fail'&&e.kind!=='chal_ok')return e.text;const q=logName(e.text),l=((S.V&&S.V.log)||[]).find(x=>x.t===e.t&&(x.k==='fail'||x.k==='ok')&&logName(x.msg)===q);if(!l)return e.text;
  const m=logTxt(l).match(/(?:\(|after )(\d+ (?:try|tries|train|trains)[^).]*)/);return m?e.text.replace(/\.$/,'')+' ('+m[1]+').':e.text}
function digestHtml(lead){const D=digest().filter(e=>!(lead&&(e.k==='ok'||e.k==='fail')&&e.t===S.lvDone.end));if(!D.length)return '';const n=isWide()?6:4;
  return '<div class="digest"><ul class="feed">'+D.slice(0,n).map(e=>'<li><span class="tm">'+esc(fmtS(e.t,S.V.t))+'</span><span class="'+(e.k==='fail'||e.k==='curse'||e.k==='break'?'err':e.k==='ok'?'ok':'')+'">'+(e.k==='bot'?'<i class="bdot"></i>':'')+esc(quoteTxt(e.txt))+'</span></li>').join('')+'</ul>'+
    (D.length>n?'<button class="lnk small" id="digMore">'+(D.length-n)+' more in News</button>':'')+'</div>'}

// ---------------------------------------------------------------- setting up and finishing
function renderJoin(){const p=S.pub;const lv=p.level==='choose'?LEVELS:LEVELS.filter(x=>x[0]===p.level);
  return '<h2>Race '+esc(p.race)+': pick the bot</h2><p class="muted" style="margin:4px 0 12px">Both teams start at Nishi-Ōyama, the southernmost station in Japan, at 08:00 on 20 May. First to Wakkanai with Hokkaido unlocked wins.</p>'+
    '<div class="stack">'+lv.map(([k,n,d])=>'<div class="item lvl"><div><h3>'+n+'</h3><p class="small muted">'+esc(d)+'</p></div><button class="btn add" data-join="'+k+'">Race</button></div>').join('')+'</div>'+
    (S.joinNote?'<div class="note" style="margin-top:10px">'+esc(S.joinNote)+'</div>':'')}
function bindJoin(){document.querySelectorAll('[data-join]').forEach(b=>b.onclick=()=>joinRace(b.dataset.join))}
function finHtml(){const p=S.pub,r=p.result||{},me=ME(),bot=BOT();const out=S.results.some(x=>x.race===p.race);
  return headHtml(r.winner==='tie'?'Shared win: same train to Wakkanai':r.winner==='jeff'?'You win!':'The bot wins',
      [me.finished!=null?'You reached Wakkanai on '+esc(fmtT(me.finished))+'.':'You did not reach Wakkanai.',bot.finished!=null?'The bot '+(r.winner==='tie'?'was on the same train.':'arrived on '+esc(fmtT(bot.finished))+'.'):''].filter(Boolean).join(' '))+
    '<div class="act">'+(out?'<button class="btn primary" data-replay="'+esc(p.race)+'">Replay the race</button>':'<span class="muted">The replay appears once the race is closed out.</span>')+'<button class="btn" id="finNew">New race</button></div>'+
    finSumHtml(p.race,out)}
// what the race earned (29 Dec 2026, Jeff's requests): its achievements and the season records it set or equalled, new ones first.
// Each opens to say what it is and who had it before
const ACHK={Racing:'走',Difficulty:'難',Speed:'速',Regions:'地',Challenges:'挑',Cards:'札',Season:'季'},ORDN=n=>n+(n%100>10&&n%100<14?'th':['th','st','nd','rd'][n%10]||'th')+' time';
const andList=a=>a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1];
function finSumHtml(race,out){const F=APP.finOf[race];
  if(!F){if(out&&APP.ready&&!APP.finAsk[race]){APP.finAsk[race]=1;wcall('fin_race',{race}).then(r=>{APP.finOf[race]=r||{ach:[],rec:[]};if(S.pub&&S.pub.race===race&&!S.lp)renderDecideInner()}).catch(()=>{})}return ''}
  const nA=F.ach.filter(a=>!a.before.length),oA=F.ach.filter(a=>a.before.length),nR=F.rec.filter(r=>r.new),oR=F.rec.filter(r=>!r.new);
  const list=(L,cls,f)=>L.length?'<ul class="fa'+cls+'">'+L.map(f).join('')+'</ul>':'';
  const sec=(t,id,n,o,note,f)=>'<section class="fs"><div class="fs-h"><h3>'+t+'</h3><button class="lnk small" id="'+id+'">See all</button></div>'+(n.length||o.length?
    (n.length?'<h4>New</h4>'+list(n,' new',f):'')+(o.length?'<h4>'+(t==='Records'?'Equalled':'Earned again')+'</h4>'+list(o,'',f):''):'<p class="muted">'+note+'</p>')+'</section>';
  return sec('Achievements','finAch',nA,oA,'None in this race.',finAch)+sec('Records','finSeason',nR,oR,F.first?'The first race of a season sets them all. From the next one on, the ones a race sets or equals are listed here.':'None set or equalled in this race.',finRec)}
// one line that opens: k its key, m the medal or marker, b the name, s the short line, e the word on the right, D the details
function finRow(k,cls,m,b,s,e,D){const on=S.finOpen.has(k);return '<li class="'+cls+'"><button class="fa-r" data-fin="'+esc(k)+'" aria-expanded="'+on+'">'+m+'<span class="fa-t"><b>'+esc(b)+'</b><span>'+esc(s)+'</span></span><em>'+esc(e)+'</em></button>'+
  '<dl class="fa-d"'+(on?'':' hidden')+'>'+D.filter(d=>d[1]).map(d=>'<div><dt>'+d[0]+'</dt><dd>'+esc(d[1])+'</dd></div>').join('')+'</dl></li>'}
function finAch(a){const n=a.before.length+1,tier=cap1(a.tier);
  return finRow('a:'+a.id,'t-'+a.tier,'<span class="fa-m" aria-hidden="true">'+(ACHK[a.group]||'')+'</span>',a.name,n===1?a.rule:cap1(a.text),n===1?tier:ORDN(n),
    [['What it is',a.rule],['This race',cap1(a.text)],['Medal',tier+', '+a.group.toLowerCase()],['Earlier',n===1?'Never before':a.before.length<=8?'In '+andList(a.before):a.before.length+' times, first in '+a.before[0]+', last in '+a.before[a.before.length-1]]])}
function finRec(r){const I=initials(),who=p=>p==='jeff'?'you':'the bot',whos=cap1(andList(r.pls.map(who))),P=r.prev,h=x=>who(x.pl)+' in '+x.race;
  // the races behind a record, each named once
  const seen=[...new Set(P.map(h))],led=seen.length<=5?andList(seen):h(P[0])+', and '+(seen.length-1)+' times since';
  return finRow('r:'+r.title,'',r.pls.length>1?'<span class="fa-w two" aria-hidden="true"><i class="you">'+esc(I.you)+'</i><i class="bot">'+esc(I.bot)+'</i></span>':'<span class="fa-w" aria-hidden="true"><i class="'+(r.pls[0]==='jeff'?'you':'bot')+'">'+esc(r.pls[0]==='jeff'?I.you:I.bot)+'</i></span>',
    r.title,whos+(r.new&&P.length?'. It was '+P[0].value:''),r.value,
    [['What it is',r.about],['This race',whos+': '+r.value+(r.detail?' ('+r.detail+')':'')],r.new?['Before',P.length?P[0].value+', '+led:'Nobody had one']:['Also held',cap1(led)]])}
function bindFin(){document.querySelectorAll('#decide [data-replay]').forEach(b=>b.onclick=()=>startReplay(b.dataset.replay));const on=(i,f)=>{const b=$(i);if(b)b.onclick=f};
  document.querySelectorAll('[data-fin]').forEach(b=>b.onclick=()=>{const k=b.dataset.fin,on=!S.finOpen.has(k);if(on)S.finOpen.add(k);else S.finOpen.delete(k);b.setAttribute('aria-expanded',on);b.nextElementSibling.hidden=!on});
  on('finSeason',openSeason);on('finAch',openAch);on('finNew',()=>{if(APP.races.some(r=>r.phase!=='finished')){openDrawer();APP.confirm='new';renderDrawer()}else newRace()})}

// ---------------------------------------------------------------- morning vote: tap a card to stamp it out
function renderVote(){const p=S.pub,n=Math.min(C.VOTES,p.board.length),E=endNow();
  return strip('vote',p.board.map(c=>{const on=S.vote.includes(c);return chalFace(c,{tag:'label',pre:'<input type="checkbox" class="sr" data-vote="'+c+'"'+(on?' checked':'')+'>',mark:on?'<span class="mark out">Out</span>':'',st:chalState(c,E)})}),'full')+
    draftLine()+'<div class="act"><button class="btn primary" id="sendVote"'+(S.vote.length===n&&!S.sending&&(!ordersSent()||S.editSent)?'':' disabled')+'>Send vote</button><span class="muted">'+S.vote.length+' of '+n+' chosen</span></div>'}
function bindVote(){const n=Math.min(C.VOTES,S.pub.board.length);document.querySelectorAll('[data-vote]').forEach(b=>b.onchange=()=>{const c=b.dataset.vote;
    if(b.checked){if(!S.vote.includes(c))S.vote.push(c);if(S.vote.length>n)S.vote.shift()}else S.vote=S.vote.filter(x=>x!==c);renderDecide();refocus('[data-vote="'+c+'"]')});
  bindDraft();const b=$('sendVote');if(b)b.onclick=()=>send(withDraft({vote:S.vote.slice()}))}
function refocus(sel){const x=document.querySelector(sel);if(x&&x.matches('input'))try{x.focus({preventScroll:true})}catch(e){}}
// ---------------------------------------------------------------- drawing cards: tap the ones to keep
function renderPick(){const V=S.V,me=ME();const pk=V.pick||{drawn:[],n:1};const n=Math.min(pk.n,pk.drawn.length);const forced=pk.drawn.length<=n;
  if(forced&&S.keep.length!==n)S.keep=pk.drawn.slice();
  const pool=me.hand.concat(S.keep);const disc=S.disc.filter(d=>pool.includes(d));const over=pool.length-disc.length-C.HAND_MAX;const full=pool.length>C.HAND_MAX;const E=endNow();
  const lab=S.keep.length===n&&n?'Keep '+(n===1?cname(S.keep[0]):n+' cards')+(disc.length?', discard '+(disc.length===1?cname(disc[0]):disc.length+' cards'):''):'Keep';
  const one=forced&&!full&&pk.drawn.length===1;const go='<button class="btn primary" id="sendPick"'+(S.keep.length===n&&over<=0&&!S.sending&&(!ordersSent()||S.editSent)?'':' disabled')+'>'+esc(one?'Keep it':lab)+'</button>';
  if(one)return '<div class="resp">'+puFace(pk.drawn[0],{tag:'div',cls:'locked'})+'<div class="stack"><p>'+(me.hand.length?'It joins the '+me.hand.length+' card'+(me.hand.length===1?'':'s')+' in your hand':'It is the first card in your hand')+', which holds at most '+C.HAND_MAX+'.</p><div>'+go+'</div>'+draftLine()+'</div></div>';
  return strip('pick',pk.drawn.map(c=>{const on=S.keep.includes(c);return puFace(c,{tag:forced?'div':'label',cls:forced?'locked':'',pre:forced?'':'<input type="checkbox" class="sr" data-keep="'+c+'"'+(on?' checked':'')+'>',mark:on&&!forced?'<span class="mark keep">Keep</span>':''})}),'full')+
    (full?'<h3 style="margin-top:14px">Your hand holds at most '+C.HAND_MAX+': discard '+(pool.length-C.HAND_MAX)+'</h3>'+
      strip('disc',pool.map(c=>{const on=S.disc.includes(c);return puFace(c,{tag:'label',pre:'<input type="checkbox" class="sr" data-disc="'+c+'"'+(on?' checked':'')+'>',mark:on?'<span class="mark out">Discard</span>':'',st:null})}),'full'):'')+
    draftLine()+'<div class="act">'+go+(!forced&&S.keep.length<n?'<span class="muted">Tap the '+(n===1?'one':n+' cards')+' you want.</span>':'')+'</div>'}
function bindPick(){const pk=S.V.pick||{drawn:[],n:1};const n=Math.min(pk.n,pk.drawn.length);
  document.querySelectorAll('[data-keep]').forEach(b=>b.onchange=()=>{const c=b.dataset.keep;if(b.checked){S.keep.push(c);if(S.keep.length>n)S.keep.shift()}else S.keep=S.keep.filter(x=>x!==c);S.disc=S.disc.filter(d=>ME().hand.includes(d)||S.keep.includes(d));renderDecide();refocus('[data-keep="'+c+'"]')});
  document.querySelectorAll('[data-disc]').forEach(b=>b.onchange=()=>{const c=b.dataset.disc;if(b.checked)S.disc.push(c);else S.disc=S.disc.filter(x=>x!==c);renderDecide();refocus('[data-disc="'+c+'"]')});
  bindDraft();const b=$('sendPick');if(b)b.onclick=()=>send(withDraft({keep:S.keep.slice(),discard:S.disc.slice()}))}
// ---------------------------------------------------------------- answering a curse or a new challenge
function renderRespond(){const op=S.V.opts||{},cu=op.kind==='curse',pd=op.curse||{};
  const face=cu?puFace(pd.card,{tag:'div',cls:'locked'}):chalFace(op.cid,{tag:'div',cls:'locked',st:chalState(op.cid,endNow())});
  const opt=(v,t,x)=>'<label class="item'+(S.respond===v?' sel':'')+'"><input type="radio" name="resp" data-resp="'+v+'"'+(S.respond===v?' checked':'')+'> <b>'+t+'</b>'+(x?'<span class="small muted">'+x+'</span>':'')+'</label>';
  let h='<div class="resp">'+face+'<div class="stack"><p>'+(cu?'The bot '+(pd.reversed?'turned <b>'+esc(cname(pd.card))+'</b> back onto you':'played <b>'+esc(cname(pd.card))+'</b> on you')+(pd.pref?', in '+esc(pn(pd.pref)):'')+'.':'<b>'+esc(CH[op.cid].name)+'</b> just came onto the board.')+'</p>'+
    (op.cards||[]).map(c=>opt(c,'Play '+esc(cname(c)),esc(ctype(c).text))).join('')+opt('',cu?'Take the curse':'Do nothing','')+'</div></div>';
  const dv=S.respond&&ctype(S.respond).id==='divine';
  if(dv)h+='<h3 style="margin-top:14px">Pick what replaces it</h3>'+strip('div',(op.peek||[]).map(c=>chalFace(c,{tag:'label',pre:'<input type="radio" class="sr" name="div" data-div="'+c+'"'+(S.choose===c?' checked':'')+'>',mark:S.choose===c?'<span class="mark keep">Next</span>':'',st:chalState(c,endNow())})),'full');
  const ok=S.respond!==null&&!(dv&&!S.choose);
  return h+draftLine()+'<div class="act"><button class="btn primary" id="sendResp"'+(ok&&!S.sending&&(!ordersSent()||S.editSent)?'':' disabled')+'>'+(S.respond?'Play '+esc(cname(S.respond)):S.respond===''?(cu?'Take the curse':'Do nothing'):'Choose an answer')+'</button></div>'}
function bindRespond(){document.querySelectorAll('[data-resp]').forEach(b=>b.onchange=()=>{S.respond=b.dataset.resp;S.choose=null;renderDecide();refocus('[data-resp="'+S.respond+'"]')});
  document.querySelectorAll('[data-div]').forEach(b=>b.onchange=()=>{S.choose=b.dataset.div;renderDecide();refocus('[data-div="'+S.choose+'"]')});
  bindDraft();const b=$('sendResp');if(b)b.onclick=()=>send(withDraft(S.respond?Object.assign({respond:S.respond},S.choose?{choose:S.choose}:{}):{respond:null}))}
