// ---------------------------------------------------------------- cards (redesign of 28 Dec 2026)
// Challenges are paper cards carrying an ink stamp, like the rubber stamps collected at Japanese stations: the ink and the
// frame say where the challenge can be done, the big number how many power-up cards it pays. Power-ups are printed cards,
// one colour per kind, with their minutes or a small live map of the prefectures they work in.
// ICONS (page/app/icons) maps challenge ids, card types and buttons to glyphs of the bundled JN Icons font.
const ico=(ch,cls)=>ch?'<i class="ico'+(cls?' '+cls:'')+'" aria-hidden="true">'+ch+'</i>':'';
const uico=(n,cls)=>ico(ICONS.ui[n],cls);
// prefecture outlines, thinned out for the small maps
const MINI=(()=>{const X0=128.9,Y1=45.7,kx=Math.cos(36.5*Math.PI/180)*100,P={};
  for(const [id,rings] of Object.entries(OUTL)){const area=rings.map(r=>{let a=0;for(let i=0;i<r.length-1;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];return Math.abs(a)/2});const mx=Math.max(...area);let d='';
    rings.forEach((r,j)=>{if(area[j]<0.04&&area[j]<mx)return;let last=null,n=0,s='';
      for(const [lo,la] of r){const x=Math.round((lo-X0)*kx),y=Math.round((Y1-la)*100);if(last&&Math.hypot(x-last[0],y-last[1])<11)continue;s+=(n?'L':'M')+x+' '+y;last=[x,y];n++}
      if(n>2)d+=s+'Z'});P[id]=d}
  return P})();
function miniMap(on,label){let a='',b='';for(const p of RAILP){if(on.has(p))a+=MINI[p];else b+=MINI[p]}
  return '<svg class="mini" viewBox="0 0 1375 1490"'+(label?' role="img" aria-label="'+esc(label)+'"':' aria-hidden="true"')+'><path class="m0" d="'+b+'"/><path class="m1" d="'+a+'"/></svg>'}
// uneven ink for the stamps: a small speckled mask, made once
(()=>{try{const n=140,c=document.createElement('canvas');c.width=c.height=n;const g=c.getContext('2d');const d=g.createImageData(n,n);let q=20260528;
  const R=()=>(q=(q*1103515245+12345)%2147483648)/2147483648;const F=[];const m=10;for(let i=0;i<=m;i++){F.push([]);for(let j=0;j<=m;j++)F[i].push(R())}
  for(let i=0;i<m+1;i++){F[i][m]=F[i][0];F[m][i]=F[0][i]}
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){const u=x/n*m,v=y/n*m,i=Math.floor(v),j=Math.floor(u),a=u-j,b=v-i,s=t=>t*t*(3-2*t);
    const f=(F[i][j]*(1-s(a))+F[i][j+1]*s(a))*(1-s(b))+(F[i+1][j]*(1-s(a))+F[i+1][j+1]*s(a))*s(b);const r=R();
    let al=1-0.34*Math.max(0,f-0.45)-0.12*r;if(r>0.965)al*=0.35;d.data[(y*n+x)*4+3]=Math.round(255*Math.max(0,Math.min(1,al)))}
  g.putImageData(d,0,0);document.documentElement.style.setProperty('--worn','url('+c.toDataURL()+')')}catch(e){}})();
const idHash=id=>{let h=7;for(const ch of String(id))h=(h*33+ch.charCodeAt(0))>>>0;return h};
function inkOf(c){return c.slot==='any'?'slot':c.where.kind}
const FRAME={any:'any',slot:'slot',urban:'urban',rural:'rural',coastal:'coastal',ferry:'coastal',sites:'sites',sk:'sk'};
function stampHtml(cid){const c=CH[cid],h=idHash(cid);
  return '<span class="stamp" style="--rot:'+((h%17)-8)+'deg;--wx:-'+(h%67)+'px;--wy:-'+((h>>4)%67)+'px"><svg aria-hidden="true"><use href="#fr-'+FRAME[inkOf(c)]+'"/></svg>'+ico(ICONS.chal[cid]||ICONS.ui.chal)+'</span>'}
function placeTxt(c,cid){const wh=c.where;if(c.slot==='any')return 'Anywhere';if(cid&&lvPlace(cid))return cap1(lvPlace(cid))+' nearby';
  if(wh.kind==='sites'){const n=new Set(wh.sites.map(x=>x[0]+'|'+x[4])).size;return c.retry==='office'?n+' dam card offices':c.retry==='game'?n+' ballparks':n===1?wh.sites[0][0]:n+' named places'}
  return {any:'Any station',urban:'Towns and cities',rural:'Countryside',coastal:'By the coast',sk:'Shinkansen stations',ferry:'Off a ferry'}[wh.kind]||''}
