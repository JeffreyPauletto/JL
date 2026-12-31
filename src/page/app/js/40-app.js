// ---------------------------------------------------------------- DB wiring
// ---------------------------------------------------------------- offline app (19 Dec 2026)
// The referee runs in worker.js (Pyodide + engine/offline.py). LDB has the interface of the claude.ai database the
// page was written for; a sealed doc the page writes goes straight to the referee, and its result comes back as docs.
const APP={worker:null,seq:0,pending:{},ready:false,race:null,docs:null,orders:{},photos:{},results:[],races:[],subs:{},
  busy:'',progress:'',err:null,tag:null,season:null,update:null,confirm:null,note:null,finOf:{},finAsk:{},det:{},version:'__APPVER__'};
function wcall(cmd,args){return new Promise((res,rej)=>{const id=++APP.seq;APP.pending[id]={res,rej};APP.worker.postMessage({id,cmd,args:args||{}})})}
const LDB={doc(path){return {onSnapshot(cb){(APP.subs[path]=APP.subs[path]||[]).push(cb);ldbFire(path);return ()=>{}},set(d){return ldbSet(path,d)}}},
  collection(path){return {onSnapshot(cb){const k='c:'+path;(APP.subs[k]=APP.subs[k]||[]).push(cb);ldbFire(k);return ()=>{}}}}};
function ldbVal(path){const d=APP.docs;
  if(path==='race/public')return d?d.public:null;
  if(path==='race/jeff')return d&&d.jeff?{race:d.jeff.race,v:d.jeff.v,ct:d.jeff.ct}:null;
  if(path==='race/orders')return APP.race?APP.orders[APP.race]||null:null;
  if(path==='c:photos')return {docs:[{data:()=>({st:APP.photos})}]};
  if(path==='c:results')return {docs:APP.results.map(r=>({data:()=>r}))};
  return null}
function ldbFire(path){const v=ldbVal(path);(APP.subs[path]||[]).forEach(cb=>{try{cb(path.startsWith('c:')?v:{exists:v!=null,data:()=>v})}catch(e){console.error(e)}})}
function ldbFireRace(){['race/public','race/jeff','race/orders'].forEach(ldbFire)}
async function ldbSet(path,d){
  if(path==='race/orders'){APP.orders[d.race]=d;lsSet('jljn-orders-'+d.race,JSON.stringify(d));ldbFire('race/orders');setTimeout(()=>runTurn('orders',d),0);return}
  if(path==='race/jeffkey'){setTimeout(()=>runTurn('join',d),0);return}
  if(path==='race/rekey'){setTimeout(()=>runTurn('rekey',d),0);return}}
function appBusy(t){APP.busy=t||'';const el=$('appBusy');if(!el)return;el.hidden=!APP.busy;$('appBusyTxt').textContent=APP.busy}
function appErr(e,what){APP.err={what,text:String(e&&e.message||e)};markMenu();openDrawer()}
async function runTurn(kind,doc){const race=doc.race;
  appBusy(kind==='join'?'Starting the race…':kind==='rekey'?'Accepting your new key…':'The referee is running your turn…');
  try{const r=await wcall(kind,{race,doc});
    if(race===APP.race){APP.docs=r.docs;ldbFire('race/public');ldbFire('race/jeff')}
    if(r.docs&&r.docs.public&&r.docs.public.phase==='finished')await closeOut(race)}
  catch(e){S.lvSent=null;if(kind==='orders'&&APP.orders[race]&&APP.orders[race].seq===doc.seq){APP.orders[race]=null;lsSet('jljn-orders-'+race,'');ldbFire('race/orders')}
    appErr(e,kind==='orders'?'The referee could not run your orders':kind==='join'?'The race could not start':'The new key was not accepted')}
  appBusy('');await refreshRaces();renderAll()}
async function closeOut(race){appBusy('Checking the race and updating the Season records…');
  try{const r=await wcall('finish',{race});APP.season=r.html;APP.ach=null;APP.results=await wcall('results');ldbFire('c:results');
    APP.finOf[race]=r.fin;const nw=r.fin.ach.filter(a=>!a.before.length).map(a=>a.name),nr=r.fin.rec.filter(x=>x.new).map(x=>x.title);try{APP.prof=await wcall('profiles')}catch(e){}
    ghSync();
    if(race!==APP.race)APP.note='Race '+race+' is closed out and verified, and the Season records include it.'+(nw.length?' New achievement'+(nw.length>1?'s':'')+': '+nw.join(', ')+'.':'')+(nr.length?' New record'+(nr.length>1?'s':'')+': '+nr.join(', ')+'.':'')}
  catch(e){appErr(e,'The race could not be closed out')}
  appBusy('')}
async function refreshRaces(){try{APP.races=await wcall('races')}catch(e){}renderDrawer()}
// ---------------------------------------------------------------- players and seasons (19 Dec 2026, Jeff's request)
function profCur(){const d=APP.prof;if(!d)return {p:{id:'jeff',name:'Jeff',seasons:[]},s:{id:'main',name:'Season 1'}};
  const p=d.profiles.find(x=>x.id===d.active[0])||d.profiles[0];return {p,s:p.seasons.find(x=>x.id===d.active[1])||p.seasons[0]}}
function profLabel(){const c=profCur();return c.p.name+(c.p.seasons.length>1||c.s.id!=='main'?', '+c.s.name:'')}
// the menu button: names the player once there is more than one, and carries a dot while an update waits
function markMenu(){const b=$('appMenuBtn');if(!b)return;b.textContent=APP.prof&&APP.prof.profiles.length>1||APP.prof&&profCur().p.seasons.length>1?'Races: '+profLabel():'Races';const tk=APP.sync.tok&&(APP.sync.err==='token'||APP.sync.err==='write');b.classList.toggle('dot',!!(APP.update||APP.err||tk));b.title=APP.update?'An app update is ready':tk?'Sync needs a new GitHub token':''}
async function profSwitched(d){APP.prof=d;APP.season=null;APP.ach=null;APP.adding=null;APP.addVal='';APP.addForce=true;APP.confirm=null;
  try{APP.results=await wcall('results');ldbFire('c:results')}catch(e){}
  await refreshRaces();const pick=APP.races.slice().sort((a,b)=>b.created-a.created)[0];await openRace(pick?pick.race:null);markMenu();renderDrawer()}
