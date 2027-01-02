// ---------------------------------------------------------------- state
const S={finOpen:new Set(),photos:{},photoSel:null,db:null,pub:null,jraw:null,ordersDoc:null,V:null,key:null,keyB64:null,race:null,decErr:null,results:[],
  plan:[],planT:null,addTab:'travel',sideTab:'news',showC:null,whereP:{},sending:false,sentNote:null,joinNote:null,dest:null,destTxt:'',useSk:true,
  vote:[],keep:[],disc:[],respond:null,choose:null,cardParams:{},chalUntil:{},chalAuto:{},lp:null,lvDone:null,lvArm:null,proj:null,view:null,routeRes:null};
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function lsGet(k){try{return localStorage.getItem(k)}catch(e){return null}}
function lsDel(k){try{localStorage.removeItem(k)}catch(e){}}
function lsSet(k,v){try{localStorage.setItem(k,v)}catch(e){}}
// S.lp: what happened since the last decision is being played back; then both teams are shown as they were at its clock (55-live.js,
// 56-travel.js). ME0: you as you are now, playback or not
const ME=()=>{const m=ME0();return m&&S.lp?lpMe(m):m};
const ME0=()=>{if(!(S.pub&&S.pub.teams))return null;return Object.assign({hand:[],pass:null,triple:null,apprentice:[],once:[],tried:{},debt:0},S.pub.teams.jeff,(S.V&&S.V.mine)||{})};
// hidden attempts (rules 26, 29 Dec 2026, Jeff's request): while a race runs, neither team is told what the other is attempting. The
// referee leaves it out of the public document, and your own attempts, news and curses come with your sealed view. scrubPub does the
// same to a document of an older race (its attempts were public): the page never learns of the bot's
const hideAtt=()=>!!(S.pub&&S.pub.hide_att);
const NEWS=()=>(S.V&&S.V.news)||(S.pub&&S.pub.news)||[];
const CURSES=()=>(S.V&&S.V.effects)||(S.pub&&S.pub.effects)||[];
function scrubPub(p){if(!p||p.hide_att||p.phase!=='running'||!p.teams||!p.teams.claude)return p;const b=Object.assign({},p.teams.claude),w=b.where||{};
  if(w.mode==='chal')b.where={mode:'idle',at:w.at};b.stats=Object.assign({},b.stats);delete b.stats.chal_n;for(const k of ['once','tried','debt','need','awaiting'])delete b[k];
  return Object.assign({},p,{teams:Object.assign({},p.teams,{claude:b}),news:(p.news||[]).filter(e=>!(e.pl==='claude'&&(e.kind==='chal_start'||e.kind==='chal_fail')))})}
const SECRET=()=>!!(S.pub&&S.pub.hide_hands);
const BOT=()=>S.pub&&S.pub.teams?(S.lp?lpBot():S.pub.teams.claude):null;
const myTurn=()=>!!(S.V&&S.V.need&&S.pub&&S.pub.phase==='running'&&S.pub.awaiting&&S.pub.awaiting.includes('jeff'));
const ctype=card=>CT[card.split('#')[0]];
const cname=card=>ctype(card)?ctype(card).name:card;

// ---------------------------------------------------------------- crypto
const te=new TextEncoder(),td=new TextDecoder();
function b2a(u8){let s='';for(let i=0;i<u8.length;i+=0x8000)s+=String.fromCharCode.apply(null,u8.subarray(i,i+0x8000));return btoa(s)}
function a2b(b64){const s=atob(String(b64).trim());const u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u}
async function aesKey(raw){return crypto.subtle.importKey('raw',raw,{name:'AES-GCM'},false,['encrypt','decrypt'])}
async function aesEnc(key,obj,aad){const iv=crypto.getRandomValues(new Uint8Array(12));
  const ct=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:te.encode(aad)},key,te.encode(JSON.stringify(obj))));
  const out=new Uint8Array(12+ct.length);out.set(iv);out.set(ct,12);return b2a(out)}
async function aesDec(key,b64,aad){const raw=a2b(b64);
  const pt=await crypto.subtle.decrypt({name:'AES-GCM',iv:raw.slice(0,12),additionalData:te.encode(aad)},key,raw.slice(12));return JSON.parse(td.decode(pt))}
async function rsaEnc(spkiB64,str){const k=await crypto.subtle.importKey('spki',a2b(spkiB64),{name:'RSA-OAEP',hash:'SHA-256'},false,['encrypt']);
  return b2a(new Uint8Array(await crypto.subtle.encrypt({name:'RSA-OAEP'},k,te.encode(str))))}

