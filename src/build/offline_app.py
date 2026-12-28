"""Build the offline Japanorama app (19 Dec 2026, Jeff: play without Claude, on Android and desktop, e.g. on flights).

    python3 build/offline_app.py [outdir]          (default app/)

The app is a static site (GitHub Pages) that installs as a PWA and then runs with no network:
  index.html      the race page (page/race.html, built by build/page23.py) with its claude.ai database swapped for a
                  local one (LDB) and an app menu: races on this device, Season records, export/import, updates
  worker.js       the referee: Pyodide (Python in WebAssembly) running engine/offline.py, which calls ref.py's own
                  commands; races live in IndexedDB (IDBFS mounts /jn/races and /jn/persist)
  bundle.json     engine/*.py, data/*.json, the Season scripts and page parts, and the j1-j24 result + luck records
  photos.json     station photo credits; photos load from Wikimedia Commons when online and are kept for offline
  sw.js           service worker: precaches everything, so the app opens and plays offline
  pyodide/        Pyodide 0.26.4 core + the cryptography wheels (self-hosted: no CDN at run time)
"""
import base64, hashlib, json, os, re, shutil, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'app'))
PYO = '/home/claude/pyo/node_modules/pyodide'
PYO_FILES = ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json',
             'cryptography-42.0.5-cp312-cp312-pyodide_2024_0_wasm32.whl', 'cffi-1.16.0-cp312-cp312-pyodide_2024_0_wasm32.whl',
             'openssl-1.1.1n.zip', 'pycparser-2.22-py3-none-any.whl', 'six-1.16.0-py2.py3-none-any.whl']
APP_VERSION = '1.6'

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, 'pyodide'))

# ---------------------------------------------------------------- bundle.json
files = {}
for d, pat in (('engine', r'\.py$'), ('data', r'\.json$')):
    for f in sorted(os.listdir(os.path.join(ROOT, d))):
        if re.search(pat, f):
            files['%s/%s' % (d, f)] = open(os.path.join(ROOT, d, f), encoding='utf-8').read()
for f in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
    files['stats/' + f] = open(os.path.join(ROOT, 'stats', f), encoding='utf-8').read()
for f in ('head.html', 'body.html', 'script.js', 'achievements.html'):
    files['statspage/' + f] = open(os.path.join(ROOT, 'statspage', f), encoding='utf-8').read()
for f in sorted(os.listdir(os.path.join(ROOT, 'stats', 'db', 'results'))):
    files['baseline/results/' + f] = open(os.path.join(ROOT, 'stats', 'db', 'results', f), encoding='utf-8').read()
for f in sorted(os.listdir(os.path.join(ROOT, 'stats'))):
    if re.match(r'att_\w+\.json$', f):
        files['baseline/att/' + f] = open(os.path.join(ROOT, 'stats', f), encoding='utf-8').read()
bver = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
json.dump({'version': bver, 'files': files}, open(os.path.join(OUT, 'bundle.json'), 'w'), ensure_ascii=False, separators=(',', ':'))

# ---------------------------------------------------------------- photos.json (st -> [file, by, lic, licurl, kind, title, w, h])
ph = json.load(open(os.path.join(ROOT, 'work', 'photos_seen_all.json')))
ph = ph.get('data', ph)
ph = ph.get('st', ph)
PH = {}
for k, v in ph.items():
    src = v.get('src') or ''
    if 'File:' not in src:
        continue
    PH[k] = [src.split('File:', 1)[1], v.get('by', ''), v.get('lic', ''), v.get('licurl', ''), v.get('kind', 'station'),
             v.get('title', ''), v.get('w', 800), v.get('h', 533)]
# photos hosted with the app (19 Dec 2026, Jeff): the 800 px copies made for the race page; the rest load from Commons
import glob as _g
os.makedirs(os.path.join(OUT, 'photos'))
pool = {os.path.basename(f): f for f in _g.glob(os.path.join(ROOT, 'work', 'j*', 'photos', 'up_*', 'st*.jpg'))}
pool.update({f: os.path.join(ROOT, 'work', 'photos_up', f) for f in os.listdir(os.path.join(ROOT, 'work', 'photos_up')) if f.endswith('.jpg')})
# the 94 sent one per turn as single files to the race page (copied back from its assets, 19 Dec 2026)
pool.update({f: os.path.join(ROOT, 'work', 'photos_extra', f) for f in os.listdir(os.path.join(ROOT, 'work', 'photos_extra')) if f.endswith('.jpg')})
hosted = 0
for k in PH:
    f = pool.get('st%s.jpg' % k)
    if f:
        shutil.copy(f, os.path.join(OUT, 'photos', 'st%s.jpg' % k))
        PH[k].append(1)
        hosted += 1
print('photos hosted %d of %d' % (hosted, len(PH)))
json.dump(PH, open(os.path.join(OUT, 'photos.json'), 'w'), ensure_ascii=False, separators=(',', ':'))

# ---------------------------------------------------------------- pyodide
for f in PYO_FILES:
    shutil.copy(os.path.join(PYO, f), os.path.join(OUT, 'pyodide', f))

