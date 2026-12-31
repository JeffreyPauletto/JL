// ---------------------------------------------------------------- saves on GitHub (31 Dec 2026, Jeff's request)
// Finished races, players and seasons go to the `saves` branch of the app's own repo, so the phone and the desktop show the same
// season. One file per finished race (races/<race>.json, written once) and profiles.json (only ever added to): whatever one side
// lacks is copied over. Each device needs its own GitHub token, kept in this browser. Without a network everything waits.
const GH={api:'https://api.github.com/repos/JeffreyPauletto/JL',branch:'saves',repo:'JL',
  // a form filled in except for the repository, which GitHub leaves to the owner to choose
  form:'https://github.com/settings/personal-access-tokens/new?name=Japanorama&description='+encodeURIComponent('Lets the Japanorama app save finished races to the JL repo')+'&target_name=JeffreyPauletto&expires_in=366&contents=write'};
const ghObj=k=>{try{return JSON.parse(lsGet(k)||'null')||{}}catch(e){return {}}};
// known: race -> the saved file's id when it is the same race as here, '!'+id when it is another race of that name
APP.sync=Object.assign({known:{},prof:{},at:0,n:0},ghObj('jljn-gh-state'),{tok:lsGet('jljn-gh-token')||'',run:false,again:false,err:null,wait:0,got:[],form:false,val:''});
function ghKeep(){const y=APP.sync;lsSet('jljn-gh-state',JSON.stringify({known:y.known,prof:y.prof,at:y.at,n:y.n}))}
function ghDev(){let d=lsGet('jljn-dev');if(!d){d=[...crypto.getRandomValues(new Uint8Array(6))].map(x=>x.toString(16).padStart(2,'0')).join('');lsSet('jljn-dev',d)}return d}
function ghErr(kind,text){const e=new Error(text||kind);e.kind=kind;return e}
async function ghFetch(path,o){o=o||{};const c=new AbortController(),tm=setTimeout(()=>c.abort(),60000);
  try{const h={Authorization:'Bearer '+(o.tok||APP.sync.tok),Accept:'application/vnd.github.'+(o.raw?'raw+json':'json')};if(o.body)h['Content-Type']='application/json';
    const r=await fetch(GH.api+path,{method:o.body?(o.method||'PUT'):'GET',cache:'no-store',signal:c.signal,headers:h,body:o.body?JSON.stringify(o.body):undefined}),t=await r.text();
    if(r.ok)return JSON.parse(t);
    let m='';try{m=JSON.parse(t).message||''}catch(e){}
    if(r.status===401)throw ghErr('token');
    if(r.status===429||/rate limit/i.test(m))throw ghErr('busy');
    if(r.status===409)throw ghErr(/expected/i.test(m)?'moved':'clash',m);    // the branch moved under this save, or the file did
    if(r.status===422)throw ghErr('clash',m);                               // the file is there already
    if(r.status===403||(r.status===404&&o.body))throw ghErr('write');
    if(r.status===404)throw ghErr('missing');
    throw ghErr('other','GitHub answered '+r.status+(m?': '+m:''))}
  catch(e){throw e.kind?e:ghErr(e instanceof SyntaxError?'other':'net',e instanceof SyntaxError?'GitHub’s answer could not be read':'')}
  finally{clearTimeout(tm)}}
const ghPut=(path,doc,msg,sha)=>ghFetch('/contents/'+path,{body:Object.assign({message:msg,branch:GH.branch,content:b2a(new TextEncoder().encode(JSON.stringify(doc)))},sha?{sha}:{})}).then(r=>r.content.sha);
// two devices saving in the same second: GitHub refuses the later one, which simply tries again
async function ghTry(f){for(let i=0;;i++){try{return await f()}catch(e){if(e.kind!=='moved'||i>4)throw e;await new Promise(r=>setTimeout(r,600*(i+1)))}}}
const ghKeys=L=>new Set((L||[]).flatMap(p=>[p.id,...(p.seasons||[]).map(s=>p.id+'/'+s.id)]));
async function ghWaiting(){const y=APP.sync;try{const l=await wcall('sync_list');y.wait=l.races.filter(r=>!y.known[r]).length}catch(e){}renderDrawer()}
async function ghSync(){const y=APP.sync;if(!y.tok||!APP.ready)return;if(y.run){y.again=true;return}
  if(!navigator.onLine)return ghWaiting();
  y.run=true;y.err=null;renderDrawer();
  try{let n=0;do{if(n)await new Promise(r=>setTimeout(r,800*n));y.again=false;await ghRound()}while(y.again&&++n<5)}
  catch(e){y.err=e.kind||'other';y.why=e.kind==='other'?e.message:e.kind?'':String(e.message||e)}
  y.run=false;ghKeep();await ghWaiting();markMenu()}