// ---------------------------------------------------------------- plan simulation (mirror of Game.validate)
function effectsOn(pl,kind){return CURSES().filter(e=>e.on===pl&&e.kind===kind)}
function skBanFor(){return new Set(effectsOn('jeff','german').map(e=>e.pref))}
function bannedFor(){return new Set(effectsOn('jeff','golden').map(e=>e.trip.join(',')))}
// rule clingy_leave (mirror of Game.clingy_pref / leaves_at): the curse lets go for a ride departing once the bot's own
// ride has left the prefecture (departure from the last stop before it crosses out; a ferry as it sails)
function botLeavesAt(pref){const w=(BOT()||{}).where||{};if(w.mode!=='ride'||w.r==null)return null;const r=RT[w.r];
  for(let i=w.b;i<w.a;i++){const pp=r.pps[i];if(!(pp.size===1&&pp.has(pref)))return w.d*DAY+TRd(r,w.d)[w.k]+r[4][i]}return null}
function clingyNow(at,tq){const bot=BOT();if(!bot)return null;const here=spref(at);for(const e of effectsOn('jeff','clingy'))if(e.pref===here&&spref(bot.at)===here&&bot.finished===null){
    if(S.pub&&S.pub.clingy_leave&&tq!=null){const lt=botLeavesAt(here);if(lt!==null&&tq>=lt)continue}return here}return null}
function playCheck(st,t,at,U,OU){const card=st.card;const ty=ctype(card);if(!ty)return 'Unknown card.';const here=spref(at);const bot=BOT();
  if(ty.response)return ty.name+' can only be played in response to a new challenge.';
  if(ty.kind==='unlock'){if(U.has(here))return 'You have already unlocked '+pn(here)+'.';
    if(!prefFits(ty.cond,here,OU))return condRefusal(ty.cond,here)+'.'}
  if(ty.id==='triple'&&PF[here][4]!=='e')return '3x Reward only works in a prefecture ending in E (Iwate, Mie, Ehime).';
  if(ty.mult&&!prefFits(ty.in,here))return ty.name+' only works '+(ty.where_txt||condPhrase(ty.in))+'.';
  if(ty.id==='reverse')return 'Curse Reverse is played in response to a curse.';
  if(ty.kind==='curse'){const needs=ty.needs;const pf=st.pref!=null?+st.pref:null;
    if(needs&&(pf===null||!PF[pf]))return 'Choose a prefecture for '+ty.name+'.';
    if(needs==='pref_not_theirs'&&pf===spref(bot.at))return 'The bot is in '+pn(pf)+' right now: choose another prefecture.';
    if(needs==='pref_german'&&(pf===1||pf===2))return 'German Engineering cannot be played on Aomori or Hokkaido.';
    if(ty.id==='burglar'&&!SECRET()&&!(bot.hand||[]).includes(st.steal))return 'Choose a card from the bot\'s hand to steal.';
    if(ty.id==='golden'){const tr=st.trip;if(!tr)return 'Choose a train that leaves from your station.';const r=RT[tr[0]];const i=r[2].indexOf(at);
      if(i<0||i>=r[2].length-1)return 'Choose a train that leaves from your station.';const dep=tr[2]*DAY+TRd(r,tr[2])[tr[1]]+r[4][i];
      if(dep<t||dayOf(dep)!==dayOf(t))return 'Choose a train leaving your station later today.'}}
  return null}