# ---------------------------------------------------------------- icons (PNG, drawn here: no image tools needed)
def png(path, n):
    bg, red, white = (24, 32, 56), (204, 42, 54), (244, 240, 232)
    rows = []
    cx, cy, r = n * 0.5, n * 0.44, n * 0.24
    for y in range(n):
        row = bytearray([0])
        for x in range(n):
            c = bg
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                c = red
            # rails: two lines across the bottom with sleepers
            yl = y - n * 0.76
            if abs(yl) < n * 0.012 or abs(yl - n * 0.09) < n * 0.012:
                c = white
            if 0 <= yl <= n * 0.09 and (x % int(n * 0.08)) < n * 0.02:
                c = white
            row += bytes(c)
        rows.append(bytes(row))
    raw = zlib.compress(b''.join(rows), 9)

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 2, 0, 0, 0)) +
                           chunk(b'IDAT', raw) + chunk(b'IEND', b''))


png(os.path.join(OUT, 'icon-192.png'), 192)
png(os.path.join(OUT, 'icon-512.png'), 512)
json.dump({'name': 'Japanorama', 'short_name': 'Japanorama', 'description': 'Race the bot across Japan, offline.',
           'start_url': './', 'scope': './', 'display': 'standalone', 'background_color': '#181f38', 'theme_color': '#181f38',
           'icons': [{'src': 'icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any maskable'},
                     {'src': 'icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'}]},
          open(os.path.join(OUT, 'manifest.webmanifest'), 'w'), indent=1)

# ---------------------------------------------------------------- worker.js
open(os.path.join(OUT, 'worker.js'), 'w').write(r"""// Japanorama offline referee: Pyodide running engine/offline.py (which calls ref.py's own commands).
importScripts('pyodide/pyodide.js');
let py = null, off = null, ready = null;
const RO = new Set(['docs', 'results', 'races', 'profiles', 'next_race_id', 'export_results', 'bot_orders', 'phase', 'verify']);
function syncfs(populate) { return new Promise((res, rej) => py.FS.syncfs(populate, e => e ? rej(e) : res())); }
async function init() {
  self.postMessage({ progress: 'Starting Python' });
  py = await loadPyodide({ indexURL: new URL('pyodide/', self.location.href).href });
  self.postMessage({ progress: 'Loading the referee' });
  await py.loadPackage(['cryptography'], { messageCallback: () => {} });
  const b = await (await fetch('bundle.json')).json();
  for (const [p, t] of Object.entries(b.files)) {
    const f = '/jn/' + p; py.FS.mkdirTree(f.slice(0, f.lastIndexOf('/'))); py.FS.writeFile(f, t);
  }
  for (const m of ['/jn/races', '/jn/persist']) { py.FS.mkdirTree(m); py.FS.mount(py.FS.filesystems.IDBFS, {}, m); }
  await syncfs(true);
  py.runPython("import sys\nsys.path.insert(0, '/jn/engine')\nimport offline");
  off = py.globals.get('offline');
  run('seed_baseline', {});
  await syncfs(false);
  return b.version;
}
function run(name, args) {
  const r = JSON.parse(off.call(name, JSON.stringify(args || {})));
  if ('error' in r) throw new Error(r.error);
  return r.ok;
}
let chain = Promise.resolve();
self.onmessage = (e) => {
  const { id, cmd, args } = e.data;
  chain = chain.then(async () => {
    try {
      if (cmd === 'init') { ready = ready || init(); self.postMessage({ id, ok: true, result: await ready }); return; }
      await ready;
      const t0 = performance.now();
      const result = run(cmd, args);
      if (!RO.has(cmd)) await syncfs(false);
      self.postMessage({ id, ok: true, result, ms: Math.round(performance.now() - t0) });
    } catch (err) {
      self.postMessage({ id, ok: false, error: String(err && err.message || err) });
    }
  });
};
""")

# ---------------------------------------------------------------- the page
s = open(os.path.join(ROOT, 'page', 'race.html'), encoding='utf-8').read()


def rep(old, new, cnt=1):
    global s
    n = s.count(old)
    assert n == cnt, (n, old[:120])
    s = s.replace(old, new)


# head: title, manifest, theme colour, service worker
rep('<title>Japanorama Race</title>', '<title>Japanorama</title>\n<link rel="manifest" href="manifest.webmanifest">'
    '<meta name="theme-color" content="#181f38"><link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png">')

# rules 24 (28 Dec 2026): a reversed curse may be reversed again; Golden Carriage reaches a team waiting for that train
rep('''h='<p class="small">The bot played <b>'+esc(cname(pd.card))+'</b> on you'+''',
    '''h='<p class="small">The bot '+(pd.reversed?'reversed':'played')+' <b>'+esc(cname(pd.card))+'</b> '+(pd.reversed?'back onto you':'on you')+''')
rep('Curse Reverse sends one back.\'+', 'Curse Reverse sends one back.\'+(S.pub&&S.pub.rev_back?\' The other team may reverse it again with a Curse Reverse of its own. The Golden Carriage also stops a team already waiting for that train.\':\'\')+')
rep('"RULES":"jn-rules-23"', '"RULES":"jn-rules-24"')