// where the plan leaves you: the station, the prefectures unlocked by then, the hand
function endNow(){if(S.proj&&S.proj.end)return S.proj.end;const me=ME();return me?{at:me.at,U:new Set(me.unlocked),hand:me.hand||[],t:(S.V&&S.V.t)||(S.pub&&S.pub.now)||0,unc:true,OU:new Set(),bare:true}:null}
// the line at the foot of a challenge card: can you do it where your plan leaves you? deep: also name the nearest place
function chalState(cid,E,deep){const me=ME();if(!me||!E||!CH[cid])return null;const c=CH[cid],p=spref(E.at),P=pn(p);const onB=S.pub.board.includes(cid),appr=me.apprentice.includes(cid);
  if(me.forbidden.includes(cid)&&!appr)return {k:'no',t:'Blocked for you'};
  if(me.once.includes(cid))return {k:'no',t:'Attempt used'};
  if(E.U.has(p)){const n=appr&&!onB?RAILP.length:prefsFor(cid).size;
    if(n>=RAILP.length)return {k:'mute',t:'Every prefecture'};const set=[...prefsFor(cid)];return {k:'mute',t:n===1?'Only '+pn(set[0]):n===2&&(pn(set[0])+pn(set[1])).length<15?pn(set[0])+', '+pn(set[1]):n+' prefectures'}}
  if(c.needs_card&&!E.hand.length)return {k:'near',t:'Needs a card in hand'};
  if(appr&&!onB)return {k:'ok',t:'Doable here'};
  const inP=prefsFor(cid).has(p);if(!inP)return {k:'no',t:'Not in '+P};
  if(c.where.kind==='ferry')return {k:'near',t:'Arrive by ferry'};
  const opts=optionsAt(cid,E.at);const used=c.retry==='new_station'&&(me.tried[cid]||[]).includes(E.at);
  if(opts.length&&!used){if(E.unc||opts.some(o=>!chalTimeCheck(cid,o,E.at,E.t,bounds(E.t)[1])))return {k:'ok',t:'Doable here'};
    const w=opts.every(o=>c.retry==='office'?!officeWin(cid,o[0],dayOf(E.t)):c.retry==='game'?gameTime(o[0],dayOf(E.t))===null:false);return {k:'near',t:c.retry==='game'&&w?'No game today':w?'Closed today':'Too late today'}}
  if(deep&&!E.bare){const nd=nearestDoable(cid,E,reachFrom(E),used?E.at:-1);if(nd)return {k:'near',t:sn(nd[0])+' '+fmtS(nd[1],E.t),st:nd[0]};return {k:'near',t:'Not reachable today'}}
  return {k:'near',t:used?'From another station':'Elsewhere here'}}
function footHtml(st){return st?'<span class="jc-foot st-'+st.k+'"><span>'+esc(st.t)+'</span></span>':''}
// o: tag, attrs, on, cls, pre (an input), mark, st (foot; null for none)
function chalFace(cid,o){const c=CH[cid],t=o.tag||'button';
  return '<'+t+' class="jc ink-'+inkOf(c)+(o.on?' on':'')+(o.cls?' '+o.cls:'')+'"'+(o.attrs?' '+o.attrs:'')+'>'+(o.pre||'')+
    '<span class="jc-top"><span class="jc-rew"><b>'+c.reward+'</b><small>'+(c.reward===1?'card':'cards')+'</small></span>'+stampHtml(cid)+'</span>'+
    '<span class="jc-name">'+esc(c.name)+'</span><span class="jc-kind">'+esc(placeTxt(c,cid))+'</span><span class="jc-txt">'+esc(c.text)+'</span>'+footHtml(o.st)+(o.mark||'')+'</'+t+'>'}
const KINDTXT={sk:'Shinkansen',unlock:'Unlock',util:'Utility',curse:'Curse'};
const cap1=s=>s.charAt(0).toUpperCase()+s.slice(1);
// the prefectures a power-up works in (Unlock: which it can unlock; Shinkansen: where you may board), null if any or none
function cardPrefs(ty){if(ty.id==='triple')return new Set(RAILP.filter(p=>PF[p][4]==='e'));if(ty.mult&&ty.in)return new Set(RAILP.filter(p=>prefFits(ty.in,p)));
  if(ty.kind==='unlock')return new Set(RAILP.filter(p=>prefFits(ty.cond,p)));if(ty.kind==='sk'&&ty.frm)return new Set(RAILP.filter(p=>prefFits(ty.frm,p)));return null}