async function profSet(pid,sid){try{appBusy('Switching…');await profSwitched(await wcall('set_active',{profile:pid,season:sid}))}catch(e){appErr(e,'Could not switch')}appBusy('')}
async function profAdd(kind,name){try{appBusy(kind==='player'?'Adding the player…':'Adding the season…');
    await profSwitched(await wcall(kind==='player'?'add_profile':'add_season',{name}));ghSync()}
  catch(e){APP.addErr=String(e&&e.message||e);APP.addForce=true;renderDrawer()}appBusy('')}
function profHtml(){const c=profCur(),d=APP.prof;if(!d)return '';
  const opt=(v,t,on)=>'<option value="'+esc(v)+'"'+(on?' selected':'')+'>'+esc(t)+'</option>';
  let h='<section><h3>Player and season</h3><div class="row"><select id="apProf" class="apsel" aria-label="Player">'+d.profiles.map(p=>opt(p.id,p.name,p.id===c.p.id)).join('')+'</select>'+
    '<select id="apSeas" class="apsel" aria-label="Season">'+c.p.seasons.map(x=>opt(x.id,x.name+(x.races?' ('+x.races+')':''),x.id===c.s.id)).join('')+'</select></div>';
  if(APP.adding){const pl=APP.adding==='player';
    h+='<div class="note calm"><label for="apAddName">'+(pl?'New player’s name, shown in their races':'New season for '+esc(c.p.name))+'</label>'+
      '<div class="row nw" style="margin-top:6px"><input type="text" class="grow" id="apAddName" maxlength="24" autocomplete="off" value="'+esc(APP.addVal||'')+'" placeholder="'+(pl?'Name':'Season 2')+'">'+
      '<button class="btn add" id="apAddGo">Add</button><button class="btn" id="apAddNo">Cancel</button></div>'+(APP.addErr?'<p class="small err">'+esc(APP.addErr)+'</p>':'')+'</div>'}
  else h+='<div class="row"><button class="btn sm" id="apAddP"'+(APP.busy?' disabled':'')+'>New player</button><button class="btn sm" id="apAddS"'+(APP.busy?' disabled':'')+'>New season</button></div>';
  h+='<p class="small muted">Each player and season keeps its own races, Season records and achievements.</p></section>';return h}
function bindProf(){const pr=$('apProf'),se=$('apSeas');
  if(pr)pr.onchange=()=>{const p=APP.prof.profiles.find(x=>x.id===pr.value);if(p)profSet(p.id,(p.seasons[p.seasons.length-1]||{}).id)};
  if(se)se.onchange=()=>profSet(profCur().p.id,se.value);
  const ap=$('apAddP'),as=$('apAddS');if(ap)ap.onclick=()=>{APP.adding='player';APP.addErr=null;renderDrawer();const i=$('apAddName');if(i)i.focus()};
  if(as)as.onclick=()=>{APP.adding='season';APP.addErr=null;renderDrawer();const i=$('apAddName');if(i)i.focus()};
  const go=$('apAddGo'),no=$('apAddNo'),inp=$('apAddName');
  if(go)go.onclick=()=>{const v=(inp.value||'').trim();APP.addForce=true;if(v)profAdd(APP.adding,v);else renderDrawer()};
  if(inp){inp.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();go.click()}};inp.oninput=()=>{APP.addVal=inp.value}}
  if(no)no.onclick=()=>{APP.adding=null;APP.addErr=null;APP.addVal='';APP.addForce=true;renderDrawer()}}
async function openRace(race){if(race!==APP.race)S.finOpen.clear();APP.race=race;lsSet('jljn-app-race',race||'');
  if(race){try{APP.orders[race]=JSON.parse(lsGet('jljn-orders-'+race)||'null')}catch(e){APP.orders[race]=null}
    APP.docs=await wcall('open_race',{race});
    const p=APP.docs.public;if(p&&p.phase==='finished'&&!(APP.races.find(x=>x.race===race)||{}).finished_out)setTimeout(()=>closeOut(race).then(refreshRaces),0)}
  else APP.docs=null;
  ldbFireRace();renderAll();renderDrawer()}
async function newRace(){APP.confirm=null;closeDrawer();
  try{const id=await wcall('next_race_id',{tag:APP.tag});appBusy('Setting up race '+id+'…');
    await wcall('new_race',{race:id});await refreshRaces();await openRace(id)}
  catch(e){appErr(e,'A new race could not be set up')}
  appBusy('')}
function raceLine(r){const lv=LEVELNAME[r.level]||'';
  if(r.phase==='setup')return 'Not joined yet';
  if(r.phase==='finished'){const w=r.result&&r.result.winner;return (w==='jeff'?'You won':w==='claude'?'The bot won':'Shared win')+(lv?', '+lv+' bot':'')}
  return 'In progress, day '+((r.day||0)+1)+(lv?', '+lv+' bot':'')}