APP_CSS = r"""
/* offline app shell (19 Dec 2026) */
.appbtn{border:1px solid var(--line);background:var(--panel2);border-radius:999px;padding:5px 12px;font-weight:700;font-size:13px}
.appbusy{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:30;background:var(--panel);
  border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:13px;font-weight:600;box-shadow:0 4px 18px rgba(0,0,0,.18);
  display:flex;gap:8px;align-items:center;max-width:calc(100vw - 32px)}
.appbusy .spin{width:12px;height:12px;border-radius:50%;border:2px solid var(--line);border-top-color:var(--sign);animation:apspin .8s linear infinite;flex:none}
@keyframes apspin{to{transform:rotate(360deg)}}
.appdrawer{position:fixed;inset:0;z-index:40;background:rgba(0,0,0,.35);display:flex;justify-content:flex-end}
.appdrawer .panel{width:min(440px,100%);height:100%;overflow:auto;background:var(--panel);border-left:1px solid var(--line);
  padding:calc(14px + env(safe-area-inset-top,0px)) max(16px,env(safe-area-inset-right,0px)) calc(24px + env(safe-area-inset-bottom,0px)) 16px;
  display:flex;flex-direction:column;gap:16px}
.appdrawer h3{margin:0;font-family:var(--display);font-weight:900;font-size:15px}
.appdrawer section{display:flex;flex-direction:column;gap:8px}
.apsel{font:inherit;font-size:14px;border:1px solid var(--line);border-radius:6px;padding:4px 6px;background:var(--panel2);color:inherit;margin-left:4px;max-width:12em}
.aprace{display:flex;justify-content:space-between;gap:8px;align-items:center;border:1px solid var(--line);border-radius:6px;padding:8px 10px;background:var(--panel2);min-width:0}
.aprace.on{border-color:var(--sign);box-shadow:0 0 0 1px var(--sign) inset}
.aprace button.open{all:unset;cursor:pointer;flex:1;min-width:0}
.aprace .rid{font-family:var(--display);font-weight:900}
.apseason{position:fixed;inset:0;z-index:45;background:var(--panel);display:flex;flex-direction:column}
.apseason .bar{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:calc(8px + env(safe-area-inset-top,0px)) max(16px,env(safe-area-inset-right,0px)) 8px max(16px,env(safe-area-inset-left,0px));border-bottom:1px solid var(--line)}
.apseason iframe{flex:1;border:0;width:100%;background:#fff}
.aperr{white-space:pre-wrap;font-family:ui-monospace,monospace;font-size:11px;max-height:160px;overflow:auto}
"""
rep('</style>\n\n<header class="top">', APP_CSS + '</style>\n\n' + r"""<div class="appbusy" id="appBusy" hidden role="status"><span class="spin"></span><span id="appBusyTxt"></span></div>
<div class="appdrawer" id="appDrawer" hidden><div class="panel" id="appPanel"></div></div>
<div class="apseason" id="appSeason" hidden><div class="bar"><b style="font-family:var(--display);font-weight:900" id="appSeasonTitle">Season records</b><button class="btn sm" id="appSeasonClose">Close</button></div><iframe id="appSeasonFrame" title="Season records"></iframe></div>
<header class="top">""")
rep('<div class="row"><span class="pill wait" id="turnPill">Connecting</span></div>',
    '<div class="row"><span class="pill wait" id="turnPill">Loading</span><button class="appbtn" id="appMenuBtn" aria-haspopup="dialog">Races</button></div>')