function rideCheck(st,t,at,ready,U,pass,whenCheck){const r=RT[st.r];if(!r)return {err:'That ride does not exist.'};
  const k=st.k,d=st.d,b=st.b,a=st.a;if(!(k>=0&&k<TRd(r,d).length&&b>=0&&b<a&&a<r[2].length))return {err:'That ride does not exist.'};
  if(r[2][b]!==at)return {err:'That '+r[0]+' leaves from '+sn(r[2][b])+', but you will be at '+sn(at)+'.'};
  const dep=d*DAY+TRd(r,d)[k]+r[4][b],arr=d*DAY+TRd(r,d)[k]+r[3][a];
  if(whenCheck&&dep<Math.max(t,ready))return {err:'The '+r[0]+' from '+sn(at)+' at '+hm(dep)+' leaves before you can board it.',dep,arr};
  const [lo,hi]=bounds(dep);if(dep<lo||dep>hi)return {err:'Trains can only be boarded between 08:00 and 20:00.',dep,arr};
  if(arr>hi+C.LEEWAY)return {err:'That ride arrives after 22:00.',dep,arr};
  if(bannedFor().has(st.r+','+k+','+d))return {err:'You cannot board that train (Curse of the Golden Carriage).',dep,arr};
  const ban=r[1]==='sk'?skBanFor():new Set();const cl=whenCheck?clingyNow(at,dep):null;
  if(weaveOn()&&!rideOk(r,b,a,U,ban)){const all=new Set();for(let i=b;i<a;i++)for(const p of r.pps[i])all.add(p);
    if(r[1]==='sk'&&[...all].some(p=>ban.has(p)))return {err:'Curse of German Engineering: no Shinkansen there.',dep,arr};
    const lk=[...all].filter(p=>!U.has(p)).sort((x,y)=>x-y);const here=spref(at),end=spref(r[2][a]);
    if(!U.has(here)&&end!==here)return {err:'You have not unlocked '+pn(here)+', so a ride from here must end in it.',dep,arr};
    if(lk.length>1)return {err:'That ride would pass through more than one prefecture you have not unlocked ('+lk.map(pn).join(', ')+').',dep,arr};
    return {err:lk.length?'That ride enters '+pn(lk[0])+', which you have not unlocked, so it must end there.':'That ride is not allowed.',dep,arr}}
  for(let i=b;i<a;i++){if(!weaveOn()&&!segOk(r,i,U,ban)){if(r[1]==='sk'&&[...r.pps[i]].some(p=>ban.has(p)))return {err:'Curse of German Engineering: no Shinkansen there.',dep,arr};
      return {err:'That ride would leave or pass through a prefecture you have not unlocked ('+([...r.pps[i]].filter(p=>!U.has(p)&&p!==spref(r[2][i+1])).map(pn).join(', ')||pn(spref(at)))+').',dep,arr}}
    if(cl!==null&&!setEq1(r.pps[i],cl))return {err:'Curse of the Clingy Lover: you cannot leave '+pn(cl)+' while the bot is there.',dep,arr}}
  if(r[1]==='sk'){if(!pass)return {err:'Boarding a Shinkansen needs a Shinkansen card played first.',dep,arr};const pa=Object.assign({},pass);const ct=CT[pa.type];
    if(pa.t0==null){const here=spref(at);const bot=BOT();
      if(ct.frm==='opp'&&!bot.unlocked.includes(here))return {err:'This pass needs you to board in a prefecture the bot has unlocked.',dep,arr};
      if(ct.frm==='landlocked'&&!PF[here][2])return {err:'This pass needs you to board in a landlocked prefecture.',dep,arr};
      if(ct.frm==='ends_i'&&PF[here][4]!=='i')return {err:'This pass needs you to board in a prefecture ending in I.',dep,arr};
      if(ct.frm&&!['opp','landlocked','ends_i'].includes(ct.frm)&&!prefFits(ct.frm,here))return {err:'This pass needs you to board '+condPhrase(ct.frm)+'.',dep,arr};pa.t0=dep}
    const mins=pa.mins??ct.mins;if(mins&&arr-pa.t0>mins)return {err:'That would use the Shinkansen for '+dur(arr-pa.t0)+'; your '+(pa.mins!=null?'cards allow ':'card allows ')+mins+' minutes.',dep,arr};
    return {err:null,dep,arr,pass:pa}}
  return {err:null,dep,arr,pass:null}}
// an Unlock card carried on a ride (rule ride_unlock; mirror of Game.ride_unlock): played as the train enters the first
// prefecture on the ride you have not unlocked, which then counts as unlocked for the rest of the ride
function unlockFits(card,K){const ty=ctype(card);if(!ty||ty.kind!=='unlock')return false;const bot=BOT();
  if(ty.cond==='opp')return bot.unlocked.includes(K);if(ty.cond==='landlocked')return !!PF[K][2];if(ty.cond==='kanto')return !!PF[K][3];return prefFits(ty.cond,K)}