function renderDrawer(){const el=$('appPanel');if(!el||$('appDrawer').hidden)return;
  const ae=document.activeElement;if(ae&&(ae.id==='apAddName'||ae.id==='apTok')&&!APP.addForce)return;APP.addForce=false;   // typing a name: no redraw (photo progress redraws often)
  const running=APP.races.filter(r=>r.phase!=='finished');const dis=APP.ready?'':' disabled';const ph=APP.ph||{};
  const det=(k,t,b)=>'<details class="apdet" data-det="'+k+'"'+(APP.det[k]?' open':'')+'><summary><h3>'+t+'</h3></summary><div class="stack">'+b+'</div></details>';
  let h='<div class="spread" style="align-items:center"><h2>Japanorama</h2><button class="btn" id="apClose">Close</button></div>';
  if(APP.err)h+='<div class="note bad"><b>'+esc(APP.err.what)+'</b><div class="aperr">'+esc(APP.err.text)+'</div><div class="row" style="margin-top:8px"><button class="btn sm" id="apErrCopy">Copy for Claude</button><button class="btn sm" id="apErrOk">Dismiss</button></div></div>';
  if(APP.update)h+='<div class="note"><b>An update is ready.</b> Races in progress carry on after it.<div class="row" style="margin-top:8px"><button class="btn add" id="apUpdate">Update now</button></div></div>';
  if(APP.note)h+='<div class="note calm">'+esc(APP.note)+'<div class="row" style="margin-top:8px"><button class="btn sm" id="apNoteOk">OK</button></div></div>';
  if(!APP.ready)h+='<p class="muted">'+esc(APP.progress||'Loading the referee')+'… The first start takes a while; after that it is quick, and works offline.</p>';
  h+='<section><h3>Races'+(APP.prof&&(APP.prof.profiles.length>1||profCur().p.seasons.length>1)?' of '+esc(profLabel()):'')+'</h3>';
  if(APP.confirm==='new')h+='<div class="note">You have '+running.length+' race'+(running.length===1?'':'s')+' not finished. Start another anyway?<div class="row" style="margin-top:8px"><button class="btn add" id="apNewYes">Start a new race</button><button class="btn" id="apNo">Cancel</button></div></div>';
  else h+='<div><button class="btn primary" id="apNew"'+(APP.ready&&!APP.busy?'':' disabled')+'>New race</button></div>';
  if(!APP.races.length&&APP.ready)h+='<p class="muted">No races yet. Start one, then pick the bot on the race screen.</p>';
  h+=APP.races.slice().sort((a,b)=>b.created-a.created).map(r=>'<div class="aprace'+(r.race===APP.race?' on':'')+'"><button class="open" data-open="'+esc(r.race)+'"><span class="rid">'+esc(r.race)+'</span> <span class="small muted">'+esc(raceLine(r))+'</span></button>'+
    (r.phase!=='finished'?(APP.confirm==='del:'+r.race?'<span class="row nw"><button class="btn sm danger" data-delyes="'+esc(r.race)+'">Delete</button><button class="btn sm" id="apNo">Keep</button></span>':'<button class="xbtn" data-del="'+esc(r.race)+'" aria-label="Delete race '+esc(r.race)+'">'+uico('close')+'</button>'):'')+'</div>').join('');
  // races of this season that came from another device: their replay is here, the race itself is not
  const far=APP.results.filter(r=>!/^j\d+$/.test(r.race)&&r.result&&!APP.races.some(x=>x.race===r.race)).sort((a,b)=>a.created<b.created?1:-1);
  if(far.length)h+=det('far','From other devices ('+far.length+')',far.map(r=>'<div class="aprace"><button class="open" data-far="'+esc(r.race)+'"><span class="rid">'+esc(r.race)+'</span> <span class="small muted">'+esc(raceLine({phase:'finished',result:r.result,level:r.level}))+'. Watch the replay</span></button></div>').join(''));
  h+='</section><section><h3>Records</h3><div class="row"><button class="btn" id="apSeason"'+dis+'>Season records</button><button class="btn" id="apAch"'+dis+'>Achievements</button></div>'+
    '<p class="small muted">'+(profCur().p.id==='jeff'&&profCur().s.id==='main'?'Rebuilt after every race you finish: j1–j24 plus every race finished here or on another connected device.':'Rebuilt after every race '+esc(profCur().p.name)+' finishes in '+esc(profCur().s.name)+', here or on another connected device.')+' Achievements still to earn stay hidden unless you ask to see them.</p></section>';
  h+=ghHtml()+profHtml();
  h+=det('share','Export and import','<div class="row"><button class="btn" id="apExport"'+dis+'>Export</button><label class="btn" style="cursor:pointer">Import<input type="file" class="sr" id="apImport" accept=".txt,.json,text/plain,application/json"></label></div>'+
    '<p class="small muted">Export saves every race finished here, for every player and season, as one file: a backup, or a way to move results without GitHub. Import adds the races of such a file to this device.</p>');
  h+=det('photos','Station photos'+(ph.total?ph.have>=ph.total?': all on this device':': '+Math.floor(100*(ph.have||0)/ph.total)+'%':''),
    '<p>'+(ph.total?(ph.have||0).toLocaleString()+' of '+ph.total.toLocaleString()+' on this device':'')+(ph.run?', downloading…':'')+'</p>'+(ph.err?'<p class="small err">'+esc(ph.err)+'</p>':'')+
    '<div class="row"><button class="btn" id="apPhotos"'+(ph.run||!ph.total||ph.have>=ph.total?' disabled':'')+'>'+(ph.have&&ph.have>=ph.total?'All downloaded':'Download the rest now')+'</button>'+(ph.run?'<button class="btn" id="apPhotosStop">Stop</button>':'')+'</div>'+
    '<p class="small muted">The app downloads every station photo by itself whenever it is online (about 175 MB) and keeps them on this device for offline play.</p>'+
    (APP.persist===true?'<p class="small muted">Storage on this device is protected: the browser will not clear the app’s races or photos to free space.</p>':APP.persist===false?'<p class="small muted">This browser has not protected the app’s storage yet; installing the app (Add to Home screen) usually does. Until then it could clear photos and races if the device runs very low on space.</p>':''));
  h+=det('device','This device','<label class="row">Race names start with <input type="text" id="apTag" value="'+esc(APP.tag)+'" maxlength="3" style="width:4.5em"></label><p class="small muted">Use a different letter on each device (a for the phone, d for the desktop), so their races never share a name.</p>');
  h+='<p class="small muted">App '+esc(APP.version)+'. Places '+OSMTXT+'</p>';
  const top=el.scrollTop;el.innerHTML=h;el.scrollTop=top;bindProf();bindGh();markMenu();el.querySelectorAll('[data-det]').forEach(d=>d.ontoggle=()=>{APP.det[d.dataset.det]=d.open});
  const on=(id,f)=>{const b=$(id);if(b)b.onclick=f};
  on('apClose',closeDrawer);on('apErrOk',()=>{APP.err=null;markMenu();renderDrawer()});on('apNoteOk',()=>{APP.note=null;renderDrawer()});
  on('apErrCopy',()=>{const t=APP.err.what+'\n'+APP.err.text+'\n(app '+APP.version+', race '+(APP.race||'-')+')';try{navigator.clipboard.writeText(t)}catch(e){}});
  on('apNew',()=>{if(running.length){APP.confirm='new';renderDrawer()}else newRace()});on('apNewYes',newRace);on('apNo',()=>{APP.confirm=null;renderDrawer()});
  on('apSeason',openSeason);on('apAch',openAch);on('apPhotos',photosAll);on('apPhotosStop',()=>{if(APP.ph)APP.ph.stop=true});on('apExport',appExport);on('apUpdate',()=>{if(!APP.update)return;
    // the browser holds the switch while the old version is still fetching: stop the photo download (it resumes after the reload)
    if(APP.ph)APP.ph.stop=true;appBusy('Updating…');APP.update.postMessage('skipWaiting');setTimeout(()=>location.reload(),8000)});
  el.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>{openRace(b.dataset.open);closeDrawer()});
  el.querySelectorAll('[data-far]').forEach(b=>b.onclick=()=>{closeDrawer();startReplay(b.dataset.far)});
  el.querySelectorAll('[data-del]').forEach(b=>b.onclick=()=>{APP.confirm='del:'+b.dataset.del;renderDrawer()});
  el.querySelectorAll('[data-delyes]').forEach(b=>b.onclick=async()=>{const r=b.dataset.delyes;APP.confirm=null;try{await wcall('delete_race',{race:r});['seen','draft','orders','lv'].forEach(k=>lsDel('jljn-'+k+'-'+r))}catch(e){appErr(e,'The race could not be deleted')}
    await refreshRaces();if(r===APP.race)openRace(null)});
  const imp=$('apImport');if(imp)imp.onchange=()=>appImport(imp.files&&imp.files[0]);
  const tg=$('apTag');if(tg)tg.onchange=()=>{const v=tg.value.toLowerCase().replace(/[^a-z]/g,'').slice(0,3);if(v){APP.tag=v;lsSet('jljn-app-tag',v);lsSet('jljn-tag-ok',v)}tg.value=APP.tag}}