async function ghRound(){const y=APP.sync,rem={};let ps=null;
  for(const x of (await ghFetch('/git/trees/'+GH.branch+'?recursive=1')).tree){const m=/^races\/([a-z0-9]+)\.json$/i.exec(x.path);if(m)rem[m[1]]=x.sha;else if(x.path==='profiles.json')ps=x.sha}
  let loc=await wcall('sync_list');const here=new Set(loc.races),live=new Set(loc.open);
  // down: races this device does not have, or has not compared with the saved file yet
  const need=Object.keys(rem).filter(r=>here.has(r)?y.known[r]!==rem[r]&&y.known[r]!=='!'+rem[r]:!(live.has(r)&&y.known[r]==='!'+rem[r])),docs=[];
  let i=0;const one=async()=>{while(i<need.length){const r=need[i++];docs.push(Object.assign(await ghFetch('/git/blobs/'+rem[r],{raw:true}),{race:r}))}};
  await Promise.all([one(),one(),one(),one()]);
  let pl=y.prof.sha===ps?y.prof.list:null;if(ps&&!pl)pl=(await ghFetch('/git/blobs/'+ps,{raw:true})).profiles||[];
  const mine=ghKeys(loc.profiles),news=[...ghKeys(pl)].some(k=>!mine.has(k));let plist=loc.profiles;
  if(docs.length||news){const r=await wcall('sync_add',{saves:docs,plist:pl});plist=r.plist;
    need.forEach(x=>{y.known[x]=(r.clash.includes(x)?'!':'')+rem[x]});
    if(r.added.length||news){APP.prof=r.profiles;APP.season=APP.ach=null;APP.results=await wcall('results');ldbFire('c:results');markMenu();APP.races=await wcall('races')}
    if(r.added.length)y.got=r.added;ghTag(docs,Object.keys(rem))}
  // up: what only this device has
  loc=await wcall('sync_list');
  for(const r of loc.races){if(rem[r])continue;const d=await wcall('sync_get',{race:r});d.dev=ghDev();d.saved=new Date().toISOString().slice(0,19)+'Z';
    try{y.known[r]=rem[r]=await ghTry(()=>ghPut('races/'+r+'.json',d,'Race '+r+': '+d.pname+', '+d.sname))}
    catch(e){if(e.kind!=='clash')throw e;y.again=true;break}}          // another device saved a race of that name meanwhile: compare them next round
  const has=ghKeys(pl);if([...ghKeys(plist)].some(k=>!has.has(k))){
    try{ps=await ghTry(()=>ghPut('profiles.json',{app:'japanorama-saves',v:1,profiles:plist},'Players and seasons',ps));pl=plist}catch(e){if(e.kind!=='clash')throw e;y.again=true}}
  y.prof={sha:ps,list:pl};y.at=Date.now();y.n=Object.keys(rem).length;ghKeep()}
// two devices that name their races with the same letter would sooner or later both have an a7: this one takes a free letter
function ghTag(docs,all){const me=ghDev(),T=r=>r.replace(/\d+$/,'');if(lsGet('jljn-tag-ok')===APP.tag||!docs.some(d=>T(d.race)===APP.tag&&d.dev&&d.dev!==me))return;
  const used=new Set(all.map(T).concat('j',APP.tag)),v=[...'abcdefghiklmnopqrstuvwxyz'].find(c=>!used.has(c));if(!v)return;
  APP.note='Your other device also starts its race names with '+APP.tag+', so new races here now start with '+v+'.';APP.tag=v;lsSet('jljn-app-tag',v)}
async function ghConnect(v){const y=APP.sync;y.val=v=v.replace(/\s+/g,'');y.bad=null;
  if(!v)return;if(!/^github_pat_\w{20,}$/.test(v)){y.bad=/^gh[a-z]_/.test(v)?'That token opens all your repositories. Make a fine-grained one with the link above, for JL only.':'That does not look like a fine-grained token: it starts with github_pat_.';APP.addForce=true;return renderDrawer()}
  if(!navigator.onLine){y.bad='This device is offline. Connect when it is online.';APP.addForce=true;return renderDrawer()}
  y.run=true;APP.addForce=true;renderDrawer();
  // may it write? an unattached blob leaves nothing in the repo's history
  try{await ghFetch('/git/blobs',{tok:v,method:'POST',body:{content:'Japanorama'}})}
  catch(e){y.run=false;y.bad=e.kind==='token'?'GitHub does not know this token. Copy it again, or make a new one.':e.kind==='write'?'This token cannot save to JL. When making it, choose Only select repositories, then JL, and leave Contents on Read and write.':ghWhy(e.kind,e.message);APP.addForce=true;return renderDrawer()}
  y.run=false;y.tok=v;y.val='';y.form=false;y.err=null;lsSet('jljn-gh-token',v);APP.addForce=true;await ghSync()}