function rideUnlock(st,at,U,hand){const card=st.unlock;
  if(!(S.pub&&S.pub.ride_unlock))return {err:'In this race an Unlock card can only be played at a station.'};
  if(!hand.includes(card))return {err:'You do not hold that Unlock card.'};
  const ty=ctype(card);if(!ty||ty.kind!=='unlock')return {err:cname(card)+' is not an Unlock card.'};
  const r=RT[st.r];if(!r||!(st.b>=0&&st.b<st.a&&st.a<r[2].length&&st.k>=0&&st.k<TRd(r,st.d).length))return {err:'That ride does not exist.'};
  if(!U.has(spref(at)))return {err:'You have not unlocked '+pn(spref(at))+': play the card here before you board.'};
  let K=null,tk=null;
  for(let i=st.b;i<st.a;i++){const nw=[...r.pps[i]].filter(p=>!U.has(p));if(nw.length){const p1=spref(r[2][i+1]);
      K=(nw.length===1&&nw[0]===p1)?p1:Math.min(...nw.filter(p=>p!==p1));tk=st.d*DAY+TRd(r,st.d)[st.k]+r[3][i+1];break}}
  if(K===null)return {err:'That ride stays in prefectures you have unlocked, so the card would unlock nothing.'};
  if(!unlockFits(card,K))return {err:condRefusal(ty.cond,K)+', so '+ty.name+' cannot unlock it.'};
  if(tk>bounds(tk)[1]&&!lateCardsOn())return {err:'The train reaches '+pn(K)+' at '+hm(tk)+', after 20:00, when cards can no longer be played.'};
  return {err:null,K,tk}}
// rule ride_unlock_multi (mirror of Game.ride_unlocks; Jeff's request of 26 Nov 2026 in j9): `unlock` may be a list of cards,
// played in order, each as the train enters the next prefecture on the ride you have not unlocked
function multiOn(){return !!(S.pub&&S.pub.ride_unlock_multi)}
// rule ride_late_cards (26 Nov 2026, Jeff's ruling in j9): a card carried on a train may be played after 20:00
function lateCardsOn(){return !!(S.pub&&S.pub.ride_late_cards)}
function rideUnlocks(st,at,U,hand){const cards=st.unlock;
  if(!Array.isArray(cards)){const ru=rideUnlock(st,at,U,hand);return ru.err?{err:ru.err}:{err:null,plays:[{card:cards,K:ru.K,tk:ru.tk}]}}
  if(!multiOn())return {err:'In this race only one Unlock card can be played on a train.'};
  if(!cards.length)return {err:'No Unlock card given for that ride.'};
  if(!(S.pub&&S.pub.ride_unlock))return {err:'In this race an Unlock card can only be played at a station.'};
  const h=hand.slice();for(const c of cards){const i=h.indexOf(c);if(i<0)return {err:'You do not hold that Unlock card.'};h.splice(i,1);
    const ty=ctype(c);if(!ty||ty.kind!=='unlock')return {err:cname(c)+' is not an Unlock card.'}}
  const r=RT[st.r];if(!r||!(st.b>=0&&st.b<st.a&&st.a<r[2].length&&st.k>=0&&st.k<TRd(r,st.d).length))return {err:'That ride does not exist.'};
  if(!U.has(spref(at)))return {err:'You have not unlocked '+pn(spref(at))+': play the card here before you board.'};
  const U2=new Set(U);const out=[];
  for(let i=st.b;i<st.a&&out.length<cards.length;i++){
    while(out.length<cards.length){const nw=[...r.pps[i]].filter(p=>!U2.has(p));if(!nw.length)break;const p1=spref(r[2][i+1]);
      const K=(nw.length===1&&nw[0]===p1)?p1:Math.min(...nw.filter(p=>p!==p1));const tk=st.d*DAY+TRd(r,st.d)[st.k]+r[3][i+1];
      const c=cards[out.length];const ty=ctype(c);
      if(!unlockFits(c,K))return {err:condRefusal(ty.cond,K)+', so '+ty.name+' cannot unlock it.'};
      if(tk>bounds(tk)[1]&&!lateCardsOn())return {err:'The train reaches '+pn(K)+' at '+hm(tk)+', after 20:00, when cards can no longer be played.'};
      U2.add(K);out.push({card:c,K,tk})}}
  if(out.length<cards.length){const n=out.length;return {err:'That ride enters only '+n+' prefecture'+(n===1?'':'s')+' you have not unlocked, so '+cname(cards[n])+' would unlock nothing.'}}
  return {err:null,plays:out}}