// every photo the app knows (hosted with the app, or on Commons), downloaded automatically whenever online (Jeff, 19 Dec 2026)
function hostedPhotos(){return Object.keys(APP.photos).filter(k=>APP.photos[k].u.startsWith('photos/')).map(k=>new URL(APP.photos[k].u,location.href).href)}
async function photoCount(){try{const c=await caches.open('jn-photos');const ks=new Set((await c.keys()).map(r=>r.url));const all=hostedPhotos();
    APP.ph=Object.assign(APP.ph||{},{total:all.length,have:all.filter(u=>ks.has(u)).length})}catch(e){}renderDrawer()}
async function photosAll(){const all=hostedPhotos();if(!all.length||(APP.ph&&APP.ph.run))return;let c;try{c=await caches.open('jn-photos')}catch(e){APP.ph.err='This browser does not let the app keep files.';renderDrawer();return}
  const ks=new Set((await c.keys()).map(r=>r.url));const todo=all.filter(u=>!ks.has(u));APP.ph=Object.assign(APP.ph||{},{run:true,stop:false,err:null,have:all.length-todo.length,total:all.length});renderDrawer();
  let i=0,fails=0,last=0;const worker=async()=>{while(i<todo.length&&!APP.ph.stop){const u=todo[i++];try{const r=await fetch(u);if(r.ok){await c.put(u,r);APP.ph.have++}else fails++}catch(e){fails++}
      if(Date.now()-last>400){last=Date.now();renderDrawer()}}};
  await Promise.all([worker(),worker(),worker(),worker()]);
  APP.ph.run=false;APP.ph.err=fails?fails+' photo'+(fails===1?'':'s')+' did not download yet; the app tries again next time it is online.':null;renderDrawer()}
async function photosAuto(){if(!navigator.onLine||!Object.keys(APP.photos).length)return;await photoCount();if(APP.ph&&APP.ph.have<APP.ph.total)photosAll()}
function openDrawer(){$('appDrawer').hidden=false;renderDrawer();const c=$('apClose');if(c)c.focus({preventScroll:true});if(APP.photos&&Object.keys(APP.photos).length&&!(APP.ph&&APP.ph.run))photoCount()}
function closeDrawer(){$('appDrawer').hidden=true}
document.addEventListener('keydown',e=>{if(e.key!=='Escape')return;if(!$('photoBox').hidden)closePhoto();else if(!$('appSeason').hidden)$('appSeason').hidden=true;else if(!$('appDrawer').hidden)closeDrawer()});
async function openAch(){closeDrawer();$('appSeasonTitle').textContent='Achievements';$('appSeasonFrame').title='Achievements';$('appSeasonFrame').srcdoc='';$('appSeason').hidden=false;
  if(!APP.ach){appBusy('Building the Achievements…');try{APP.ach=await wcall('ach_cached')}catch(e){appErr(e,'The Achievements could not be built')}appBusy('')}
  $('appSeasonFrame').srcdoc=ownLook(APP.ach)}
async function openSeason(){closeDrawer();$('appSeasonTitle').textContent='Season records';$('appSeasonFrame').title='Season records';const ov=$('appSeason');ov.hidden=false;
  if(!APP.season){appBusy('Building the Season records…');try{APP.season=await wcall('season_cached')}catch(e){appErr(e,'The Season records could not be built')}appBusy('')}
  $('appSeasonFrame').srcdoc=ownLook(APP.season)}