function ghOff(){const y=APP.sync;y.tok='';y.err=null;y.form=false;y.got=[];y.known={};y.prof={};y.at=0;lsDel('jljn-gh-token');lsDel('jljn-gh-state');markMenu();renderDrawer()}
const ghWhy=(k,m)=>k==='net'?'GitHub could not be reached. The app tries again by itself.':k==='busy'||k==='moved'?'GitHub asks to wait a while. The app tries again later.':k==='missing'?'The saves branch is missing from the JL repo.':m||'Something went wrong.';
const ghAgo=t=>{const m=Math.round((Date.now()-t)/60000);return m<1?'just now':m<60?m+' min ago':m<1440?Math.round(m/60)+' h ago':new Date(t).toLocaleDateString(undefined,{day:'numeric',month:'short'})};
function ghHtml(){const y=APP.sync,nr=n=>n+' race'+(n===1?'':'s'),dis=APP.ready&&!y.run?'':' disabled';let h='<section id="apSync"><h3>Sync between devices</h3>';
  if(y.tok&&y.err!=='token'&&y.err!=='write'){const cl=Object.keys(y.known).filter(r=>y.known[r][0]==='!');
    h+='<p>'+(y.run?'Syncing…':y.err?esc(ghWhy(y.err,y.why)):!y.at?'Connected.':y.wait?nr(y.wait)+' still to save. '+(navigator.onLine?'':'It happens when this device is online.'):'Up to date: '+nr(y.n)+' saved on GitHub, last checked '+ghAgo(y.at)+'.')+'</p>'+
      (y.got.length?'<p class="small muted">New from your other device: '+esc(y.got.join(', '))+'.</p>':'')+
      (cl.length?'<p class="small err">'+esc(cl.join(', '))+': another device saved a different race under '+(cl.length>1?'these names':'this name')+', so '+(cl.length>1?'the ones':'the one')+' here stay'+(cl.length>1?'':'s')+' on this device only.</p>':'')+
      '<div class="row"><button class="btn" id="apSyncGo"'+dis+'>Sync now</button><button class="btn" id="apSyncOff"'+dis+'>Disconnect</button></div>'+
      '<p class="small muted">Finished races, records, achievements, players and seasons are shared with every connected device. A race in progress stays on the device it was started on.</p>';
    return h+'</section>'}
  if(y.tok)h+='<div class="note bad">'+(y.err==='token'?'The GitHub token has expired or was removed. Make a new one to go on syncing.':'This token can no longer save to JL. Make a new one.')+' Nothing is lost: your races wait here.</div>';
  if(!y.form&&!y.tok)return h+'<p class="small muted">Keep the same records and achievements on your phone and desktop. Finished races are saved to your JL repo on GitHub. Set it up once on each device.</p><div class="row"><button class="btn" id="apSyncOn"'+dis+'>Connect this device</button></div></section>';
  return h+'<ol class="howto"><li><a class="lnk" href="'+esc(GH.form)+'" target="_blank" rel="noopener">Open GitHub’s token form</a>. It is filled in except for the repository.</li><li>Under Repository access, pick Only select repositories, then JL.</li><li>Press Generate token, copy it, and paste it here.</li></ol>'+
    '<div class="row nw"><input type="password" class="grow" id="apTok" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="GitHub token" placeholder="github_pat_…" value="'+esc(y.val)+'"><button class="btn add" id="apTokGo"'+dis+'>'+(y.run?'Checking…':'Connect')+'</button></div>'+(y.bad?'<p class="small err" role="alert">'+esc(y.bad)+'</p>':'')+
    '<p class="small muted">The token stays in this browser. Whoever has it can change the JL repo, so do not share it. JL is public, so saved races and player names can be seen there.</p>'+
    '<div class="row"><button class="btn sm" id="apSyncNo">'+(y.tok?'Disconnect':'Cancel')+'</button></div></section>'}
function bindGh(){const y=APP.sync,on=(id,f)=>{const b=$(id);if(b)b.onclick=f};
  on('apSyncGo',()=>{y.got=[];ghSync()});on('apSyncOff',ghOff);on('apSyncOn',()=>{y.form=true;renderDrawer()});on('apSyncNo',()=>{y.val='';y.bad=null;APP.addForce=true;ghOff()});
  const t=$('apTok');if(t){t.oninput=()=>{y.val=t.value};t.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();ghConnect(t.value)}};on('apTokGo',()=>ghConnect(t.value))}}
// by itself: at the start, when the network returns, when the app is looked at again, and after every finished race
window.addEventListener('online',()=>setTimeout(ghSync,1500));
document.addEventListener('visibilitychange',()=>{const y=APP.sync;if(!document.hidden&&y.tok&&Date.now()-y.at>120000)ghSync()});