# boot: the local database and the app shell instead of claude.ai's database
a = s.index('async function boot(){')
b = s.index('async function onPub(){')
OFFLINE = r"""// ---------------------------------------------------------------- offline app (19 Dec 2026)
// The referee runs in worker.js (Pyodide + engine/offline.py). LDB has the interface of the claude.ai database the
// page was written for; a sealed doc the page writes goes straight to the referee, and its result comes back as docs.
const APP={worker:null,seq:0,pending:{},ready:false,race:null,docs:null,orders:{},photos:{},results:[],races:[],subs:{},
  busy:'',progress:'',err:null,tag:null,season:null,update:null,confirm:null,note:null,version:'__APPVER__'};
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
function appErr(e,what){APP.err={what,text:String(e&&e.message||e)};openDrawer()}
async function runTurn(kind,doc){const race=doc.race;
  appBusy(kind==='join'?'Starting the race…':kind==='rekey'?'Accepting your new key…':'The referee is running your turn…');
  try{const r=await wcall(kind,{race,doc});
    if(race===APP.race){APP.docs=r.docs;ldbFire('race/public');ldbFire('race/jeff')}
    if(r.docs&&r.docs.public&&r.docs.public.phase==='finished')await closeOut(race)}
  catch(e){if(kind==='orders'&&APP.orders[race]&&APP.orders[race].seq===doc.seq){APP.orders[race]=null;lsSet('jljn-orders-'+race,'');ldbFire('race/orders')}
    appErr(e,kind==='orders'?'The referee could not run your orders':kind==='join'?'The race could not start':'The new key was not accepted')}
  appBusy('');await refreshRaces();renderAll()}
async function closeOut(race){appBusy('Race over. Checking it and updating the Season records…');
  try{const r=await wcall('finish',{race});APP.season=r.html;APP.ach=null;APP.results=await wcall('results');ldbFire('c:results');
    const nw=r.ach_new||[];try{APP.prof=await wcall('profiles')}catch(e){}
    APP.note='Race '+race+' is closed out and verified, and the Season records include it.'+(nw.length?' New achievement'+(nw.length>1?'s':'')+': '+nw.join(', ')+'.':'')}
  catch(e){appErr(e,'The race could not be closed out')}
  appBusy('')}
async function refreshRaces(){try{APP.races=await wcall('races')}catch(e){}renderDrawer()}
// ---------------------------------------------------------------- players and seasons (19 Dec 2026, Jeff's request)
function profCur(){const d=APP.prof;if(!d)return {p:{id:'jeff',name:'Jeff',seasons:[]},s:{id:'main',name:'Season 1'}};
  const p=d.profiles.find(x=>x.id===d.active[0])||d.profiles[0];return {p,s:p.seasons.find(x=>x.id===d.active[1])||p.seasons[0]}}
function profLabel(){const c=profCur();return c.p.name+(c.p.seasons.length>1||c.s.id!=='main'?' · '+c.s.name:'')}
function markMenu(){const b=$('appMenuBtn');if(b)b.textContent=APP.prof&&APP.prof.profiles.length>1||APP.prof&&profCur().p.seasons.length>1?'Races · '+profLabel():'Races'}
async function profSwitched(d){APP.prof=d;APP.season=null;APP.ach=null;APP.adding=null;APP.addVal='';APP.addForce=true;APP.confirm=null;
  try{APP.results=await wcall('results');ldbFire('c:results')}catch(e){}
  await refreshRaces();const pick=APP.races.slice().sort((a,b)=>b.created-a.created)[0];await openRace(pick?pick.race:null);markMenu();renderDrawer()}
async function profSet(pid,sid){try{appBusy('Switching…');await profSwitched(await wcall('set_active',{profile:pid,season:sid}))}catch(e){appErr(e,'Could not switch')}appBusy('')}
async function profAdd(kind,name){try{appBusy(kind==='player'?'Adding the player…':'Adding the season…');
    await profSwitched(await wcall(kind==='player'?'add_profile':'add_season',{name}))}
  catch(e){APP.addErr=String(e&&e.message||e);APP.addForce=true;renderDrawer()}appBusy('')}
function profHtml(){const c=profCur(),d=APP.prof;if(!d)return '';
  const opt=(v,t,on)=>'<option value="'+esc(v)+'"'+(on?' selected':'')+'>'+esc(t)+'</option>';
  let h='<section><h3>Player</h3><div class="row" style="gap:8px;flex-wrap:wrap">'+
    '<label class="small">Player <select id="apProf" class="apsel">'+d.profiles.map(p=>opt(p.id,p.name,p.id===c.p.id)).join('')+'</select></label>'+
    '<label class="small">Season <select id="apSeas" class="apsel">'+c.p.seasons.map(x=>opt(x.id,x.name+(x.races?' ('+x.races+')':''),x.id===c.s.id)).join('')+'</select></label></div>';
  if(APP.adding){const pl=APP.adding==='player';
    h+='<div class="note" style="margin-top:8px"><label class="small" style="display:block">'+(pl?'New player’s name (shown in their races)':'New season for '+esc(c.p.name))+'</label>'+
      '<div class="row" style="gap:6px;margin-top:4px"><input id="apAddName" maxlength="24" autocomplete="off" value="'+esc(APP.addVal||'')+'" placeholder="'+(pl?'Name':'e.g. Season 2')+'" style="flex:1;min-width:0;border:1px solid var(--line);border-radius:4px;padding:4px 8px;background:var(--panel2);color:inherit">'+
      '<button class="btn sm primary" id="apAddGo">Add</button><button class="btn sm" id="apAddNo">Cancel</button></div>'+(APP.addErr?'<p class="small err">'+esc(APP.addErr)+'</p>':'')+'</div>'}
  else h+='<div class="row" style="gap:6px;margin-top:8px"><button class="btn sm" id="apAddP"'+(APP.busy?' disabled':'')+'>New player</button><button class="btn sm" id="apAddS"'+(APP.busy?' disabled':'')+'>New season</button></div>';
  h+='<p class="tiny muted">Each player and season keeps its own races, Season records and achievements.</p></section>';return h}
function bindProf(){const pr=$('apProf'),se=$('apSeas');
  if(pr)pr.onchange=()=>{const p=APP.prof.profiles.find(x=>x.id===pr.value);if(p)profSet(p.id,(p.seasons[p.seasons.length-1]||{}).id)};
  if(se)se.onchange=()=>profSet(profCur().p.id,se.value);
  const ap=$('apAddP'),as=$('apAddS');if(ap)ap.onclick=()=>{APP.adding='player';APP.addErr=null;renderDrawer();const i=$('apAddName');if(i)i.focus()};
  if(as)as.onclick=()=>{APP.adding='season';APP.addErr=null;renderDrawer();const i=$('apAddName');if(i)i.focus()};
  const go=$('apAddGo'),no=$('apAddNo'),inp=$('apAddName');
  if(go)go.onclick=()=>{const v=(inp.value||'').trim();APP.addForce=true;if(v)profAdd(APP.adding,v);else renderDrawer()};
  if(inp){inp.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();go.click()}};inp.oninput=()=>{APP.addVal=inp.value}}
  if(no)no.onclick=()=>{APP.adding=null;APP.addErr=null;APP.addVal='';APP.addForce=true;renderDrawer()}}
async function openRace(race){APP.race=race;lsSet('jljn-app-race',race||'');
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
  if(r.phase==='finished'){const w=r.result&&r.result.winner;return (w==='jeff'?'You won':w==='claude'?'The bot won':'Shared win')+(lv?' · '+lv:'')}
  return 'Day '+((r.day||0)+1)+' · in progress'+(lv?' · '+lv:'')}
function renderDrawer(){const el=$('appPanel');if(!el||$('appDrawer').hidden)return;
  const ae=document.activeElement;if(ae&&ae.id==='apAddName'&&!APP.addForce)return;APP.addForce=false;   // typing a name: no redraw (photo progress redraws often)
  const cur=APP.races.find(r=>r.race===APP.race);const running=APP.races.filter(r=>r.phase!=='finished');
  let h='<div class="spread"><h3>Japanorama offline</h3><button class="btn sm" id="apClose">Close</button></div>';
  if(APP.err)h+='<div class="note bad"><b>'+esc(APP.err.what)+'</b><div class="aperr">'+esc(APP.err.text)+'</div><div class="row" style="margin-top:6px;gap:6px"><button class="btn sm" id="apErrCopy">Copy for Claude</button><button class="btn sm" id="apErrOk">Dismiss</button></div></div>';
  if(APP.note)h+='<div class="note">'+esc(APP.note)+' <button class="btn sm" id="apNoteOk">OK</button></div>';
  if(!APP.ready)h+='<p class="small muted">'+esc(APP.progress||'Loading the referee…')+' The first start takes a while; after that it is quick, and works offline.</p>';
  h+=profHtml();
  h+='<section><h3>Races'+(APP.prof?' · '+esc(profLabel()):'')+'</h3>';
  if(APP.confirm==='new')h+='<div class="note">You have '+running.length+' race'+(running.length===1?'':'s')+' not finished. Start another anyway?<div class="row" style="gap:6px;margin-top:6px"><button class="btn sm primary" id="apNewYes">Start a new race</button><button class="btn sm" id="apNo">Cancel</button></div></div>';
  else h+='<div><button class="btn primary" id="apNew"'+(APP.ready&&!APP.busy?'':' disabled')+'>New race</button></div>';
  if(!APP.races.length&&APP.ready)h+='<p class="small muted">No races yet. Start one, then pick the bot on the race screen.</p>';
  h+=APP.races.slice().sort((a,b)=>b.created-a.created).map(r=>'<div class="aprace'+(r.race===APP.race?' on':'')+'"><button class="open" data-open="'+esc(r.race)+'"><span class="rid">'+esc(r.race)+'</span> <span class="small muted">'+esc(raceLine(r))+'</span></button>'+
    (r.phase!=='finished'?(APP.confirm==='del:'+r.race?'<span class="row" style="gap:4px"><button class="btn sm danger" data-delyes="'+esc(r.race)+'">Delete</button><button class="btn sm" id="apNo">Keep</button></span>':'<button class="btn sm" data-del="'+esc(r.race)+'" aria-label="Delete race '+esc(r.race)+'">×</button>'):'')+'</div>').join('');
  h+='</section><section><h3>Season records</h3><p class="small muted">'+(profCur().p.id==='jeff'&&profCur().s.id==='main'?'Rebuilt here after every race you finish: j1–j24 plus every race closed out on this device or imported from your other device.':'Rebuilt after every race '+esc(profCur().p.name)+' finishes in '+esc(profCur().s.name)+', here or on another device (by import).')+'</p><div><button class="btn" id="apSeason"'+(APP.ready?'':' disabled')+'>Open Season records</button></div></section><section><h3>Achievements</h3><p class="small muted">What you have earned across the season. The ones still to earn stay hidden unless you ask to see them.</p><div><button class="btn" id="apAch"'+(APP.ready?'':' disabled')+'>Open Achievements</button></div></section>';
  h+='<section><h3>Share results</h3><p class="small muted">Export saves every race finished here, for every player and season (results, luck records and audit bundles), as one file. Import it on your other device to merge the seasons, or attach it in a chat with Claude to update the online Season records page.</p><div class="row" style="gap:6px"><button class="btn" id="apExport"'+(APP.ready?'':' disabled')+'>Export</button><label class="btn" style="display:inline-block">Import<input type="file" id="apImport" accept=".txt,.json,text/plain,application/json" hidden></label></div></section>';
  h+='<section><h3>This device</h3><label class="small row" style="gap:6px">Race names start with <input id="apTag" value="'+esc(APP.tag)+'" maxlength="3" style="width:4em;border:1px solid var(--line);border-radius:4px;padding:2px 6px;background:var(--panel2)"></label><p class="tiny muted">Use a different letter on each device (a for the phone, d for the desktop), so their races never share a name.</p>'+
    '<p class="tiny muted">App '+esc(APP.version)+(APP.update?' · <b>an update is ready</b> <button class="btn sm" id="apUpdate">Update now</button>':'')+'</p></section>';
  const ph=APP.ph||{};h+='<section><h3>Station photos</h3><p class="small muted">The app downloads every station photo by itself whenever it is online (about 175 MB) and keeps them on this device for offline play.</p>'+
    (APP.persist===true?'<p class="tiny muted">Storage on this device is protected: the browser will not clear the app’s races or photos to free space.</p>':APP.persist===false?'<p class="tiny muted">This browser has not protected the app’s storage yet; installing the app (Add to Home screen) usually does. Until then it could clear photos and races if the device runs very low on space.</p>':'')+
    '<p class="small">'+(ph.total?(ph.have||0).toLocaleString()+' of '+ph.total.toLocaleString()+' on this device':'')+(ph.run?' · downloading…':'')+'</p>'+
    (ph.err?'<p class="small err">'+esc(ph.err)+'</p>':'')+'<div class="row" style="gap:6px"><button class="btn" id="apPhotos"'+(ph.run||!ph.total||ph.have>=ph.total?' disabled':'')+'>'+(ph.have&&ph.have>=ph.total?'All photos on this device':'Download the rest now')+'</button>'+(ph.run?'<button class="btn" id="apPhotosStop">Stop</button>':'')+'</div></section>';
  el.innerHTML=h;bindProf();
  const on=(id,f)=>{const b=$(id);if(b)b.onclick=f};
  on('apClose',closeDrawer);on('apErrOk',()=>{APP.err=null;renderDrawer()});on('apNoteOk',()=>{APP.note=null;renderDrawer()});
  on('apErrCopy',()=>{const t=APP.err.what+'\n'+APP.err.text+'\n(app '+APP.version+', race '+(APP.race||'-')+')';try{navigator.clipboard.writeText(t)}catch(e){}});
  on('apNew',()=>{if(running.length){APP.confirm='new';renderDrawer()}else newRace()});on('apNewYes',newRace);on('apNo',()=>{APP.confirm=null;renderDrawer()});
  on('apSeason',openSeason);on('apAch',openAch);on('apPhotos',photosAll);on('apPhotosStop',()=>{if(APP.ph)APP.ph.stop=true});on('apExport',appExport);on('apUpdate',()=>{if(!APP.update)return;
    // the browser holds the switch while the old version is still fetching: stop the photo download (it resumes after the reload)
    if(APP.ph)APP.ph.stop=true;appBusy('Updating…');APP.update.postMessage('skipWaiting');setTimeout(()=>location.reload(),8000)});
  el.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>{openRace(b.dataset.open);closeDrawer()});
  el.querySelectorAll('[data-del]').forEach(b=>b.onclick=()=>{APP.confirm='del:'+b.dataset.del;renderDrawer()});
  el.querySelectorAll('[data-delyes]').forEach(b=>b.onclick=async()=>{const r=b.dataset.delyes;APP.confirm=null;try{await wcall('delete_race',{race:r})}catch(e){appErr(e,'The race could not be deleted')}
    await refreshRaces();if(r===APP.race)openRace(null)});
  const imp=$('apImport');if(imp)imp.onchange=()=>appImport(imp.files&&imp.files[0]);
  const tg=$('apTag');if(tg)tg.onchange=()=>{const v=tg.value.toLowerCase().replace(/[^a-z]/g,'').slice(0,3);if(v){APP.tag=v;lsSet('jljn-app-tag',v)}tg.value=APP.tag}}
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
function openDrawer(){$('appDrawer').hidden=false;renderDrawer();if(APP.photos&&Object.keys(APP.photos).length&&!(APP.ph&&APP.ph.run))photoCount()}
function closeDrawer(){$('appDrawer').hidden=true}
async function openAch(){closeDrawer();$('appSeasonTitle').textContent='Achievements';$('appSeasonFrame').title='Achievements';$('appSeasonFrame').srcdoc='';$('appSeason').hidden=false;
  if(!APP.ach){appBusy('Building the Achievements…');try{APP.ach=await wcall('ach_cached')}catch(e){appErr(e,'The Achievements could not be built')}appBusy('')}
  $('appSeasonFrame').srcdoc=APP.ach||''}
async function openSeason(){closeDrawer();$('appSeasonTitle').textContent='Season records';$('appSeasonFrame').title='Season records';const ov=$('appSeason');ov.hidden=false;
  if(!APP.season){appBusy('Building the Season records…');try{APP.season=await wcall('season_cached')}catch(e){appErr(e,'The Season records could not be built')}appBusy('')}
  $('appSeasonFrame').srcdoc=APP.season||''}
async function appExport(){try{appBusy('Gathering your results…');const doc=await wcall('export_results',{device:APP.tag});appBusy('');
    if(!doc.races.length){APP.note='No races finished on this device yet, so there is nothing to export.';renderDrawer();return}
    const name='japanorama-'+APP.tag+'-'+new Date().toISOString().slice(0,10)+'.txt';const blob=new Blob([JSON.stringify(doc)],{type:'text/plain'});
    const file=new File([blob],name,{type:'text/plain'});
    if(navigator.canShare&&navigator.canShare({files:[file]})){try{await navigator.share({files:[file],title:name});return}catch(e){if(e&&e.name==='AbortError')return}}
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.appendChild(a);a.click();a.remove();
    APP.note='Saved '+name+' ('+doc.races.length+' race'+(doc.races.length===1?'':'s')+').';renderDrawer()}
  catch(e){appBusy('');appErr(e,'The export failed')}}
async function appImport(f){if(!f)return;try{appBusy('Importing…');const doc=JSON.parse(await f.text());const r=await wcall('import_results',{doc});
    if(r.html){APP.season=r.html;APP.ach=null}if(r.profiles){APP.prof=r.profiles;markMenu()}APP.results=await wcall('results');ldbFire('c:results');
    APP.note=r.added.length?'Imported '+r.added.join(', ')+'. The Season records include them now.':'Nothing new in that file: this device already has every race in it.'}
  catch(e){appErr(e,'That file could not be imported')}appBusy('');renderDrawer()}
function appNoRaceHtml(){if(!APP.ready)return '<h2>Loading the referee…</h2><p class="small muted">'+esc(APP.progress||'')+' The first start takes a while; after that it is quick and works offline.</p>';
  return '<h2>No race open</h2><p class="small">Start a new race, or open one from Races.</p><div class="row" style="gap:8px;margin-top:8px"><button class="btn primary" id="apNoRaceNew">New race</button><button class="btn" id="apNoRaceList">Races</button></div>'}
function bindAppNoRace(){const a=$('apNoRaceNew');if(a)a.onclick=newRace;const b=$('apNoRaceList');if(b)b.onclick=openDrawer}
async function appInit(){
  APP.tag=lsGet('jljn-app-tag')||(/Android/i.test(navigator.userAgent)?'a':'d');
  $('appMenuBtn').onclick=openDrawer;$('appDrawer').onclick=e=>{if(e.target.id==='appDrawer')closeDrawer()};
  $('appSeasonClose').onclick=()=>{$('appSeason').hidden=true};
  try{if(navigator.storage&&navigator.storage.persist)navigator.storage.persist().then(v=>{APP.persist=v;renderDrawer()})}catch(e){}
  window.addEventListener('online',()=>{if(APP.photos)photosAuto()});
  if('serviceWorker' in navigator){try{const reg=await navigator.serviceWorker.register('sw.js');
      const seen=w=>{if(w&&navigator.serviceWorker.controller){APP.update=w;renderDrawer()}};
      seen(reg.waiting);reg.addEventListener('updatefound',()=>{const w=reg.installing;if(w)w.addEventListener('statechange',()=>{if(w.state==='installed')seen(w)})});
      let rl=false;navigator.serviceWorker.addEventListener('controllerchange',()=>{if(!rl&&APP.update){rl=true;location.reload()}})}catch(e){}}
  fetch('photos.json').then(r=>r.json()).then(P=>{setTimeout(photosAuto,4000);const m={};for(const k in P){const x=P[k];m[k]={u:x[8]?'photos/st'+k+'.jpg':'https://commons.wikimedia.org/wiki/Special:FilePath/'+encodeURIComponent(x[0])+'?width=640',
      src:'https://commons.wikimedia.org/wiki/File:'+encodeURIComponent(x[0]),by:x[1],lic:x[2],licurl:x[3],kind:x[4],title:x[5],w:x[6],h:x[7]}}APP.photos=m;ldbFire('c:photos')}).catch(()=>{});
  APP.worker=new Worker('worker.js');
  APP.worker.onmessage=e=>{const m=e.data;if(m.progress){APP.progress=m.progress;renderAll();renderDrawer();return}
    const p=APP.pending[m.id];if(!p)return;delete APP.pending[m.id];m.ok?p.res(m.result):p.rej(new Error(m.error))};
  APP.worker.onerror=e=>appErr(e.message||e,'The referee stopped');
  try{await wcall('init');APP.ready=true;try{APP.prof=await wcall('profiles')}catch(e){}markMenu();APP.results=await wcall('results');ldbFire('c:results');await refreshRaces();
    const last=lsGet('jljn-app-race');const pick=APP.races.find(r=>r.race===last)||APP.races.slice().sort((a,b)=>b.created-a.created)[0];
    await openRace(pick?pick.race:null)}
  catch(e){appErr(e,'The referee could not start')}
  renderAll()}
async function boot(){initMap();renderAll();
  const db=LDB;S.db=db;
  db.doc('race/public').onSnapshot(s=>{S.pub=s.exists?s.data():null;onPub()});
  db.doc('race/jeff').onSnapshot(s=>{loadJeff(s.exists?s.data():null)});
  db.doc('race/orders').onSnapshot(async s=>{S.ordersDoc=s.exists?s.data():null;await readSent();renderAll()});
  db.collection('photos').onSnapshot(q=>{const m={};(q&&q.docs?q.docs:[]).forEach(d=>{const x=d.data();if(x&&x.st)Object.assign(m,x.st)});S.photos=m;renderPhoto();if(S.sideTab==='stops')renderSide()});
  db.collection('results').onSnapshot(q=>{S.results=(q&&q.docs?q.docs:[]).map(d=>d.data()).filter(r=>r&&r.race&&r.teams);renderSide();if(S.pub&&S.pub.phase==='finished')renderDecideInner()});
  appInit()}
"""
s = s[:a] + OFFLINE.replace('__APPVER__', APP_VERSION + ' (' + bver + ')') + s[b:]