// the Season records and Achievements pages ask Google for their fonts; inside the app they get its bundled ones, and its colours
function ownLook(h){if(!h)return '';const u=f=>new URL('fonts/'+f,location.href).href,face=(n,w,f)=>'@font-face{font-family:"'+n+'";font-weight:'+w+';font-display:swap;src:url('+u(f)+') format("woff2")}';
  const css='<style>'+face('Zen Kaku Gothic New','900','zen-900.woff2')+face('Zen Kaku Gothic New','400 700','zen-700.woff2')+face('Instrument Sans','400 700','instrument-var.woff2')+[400,500,600].map(w=>face('IBM Plex Mono',w,'plexmono-'+w+'.woff2')).join('')+
    ':root{--bg:#E6EBEF;--panel2:#F3F6F8;--ink:#131820;--muted:#566070;--line:#D3DAE1}</style>';
  return h.replace(/<link[^>]+fonts\.(googleapis|gstatic)\.com[^>]*>\s*/g,'').replace('</style>',()=>'</style>'+css)}
async function appExport(){try{appBusy('Gathering your results…');const doc=await wcall('export_results',{device:APP.tag});appBusy('');
    if(!doc.races.length){APP.note='No races finished on this device yet, so there is nothing to export.';renderDrawer();return}
    const name='japanorama-'+APP.tag+'-'+new Date().toISOString().slice(0,10)+'.txt';const blob=new Blob([JSON.stringify(doc)],{type:'text/plain'});
    const file=new File([blob],name,{type:'text/plain'});
    if(navigator.canShare&&navigator.canShare({files:[file]})){try{await navigator.share({files:[file],title:name});return}catch(e){if(e&&e.name==='AbortError')return}}
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.appendChild(a);a.click();a.remove();
    APP.note='Saved '+name+' ('+doc.races.length+' race'+(doc.races.length===1?'':'s')+').';renderDrawer()}
  catch(e){appBusy('');appErr(e,'The export failed')}}
async function appImport(f){if(!f)return;try{appBusy('Importing…');const doc=JSON.parse(await f.text());const r=await wcall('import_results',{doc});
    ghSync();if(r.html){APP.season=r.html;APP.ach=null}if(r.profiles){APP.prof=r.profiles;markMenu()}APP.results=await wcall('results');ldbFire('c:results');
    APP.note=r.added.length?'Imported '+r.added.join(', ')+'. The Season records include them now.':'Nothing new in that file: this device already has every race in it.'}
  catch(e){appErr(e,'That file could not be imported')}appBusy('');renderDrawer()}
function appNoRaceHtml(){if(!APP.ready)return '<h2>Loading the referee…</h2><p class="muted" style="margin-top:4px">'+esc(APP.progress?APP.progress+'. ':'')+'The first start takes a while; after that it is quick and works offline.</p>';
  return '<h2>No race open</h2><p class="muted" style="margin-top:4px">Start a new race, or open one from Races.</p><div class="act"><button class="btn primary" id="apNoRaceNew">New race</button><button class="btn" id="apNoRaceList">Races</button></div>'}
function bindAppNoRace(){const a=$('apNoRaceNew');if(a)a.onclick=newRace;const b=$('apNoRaceList');if(b)b.onclick=openDrawer}
async function appInit(){
  APP.tag=lsGet('jljn-app-tag')||(/Android/i.test(navigator.userAgent)?'a':'d');
  $('appMenuBtn').onclick=openDrawer;$('appDrawer').onclick=e=>{if(e.target.id==='appDrawer')closeDrawer()};
  $('appSeasonClose').onclick=()=>{$('appSeason').hidden=true};
  try{if(navigator.storage&&navigator.storage.persist)navigator.storage.persist().then(v=>{APP.persist=v;renderDrawer()})}catch(e){}
  window.addEventListener('online',()=>{if(APP.photos)photosAuto()});
  if('serviceWorker' in navigator){try{const reg=await navigator.serviceWorker.register('sw.js');
      const seen=w=>{if(w&&navigator.serviceWorker.controller){APP.update=w;markMenu();renderDrawer()}};
      seen(reg.waiting);reg.addEventListener('updatefound',()=>{const w=reg.installing;if(w)w.addEventListener('statechange',()=>{if(w.state==='installed')seen(w)})});
      let rl=false;navigator.serviceWorker.addEventListener('controllerchange',()=>{if(!rl&&APP.update){rl=true;location.reload()}})}catch(e){}}
  const plc=fetch('places.json').then(r=>r.json()).then(j=>{PLC=j}).catch(()=>{});     // the real places near each station (rules 25)
  fetch('photos.json').then(r=>r.json()).then(P=>{setTimeout(photosAuto,4000);const m={};for(const k in P){const x=P[k];m[k]={u:x[8]?'photos/st'+k+'.jpg':'https://commons.wikimedia.org/wiki/Special:FilePath/'+encodeURIComponent(x[0])+'?width=640',
      src:'https://commons.wikimedia.org/wiki/File:'+encodeURIComponent(x[0]),by:x[1],lic:x[2],licurl:x[3],kind:x[4],title:x[5],w:x[6],h:x[7]}}APP.photos=m;ldbFire('c:photos')}).catch(()=>{});
  APP.worker=new Worker('worker.js');
  APP.worker.onmessage=e=>{const m=e.data;if(m.progress){APP.progress=m.progress;renderAll();renderDrawer();return}
    const p=APP.pending[m.id];if(!p)return;delete APP.pending[m.id];m.ok?p.res(m.result):p.rej(new Error(m.error))};
  APP.worker.onerror=e=>appErr(e.message||e,'The referee stopped');
  try{await wcall('init');APP.ready=true;try{APP.prof=await wcall('profiles')}catch(e){}markMenu();APP.results=await wcall('results');ldbFire('c:results');await refreshRaces();await plc;
    const last=lsGet('jljn-app-race');const pick=APP.races.find(r=>r.race===last)||APP.races.slice().sort((a,b)=>b.created-a.created)[0];
    await openRace(pick?pick.race:null);setTimeout(ghSync,800)}
  catch(e){appErr(e,'The referee could not start')}
  renderAll()}