function shortName(ty){return ty.kind==='sk'||ty.kind==='unlock'?cap1(ty.name.replace(/^(Shinkansen|Unlock): /,'')):ty.name}
function puFace(card,o){const ty=ctype(card),t=o.tag||'button';const set=cardPrefs(ty);const map=set?miniMap(set):'';let art='';
  if(ty.kind==='sk')art=ty.mins?'<span class="num">'+ty.mins+'<small>min</small></span>'+uico('sk','trn'):map+uico('inf','inf');
  else if(ty.kind==='unlock')art=map+uico('key','sig');
  else if(map)art=map+'<span class="num">×'+(ty.mult||3)+'</span>';
  else art=ico(ICONS.card[ty.id],'big');
  return '<'+t+' class="jc jc-pu k-'+ty.kind+(o.on?' on':'')+(o.cls?' '+o.cls:'')+'"'+(o.attrs?' '+o.attrs:'')+'>'+(o.pre||'')+
    '<span class="jc-art"><span class="lbl">'+KINDTXT[ty.kind]+'</span>'+art+'</span>'+
    '<span class="jc-name">'+esc(shortName(ty))+'</span><span class="jc-txt">'+esc(ty.text)+'</span>'+footHtml(o.st)+(o.mark||'')+'</'+t+'>'}
// the foot of a card in your hand: can you play it where your plan leaves you?
function cardParams(c){const P=S.cardParams[c]||{};return Object.assign({op:'play',card:c},P.pref?{pref:+P.pref}:{},P.steal?{steal:P.steal}:{},P.trip?{trip:P.trip.split(',').map(Number)}:{})}
function cardErr(c,E){const ty=ctype(c);return ty.response?'Played only in response to a new challenge.':ty.id==='reverse'?'Played only in response to a curse.':playCheck(cardParams(c),E.t,E.at,E.U,E.OU)}
function cardState(c,E){const ty=ctype(c),p=spref(E.at),P=pn(p);if(ty.response)return {k:'mute',t:'Answers a challenge'};if(ty.id==='reverse')return {k:'mute',t:'Answers a curse'};
  if(ty.kind==='sk')return ty.frm&&!prefFits(ty.frm,p,E.OU)?{k:'near',t:'Not from '+P}:{k:'ok',t:'Playable here'};
  if(!cardErr(c,E))return {k:'ok',t:'Playable here'};
  if(ty.kind==='unlock')return E.U.has(p)?{k:'mute',t:P+' is unlocked'}:{k:'no',t:'Not in '+P};
  if(ty.id==='triple'||ty.mult)return {k:'no',t:'Not in '+P};
  if(ty.needs)return {k:'near',t:'Pick a prefecture'};if(ty.id==='golden')return {k:'near',t:'Pick a train'};if(ty.id==='burglar')return {k:'near',t:'Pick a card to steal'};
  return {k:'no',t:'Not now'}}
// a row of cards: swiped sideways on the phone, a grid on a wide screen; full: every card tall enough for its whole text
function strip(id,cards,cls){return '<div class="strip'+(cls?' '+cls:'')+(cards.length<4?' few':'')+'" data-strip="'+id+'">'+cards.join('')+'</div>'}
// redraw a part of the page, keeping how far its card rows were swiped
function setHtml(el,h){const at={};el.querySelectorAll('[data-strip]').forEach(x=>{at[x.dataset.strip]=x.scrollLeft});el.innerHTML=h;
  el.querySelectorAll('[data-strip]').forEach(x=>{if(at[x.dataset.strip])x.scrollLeft=at[x.dataset.strip]});cutCheck(el)}
// text that does not fit fades out at the bottom of its card, and the picked card's details then repeat it in full
function cutCheck(el){el.querySelectorAll('.jc-txt').forEach(x=>{const cut=x.scrollHeight>x.clientHeight+3;x.classList.toggle('cut',cut);
    const jc=x.closest('.jc');if(jc&&jc.classList.contains('on')){const d=el.querySelector('.cdet');if(d)d.classList.toggle('cut',cut)}})}
function stripTo(el,sel){const c=el&&el.querySelector(sel);const s=c&&c.closest('.strip');if(!s||s.scrollWidth<=s.clientWidth+2)return;
  const a=c.offsetLeft-s.offsetLeft-parseFloat(getComputedStyle(s).paddingLeft),b=a+c.offsetWidth;
  if(a<s.scrollLeft||b>s.scrollLeft+s.clientWidth-32)s.scrollLeft=Math.max(0,a)}
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{const d=$('desk');if(d)cutCheck(d)});