# no race open / still loading
rep("if(!p){el.innerHTML='<h2>Connecting…</h2>';return}", "if(!p){el.innerHTML=appNoRaceHtml();bindAppNoRace();return}")
rep("let cls='wait',txt='Connecting';", "let cls='wait',txt=APP.ready?'No race':'Loading';")
# text that assumed Claude runs each turn
for old, new in [
    ("'Your new key is waiting for Claude to accept it. Say “new key” in the chat.'", "'Your new key is being accepted. If this stays, reload the app.'"),
    ("bot. Tell Claude you are in, then keep your recovery code (under Key) somewhere safe.", "bot. Keep your recovery code (under Key) somewhere safe."),
    ("New key made and sent. Tell Claude “new key”. Copy the recovery code above somewhere safe.", "New key made and accepted. Copy the recovery code above somewhere safe."),
    ("'Sealed and sent (#'+seq+'). Tell Claude “go”.'", "'Sealed and sent (#'+seq+'). The referee is running it.'"),
    ("'Claude wins'", "'The bot wins'"),
    ("The replay appears once Claude posts the result.", "The replay appears once the race is closed out."),
    ("'Your orders are sealed. Tell Claude “go”.'", "'Your orders are sealed. The referee is running them.'"),
    ("is sealed and sent (#'+S.ordersDoc.seq+'). Tell Claude “go”.", "is sealed and sent (#'+S.ordersDoc.seq+'). The referee is running it."),
    ("Sending again replaces it, as long as Claude has not run it yet.", "Sending again replaces it, as long as the referee has not run it yet."),
    ("Claude must accept it, the change is logged, and the count shows here", "The referee accepts it at once; the change is logged, and the count shows here"),
    ("else if(!P)h+='<div class=\"pcred\">The photo comes with Claude’s next turn.</div>';", "else if(!P)h+='<div class=\"pcred\">No photo of this station.</div>';"),
    ("(P?'no photo':'photo next turn')", "'no photo'"),
]:
    rep(old, new)