async function boot(){initMap();renderAll();
  const db=LDB;S.db=db;
  db.doc('race/public').onSnapshot(s=>{S.pub=s.exists?scrubPub(s.data()):null;onPub()});
  db.doc('race/jeff').onSnapshot(s=>{loadJeff(s.exists?s.data():null)});
  db.doc('race/orders').onSnapshot(async s=>{S.ordersDoc=s.exists?s.data():null;await readSent();renderAll()});
  db.collection('photos').onSnapshot(q=>{const m={};(q&&q.docs?q.docs:[]).forEach(d=>{const x=d.data();if(x&&x.st)Object.assign(m,x.st)});S.photos=m;renderDecideInner();renderSide()});
  db.collection('results').onSnapshot(q=>{S.results=(q&&q.docs?q.docs:[]).map(d=>d.data()).filter(r=>r&&r.race&&r.teams);renderSide();if(S.pub&&S.pub.phase==='finished')renderDecideInner()});
  appInit()}
async function onPub(){const p=S.pub;if(!p||p.race!==S.race){lpStop();S.lvDone=S.lvSent=null}if(p&&p.race!==S.race){S.race=p.race;S.key=null;S.V=null;S.plan=[];S.planT=null;S.sentNote=null;S.joinNote=null;
    S.keyB64=lsGet('jljn-key-'+p.race);if(S.keyB64){try{S.key=await aesKey(a2b(S.keyB64))}catch(e){S.key=null}}}
  await decryptView()}
// race/jeff holds either the ciphertext itself (ct, before 19 Nov 2026) or the id of an uploaded file holding it (asset)
let jeffTok=0;
async function loadJeff(d){const tok=++jeffTok;
  if(d&&!d.ct&&d.asset){try{const r=await fetch('/_blob/'+encodeURIComponent(d.asset));if(!r.ok)throw new Error('HTTP '+r.status);
      const f=await r.json();d=Object.assign({},d,{ct:f.ct||null})}
    catch(e){d=Object.assign({},d,{ct:null,fetchErr:true})}}
  if(tok!==jeffTok)return;S.jraw=d;decryptView()}
async function decryptView(){S.decErr=null;const j=S.jraw,mine=!!(j&&j.ct&&S.race&&(!j.race||j.race===S.race));
  if(j&&j.fetchErr&&S.race&&(!j.race||j.race===S.race)){S.V=null;S.decErr='Your private view could not be loaded. Reload the page.';renderAll();return}
  if(mine&&S.key){try{const v=await aesDec(S.key,j.ct,'JLJN|'+S.race+'|jeffdoc');if(v.race===S.race||v.me==='jeff')S.V=v}
    catch(e){S.V=null;S.decErr=lsGet('jljn-rekey-'+S.race)?'Your new key is being accepted. If this stays, reload the app.':
      'Your race key does not open your private view. Paste your recovery code under Recovery code below, or make a new key there.'}
    if(S.V&&lsGet('jljn-rekey-'+S.race)){lsSet('jljn-rekey-'+S.race,'');S.joinNote='New key accepted. Keep the recovery code somewhere safe.'}}
  else if(mine&&!S.key){S.V=null;S.decErr='No key on this device. Under Recovery code below, paste your code or make a new key.'}
  else if(!mine)S.V=null;
  const pkSig=S.V&&S.V.need==='pick'&&S.V.pick?JSON.stringify(S.V.pick.drawn):'';
  // a new decision clears what was drafted for the last one, also when it comes at the same minute (a plan that ended or broke at
  // once would otherwise still sit there, already used); orders the referee rejected stay, to be corrected
  const again=!!S.V&&S.planT===S.V.t&&S.needSeen===S.V.need&&S.oseqSeen!==(S.V.oseq||0)&&!(S.V.errors||[]).length;
  if(S.V&&(S.planT!==S.V.t||S.needSeen!==S.V.need||S.pickSig!==pkSig||again)){const keepDraft=S.planT===S.V.t&&S.V.need==='plan'&&S.needSeen!=='plan';if(!keepDraft)S.plan=[];S.sentNote=null;S.editSent=false;S.vote=[];S.keep=[];S.disc=[];S.respond=null;S.choose=null;S.routeRes=null;S.preview=null;S.selC=null;S.selH=null;S.reachHtml='';S.dest=null;S.destTxt='';S.fresh=true;
    if(S.V.need==='plan'&&S.V.plan&&S.V.plan.length)S.keepPlanOffer=true;else S.keepPlanOffer=false}
  if(S.V){S.planT=S.V.t;S.needSeen=S.V.need;S.pickSig=pkSig;S.oseqSeen=S.V.oseq||0}
  const first=S.V&&S.view!==S.race;if(first){S.view=S.race;const m=ME0();if(m)centerOn(m.at,700)}
  const fresh=S.fresh;S.fresh=false;if(fresh){loadDraft();lpStart()}if(fresh&&S.V&&ME0()){const m=ME0();S.addTab=m.unlocked.includes(spref(m.at))?'travel':'chal';S.stripFor=null}
  if(!first&&S.V&&ME()&&!tvOn()){const m=ME();const x=SX(m.at),y=SY(m.at);if(x<VIEW.x||x>VIEW.x+VIEW.w||y<VIEW.y||y>VIEW.y+VIEW.h)setView({cx:x,cy:y,w:VIEW.w})}
  renderAll();if(fresh&&S.seenOne){const b=isWide()?0:document.querySelector('.brandrow').offsetHeight;window.scrollTo(0,b)}if(fresh)S.seenOne=true}