function unlockList(st){return st.unlock==null?[]:[].concat(st.unlock)}
// rule sk_stack (mirror of Game.new_pass): a minute card played while you hold a minute pass you have not started adds its minutes
function stackOn(){return !!(S.pub&&S.pub.sk_stack)}
function waitOppOn(){return !!(S.pub&&S.pub.wait_opp)}
function minsOf(c){return (CT[ctype(c).id]||{}).mins||0}
function passMins(pa){return pa?(pa.mins??(CT[pa.type].mins||0)):0}
function newPass(old,card){const ty=ctype(card);
  if(stackOn()&&old&&old.t0==null&&ty.mins){const m0=passMins(old);if(m0)return {type:ty.id,card,t0:null,mins:m0+ty.mins,cards:(old.cards||[old.card]).concat([card])}}
  return {type:ty.id,card,t0:null}}
// the time by which an attempt has to be over. When attempts unfold (rules 25), a time without “run until it’s done” is only
// the time you want to be asked, not an end
function chalLimit(st,cid,o,t){const hi=bounds(t)[1];return lvPar(cid,o[0])&&!st.auto?hi:Math.min(st.until||hi,hi)}
// reward cards played and still on (2x Reward in prefectures ending in O, 3x in those ending in E): they add up since rules 27,
// before that a second one took the place of the first
const multStack=()=>!!(S.pub&&S.pub.mult_stack),isMult=ty=>!!ty&&(ty.id==='triple'||!!ty.mult);
const multFits=(c,p)=>{const ty=ctype(c);return ty.mult?prefFits(ty.in,p):PF[p][4]==='e'};
const multsOn=me=>me.mults?me.mults.slice():me.triple?[me.triple]:[];
// Lucky Charm and Curse of Butterfingers on your next attempt: since rules 28 they add up too (mirror of Game.chance_mult)
const luckStack=()=>!!(S.pub&&S.pub.luck_stack);
function luckX(n){const b=effectsOn('jeff','butter').length;return luckStack()?Math.round((1+.5*n)/(1+b)*1e4)/1e4:(n?1.5:1)*(b?.5:1)}
const timesTxt=x=>({1.5:'one and a half times',2:'twice',2.5:'two and a half times',.5:'half',.75:'three quarters of',.3333:'a third of',.6667:'two thirds of',.25:'a quarter of'})[x]||x+'x';
const multX=(L,p)=>L.filter(c=>multFits(c,p)).reduce((x,c)=>x+(ctype(c).mult||3)-1,1);
function simulate(V,steps){const me=ME();let mu=multsOn(me),lu=(me.luckies||[]).length,bu=true;const F=draftFrom(V);let at=F?F.at:me.at,t=F?F.t:Math.max(V.t,V.ready,wakeT(V)),ready=F?F.ready:Math.max(V.ready,V.t,wakeT(V));const U=new Set(me.unlocked);
  let hand=me.hand.slice();if(V.need==='pick'&&S.keep)hand=hand.filter(c=>!(S.disc||[]).includes(c)).concat(S.keep.filter(c=>!(S.disc||[]).includes(c)));
  if(V.need==='respond'&&S.respond)hand=hand.filter(c=>c!==S.respond);
  let pass=me.pass?Object.assign({},me.pass):null;let unc=!!(F&&F.unc);const recs=[],errs=[];let stop=false;
  let firstNight=true;const OU=new Set();
  steps.forEach((st,k)=>{const n=k+1;
    if(['ride','chal','play'].includes(st.op)&&nightNow(t)){const d=dayOf(t)+((t%DAY)>=C.T_END?1:0);t=d*DAY+C.T_START+(firstNight?((me.debt||0)+lateExtra()):0);ready=Math.max(ready,t);firstNight=false}
    const r={n,st,ta:t,at0:at,err:null};recs.push(r);if(stop){r.skip=true;return}
    const E=m=>{r.err=m;errs.push('Step '+n+': '+m);stop=true};
    if(st.op==='ride'){let U2=U,ru=null;
      if(st.unlock!=null){ru=rideUnlocks(st,at,U,hand);if(ru.err){E(ru.err);return}U2=new Set(U);for(const x of ru.plays)U2.add(x.K)}
      const c=rideCheck(st,t,at,ready,U2,pass,!unc);if(c.err&&!(unc&&c.dep!==undefined&&c.err.includes('leaves before'))){E(c.err);return}
      const R=RT[st.r];pass=R[1]==='sk'?c.pass:((pass&&pass.t0!=null)?null:pass);r.dep=c.dep;r.arr=c.arr;r.leg=legOf(st);
      if(ru){for(const x of ru.plays){U.add(x.K);hand.splice(hand.indexOf(x.card),1)}r.unls=ru.plays;r.unl=ru.plays[0]}
      at=R[2][st.a];t=Math.max(t,c.arr);ready=c.arr+ST[at][8]}
    else if(st.op==='chal'){const cid=st.c;const here=spref(at);if(!CH[cid]){E('unknown challenge');return}
      if(U.has(here)){E('you will already have unlocked '+pn(here)+'.');return}
      const onBoard=S.pub.board.includes(cid),appr=me.apprentice.includes(cid);
      if(!onBoard&&!appr){E('"'+CH[cid].name+'" is not on the board.');return}
      if(me.forbidden.includes(cid)&&!appr){E('you are blocked from "'+CH[cid].name+'".');return}
      let opts=optionsAt(cid,at);if(appr&&!onBoard)opts=[[-1,30,10,0.5,'apprentice']];
      const o=opts.find(x=>x[0]===(st.site??-1));if(!o){E('"'+CH[cid].name+'" cannot be done from '+sn(at)+'.');return}
      if(CH[cid].needs_card&&!hand.length){E('you need a card to eat.');return}
      if(!unc){const e=chalTimeCheck(cid,o,at,t,chalLimit(st,cid,o,t));if(e){E(e);return}}
      r.x=multX(mu,here);mu=mu.filter(c=>!multFits(c,here));lu=0;bu=false;
      r.o=o;r.exp=expectMins(cid,o,at,t);U.add(here);unc=true;pass=(pass&&pass.t0!=null)?null:pass;
      const em=Math.round(r.exp!=null?r.exp:60);t=Math.min(chalLimit(st,cid,o,t),t+em);ready=t}
    else if(st.op==='play'){const card=st.card;if(!hand.includes(card)){E('you do not hold '+cname(card)+'.');return}
      const e=playCheck(st,t,at,U,OU);if(e){E(e);return}hand.splice(hand.indexOf(card),1);const ty=ctype(card);
      if(ty.kind==='sk'){const old=pass;pass=newPass(pass,card);if(pass.mins!=null)r.passMins=pass.mins;
        else if(old&&old.t0==null)r.note='This replaces the unused '+(old.cards?old.cards.length+' Shinkansen cards':cname(old.card))+' you played before.'}
      if(ty.id==='lucky'){lu=luckStack()?lu+1:1;r.lx=bu?luckX(lu):luckStack()?1+.5*lu:1.5}
      if(isMult(ty)){mu=multStack()?mu.concat(card):[card];r.x=multX(mu,spref(at))}
      if(ty.kind==='unlock')U.add(spref(at))}
    else if(st.op==='wait'&&st.opp!=null){const q=+st.opp;if(!waitOppOn()){E('waiting for the bot is not available in this race.');return}
      // rule wait_opp (mirror of Game.start_wait): skipped if the bot has already unlocked q; otherwise ends when it does, or at `until`
      if(!(BOT()&&BOT().unlocked.includes(q))){r.oppWait=true;t=Math.max(t,st.until);ready=Math.max(ready,t);unc=true;OU.add(q);pass=(pass&&pass.t0!=null)?null:pass}}
    else if(st.op==='wait'){
      // a wait that covers a whole play day (from that day's 08:00 or earlier to its 20:00) is never meant (j1 Day 8, j9 Day 8:
      // "Until 20:00" pressed at 19:55, when the planner's clock had already moved to the next morning); refused (27 Nov 2026)
      {const d=dayOf(st.until);if(st.until%DAY>=C.T_END&&t<=d*DAY+C.T_START){E('this wait would take all of Day '+(d+1)+' (until '+hm(st.until)+'), so you would do nothing that day. To stop for the night, wait “Until D'+(d+1)+' 08:00 (next morning)”.');return}}
      t=Math.max(t,st.until);ready=Math.max(ready,t);pass=(pass&&pass.t0!=null)?null:pass}
    else E('unknown step');
    r.tb=t;r.at1=at});
  if(nightNow(t)){const d=dayOf(t)+((t%DAY)>=C.T_END?1:0);t=d*DAY+C.T_START+(firstNight?((me.debt||0)+lateExtra()):0);ready=Math.max(ready,t)}
  return {recs,errs,end:{at,t,ready,U,hand,pass,unc,OU,mu,lu,bu}}}
function project(){if(!S.V||!ME()){S.proj=null;return}S.proj=simulate(S.V,S.plan)}