# photos from Wikimedia Commons (u); a photo that can not load (offline, not kept yet) hides itself
rep("function hasPh(P){return !!(P&&(P.a||P.pk))}", "function hasPh(P){return !!(P&&(P.a||P.pk||P.u))}")
rep("function photoSrc(P,st){return P.a?", "function photoSrc(P,st){return P.u?' src=\"'+esc(P.u)+'\" referrerpolicy=\"no-referrer\" onerror=\"this.hidden=true\"':P.a?")
rep("(P?(P.a||P.pk||'none'):'')", "(P?(P.u||P.a||P.pk||'none'):'')")
assert 'claude.use' not in s and '/_blob/' in s
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(s)

# every inline script must parse
import subprocess, tempfile
for i, js in enumerate(re.findall(r'<script>(.*?)</script>', s, re.S)):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(js)
    r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
    os.unlink(f.name)
    if r.returncode:
        raise SystemExit('script %d does not parse:\n%s' % (i, r.stderr[:1500]))

# ---------------------------------------------------------------- sw.js (precache everything; version = content hash)
pre = []
for dp, dn, fn in os.walk(OUT):
    for f in fn:
        rel = os.path.relpath(os.path.join(dp, f), OUT).replace(os.sep, '/')
        if not rel.startswith('photos/'):
            pre.append(rel)