// what you have drafted but not sent (plan, vote, card choice) survives a reload: phones close apps in the background
function draftKey(){return 'jljn-draft-'+S.race}
function saveDraft(){if(!S.V||!S.race||S.fresh)return;const d=S.plan.length||S.vote.length||S.keep.length||S.disc.length?JSON.stringify({t:S.V.t,need:S.V.need,o:S.V.oseq||0,d:C.DATA_SHA,plan:S.plan,vote:S.vote,keep:S.keep,disc:S.disc}):'';
  if(d!==S.draftSaved){S.draftSaved=d;lsSet(draftKey(),d)}}
function loadDraft(){S.draftSaved=undefined;let d=null;try{d=JSON.parse(lsGet(draftKey())||'null')}catch(e){}if(!d||!S.V||d.t!==S.V.t||d.need!==S.V.need||d.o!==(S.V.oseq||0)||d.d!==C.DATA_SHA||!Array.isArray(d.plan))return;
  if(!S.plan.length)S.plan=d.plan;if(S.V.need==='vote')S.vote=(d.vote||[]).filter(c=>S.pub.board.includes(c));if(S.V.need==='pick'&&S.V.pick){S.keep=(d.keep||[]).filter(c=>S.V.pick.drawn.includes(c));S.disc=d.disc||[]}}

// ---------------------------------------------------------------- actions
async function joinRace(level){const p=S.pub;if(!p||p.phase!=='setup'||!S.db)return;
  try{const K=crypto.getRandomValues(new Uint8Array(32)),E=crypto.getRandomValues(new Uint8Array(32));
    const pick=p.level==='choose'?(LEVELS.some(x=>x[0]===level)?level:'medium'):p.level;
    const blob=await rsaEnc(p.pubkey,JSON.stringify({k:b2a(K),e:b2a(E),race:p.race,level:pick}));
    S.keyB64=b2a(K);lsSet('jljn-key-'+p.race,S.keyB64);S.key=await aesKey(K);
    await S.db.doc('race/jeffkey').set({race:p.race,blob,at:Date.now()});
    S.joinNote='Joined against the '+LEVELNAME[pick]+' bot. Your recovery code is under Recovery code, below the map tools.'}
  catch(e){S.joinNote='Could not join: '+(e&&e.message||e)}renderAll()}
// lost key: make a new one, sealed to the referee's public key; Claude runs `ref.py rekey`, which is logged and counted
async function reissueKey(){const p=S.pub;if(!p||p.phase!=='running'||!S.db)return;
  try{const K=crypto.getRandomValues(new Uint8Array(32));const blob=await rsaEnc(p.pubkey,JSON.stringify({k:b2a(K),race:p.race,rekey:true}));
    await S.db.doc('race/rekey').set({race:p.race,blob,at:Date.now()});
    S.keyB64=b2a(K);lsSet('jljn-key-'+p.race,S.keyB64);lsSet('jljn-rekey-'+p.race,'1');S.key=await aesKey(K);S.V=null;S.askRekey=false;
    S.joinNote='New key made and accepted. Copy the recovery code above somewhere safe.';await decryptView()}
  catch(e){S.joinNote='Could not make a new key: '+(e&&e.message||e);renderAll()}}
async function restoreKey(code){try{const raw=a2b(code);if(raw.length!==32)throw new Error('a recovery code is 44 characters');
    S.key=await aesKey(raw);S.keyB64=code.trim();lsSet('jljn-key-'+S.race,S.keyB64);S.joinNote='Key restored.';await decryptView()}
  catch(e){S.joinNote='That code did not work: '+(e&&e.message||e);renderAll()}}
// a plan drafted while a card choice / vote / response is open can go with it; the referee starts it right after
// the open card choice / vote / response, as already sent or as chosen on screen (null if not complete)
function decisionBody(){const V=S.V;if(!V||!myTurn()||V.need==='plan')return null;
  if(ordersSent()&&!S.editSent&&S.sentBody){const b=S.sentBody,o={};['keep','discard','vote','respond','choose'].forEach(k=>{if(k in b)o[k]=b[k]});return Object.keys(o).length?o:null}
  if(V.need==='pick'){const pk=V.pick;const n=Math.min(pk.n,pk.drawn.length);const pool=ME().hand.concat(S.keep).filter(c=>!S.disc.includes(c));
    return S.keep.length===n&&pool.length<=C.HAND_MAX?{keep:S.keep.slice(),discard:S.disc.slice()}:null}
  if(V.need==='vote'){const n=Math.min(C.VOTES,S.pub.board.length);return S.vote.length===n?{vote:S.vote.slice()}:null}
  if(V.need==='respond'){if(S.respond===null||S.respond===undefined||(S.respond&&ctype(S.respond).id==='divine'&&!S.choose))return null;
    return S.respond?Object.assign({respond:S.respond},S.choose?{choose:S.choose}:{}):{respond:null}}
  return null}
function wakeT(V){return V&&V.need==='vote'?V.t+((ME()||{}).debt||0)+lateExtra():0}
// where and when a plan sent with this card choice / vote / response starts: at your next plan, once you are free again;
// null if your current plan still has steps after the ride, attempt or wait you are in (then the draft is not used)
function draftFrom(V){const me=ME();if(!V||!me||V.need==='plan')return null;const w=me.where||{};const busy=['ride','chal','wait'].includes(w.mode);
  if((V.plan||[]).length-(busy?1:0)>0)return null;
  if(V.need==='vote'){const t=wakeT(V);return {at:me.at,t,ready:Math.max(V.ready,t),unc:false,how:'when your day begins, at '+hm(t)}}
  if(w.mode==='ride'&&w.to!=null)return {at:w.to,t:w.arr,ready:w.arr+ST[w.to][8],unc:false,how:'when you arrive at '+sn(w.to)+', at '+hm(w.arr)};
  if(w.mode==='chal')return {at:me.at,t:V.t,ready:V.t,unc:true,how:'when your attempt ends (time unknown, so trains just after now may be missed)'};
  if(w.mode==='wait'){const u=Math.max(V.t,(V.plan[0]||{}).until||V.t);return {at:me.at,t:u,ready:Math.max(V.ready,u),unc:false,how:'when your wait ends, at '+hm(u)}}
  return {at:me.at,t:Math.max(V.t,V.ready),ready:Math.max(V.ready,V.t),unc:false,how:'right after this'}}
// a challenge the team votes to remove may be gone after the vote, so a plan that attempts one never goes with the vote
function draftClash(){const V=S.V;if(!V||V.need!=='vote')return [];const b=decisionBody();const v=(b&&b.vote)||S.vote||[];
  return [...new Set(S.plan.filter(st=>st.op==='chal'&&v.includes(st.c)).map(st=>st.c))]}
function clashMsg(cs){return 'Your drafted plan attempts '+cs.map(c=>'“'+(CH[c]?CH[c].name:c)+'”').join(' and ')+', which you are voting to remove. It could be gone after the vote, so the plan can’t go with your vote: change the vote or the plan, or send the plan when your day begins.'}
function draftOk(){return !!(S.V&&S.V.need!=='plan'&&S.plan.length&&S.proj&&!S.proj.errs.length&&!draftClash().length&&draftFrom(S.V))}
const LEFT_MSG='You still have steps left in your current plan after what you are doing now, so a drafted plan can’t go with this. Send it when you are asked for a plan.';
function withDraft(body){if(draftOk()&&S.sendDraft!==false)body.plan_next=S.plan.slice();return body}
function draftLine(){if(!S.V||S.V.need==='plan')return '';const p=(t,k)=>'<p class="small '+k+'" style="margin-top:10px">'+t+'</p>';
  if(!S.plan.length)return draftFrom(S.V)?p('Plan your next step below first and it goes along with this.','muted'):'';
  if(!draftFrom(S.V))return p(esc(LEFT_MSG),'err');
  const cl=draftClash();if(cl.length)return p(esc(clashMsg(cl)),'err');
  if(!draftOk())return p('Your next plan has a problem (see it below), so it will not be sent with this.','err');
  return '<label class="row nw" style="margin-top:12px;align-items:flex-start"><input type="checkbox" id="draftChk" style="flex:none;margin-top:2px"'+(S.sendDraft!==false?' checked':'')+'> <span>Send my next plan too ('+S.plan.length+' step'+(S.plan.length===1?'':'s')+'). It starts '+esc(draftFrom(S.V).how)+'.</span></label>'+(S.sendDraft!==false?spendHtml(S.plan):'')}
function bindDraft(){const c=$('draftChk');if(c)c.onchange=()=>{S.sendDraft=c.checked;renderDecide()}}
async function readSent(){const o=S.ordersDoc;S.sentBody=null;
  if(o&&S.key&&o.race===S.race){try{S.sentBody=await aesDec(S.key,o.blob,'JLJN|'+S.race+'|orders')}catch(e){S.sentBody=null}}}
function sentSummary(){const b=S.sentBody;if(!b)return '';const s=sentSummary0();
  return b.plan_next&&b.plan_next.length?s+' Then your drafted plan ('+b.plan_next.length+' step'+(b.plan_next.length===1?'':'s')+') starts.':s}
function sentSummary0(){const b=S.sentBody;if(!b)return '';const V=S.V;
  if(b.keep){const k=b.keep.length?b.keep.map(cname).join(', '):'nothing';return 'Keep '+k+(b.discard&&b.discard.length?'; discard '+b.discard.map(cname).join(', '):'')+'.'}
  if(b.live)return ({go:'Carry on.',move:'Move on.',auto:'Run until it’s done.',stop:'Stop here.'})[b.live]||'';
  if(b.vote)return 'Vote to remove: '+b.vote.map(c=>CH[c]?CH[c].name:c).join('; ')+'.';
  if('respond' in b&&V&&V.need==='respond')return b.respond?'Play '+cname(b.respond)+(b.choose&&CH[b.choose]?' (choose “'+CH[b.choose].name+'”)':'')+'.':'No response.';
  if(b.plan){if(b.keep_plan)return 'Keep the rest of your current plan.';const sp=spendList(b.plan);if(sp.length)return sentPlanTxt(b.plan)+' Spends: '+sp.join(', ')+'.';return b.plan.length?b.plan.length+' step'+(b.plan.length===1?'':'s')+': '+b.plan.slice(0,4).map(st=>{try{return stepText(st)}catch(e){return st.op}}).join(' · ')+(b.plan.length>4?' …':''):'An empty plan.'}
  return ''}
function sentPlanTxt(pl){return pl.length+' step'+(pl.length===1?'':'s')+': '+pl.slice(0,4).map(st=>{try{return stepText(st)}catch(e){return st.op}}).join(' · ')+(pl.length>4?' …':'')}
function ordersSent(){const o=S.ordersDoc;return !!(o&&o.race===S.race&&S.V&&o.t===S.V.t&&o.seq>(S.V.oseq||0))}
async function send(body){if(!myTurn()||!S.key||S.sending)return;S.sending=true;markSeen();if(body.live){S.lvSent=S.race+'|'+S.V.t+'|'+(S.V.oseq||0);S.lvSentB=body}renderAll();
  try{const seq=Math.max(S.V.oseq||0,(S.ordersDoc&&S.ordersDoc.race===S.race&&S.ordersDoc.seq)||0)+1;
    const full=Object.assign({seq,t:S.V.t,race:S.race},body);
    const blob=await aesEnc(S.key,full,'JLJN|'+S.race+'|orders');
    await S.db.doc('race/orders').set({race:S.race,seq,blob,t:S.V.t,at:Date.now()});
    S.sentNote=null;S.editSent=false;S.planReopened=false}
  catch(e){S.sentNote='Sending failed: '+(e&&e.code||e&&e.message||e);S.lvSent=null}
  S.sending=false;renderAll()}