pre = sorted(pre) + ['./']
h = hashlib.sha256()
for p in sorted(pre):
    if p != './':
        h.update(p.encode() + open(os.path.join(OUT, p), 'rb').read())
VER = h.hexdigest()[:12]
open(os.path.join(OUT, 'sw.js'), 'w').write(r"""// Japanorama offline: precache the whole app; Commons photos and fonts are kept as they are first shown.
const V = 'jn-__VER__';
const PRE = __PRE__;
const PHOTOS = 'jn-photos', PHOTO_MAX = 400;
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(PRE))); });
self.addEventListener('message', e => { if (e.data === 'skipWaiting') self.skipWaiting(); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('jn-') && k !== V && k !== PHOTOS).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
async function keep(req, cap) {
  const c = await caches.open(PHOTOS);
  const hit = await c.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res && (res.ok || res.type === 'opaque')) {
    c.put(req, res.clone());
    if (cap) c.keys().then(ks => { const o = ks.filter(k => !k.url.includes('/photos/st')); if (o.length > PHOTO_MAX) o.slice(0, o.length - PHOTO_MAX).forEach(k => c.delete(k)); });
  }
  return res;
}
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (u.origin === location.origin && u.pathname.includes('/photos/st')) {
    e.respondWith(keep(e.request, false));
  } else if (u.origin === location.origin) {
    e.respondWith(caches.open(V).then(c => c.match(e.request, { ignoreSearch: true })).then(r => r || fetch(e.request)));
  } else if (/(^|\.)wikimedia\.org$|fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) {
    e.respondWith(keep(e.request, true));
  }
});
""".replace('__VER__', VER).replace('__PRE__', json.dumps(['./' + p if p != './' else './' for p in pre])))

tot = sum(os.path.getsize(os.path.join(OUT, p)) for p in pre if p != './')
print('app %s -> %s: %d files, %.1f MB, bundle %s, sw %s' % (APP_VERSION, OUT, len(pre), tot / 1e6, bver, VER))
