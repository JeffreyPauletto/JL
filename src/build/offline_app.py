"""Build the offline Japanorama app (19 Dec 2026, Jeff: play without Claude, on Android and desktop, e.g. on flights).

    python3 build/offline_app.py [outdir]          (default app/)

The app is a static site (GitHub Pages) that installs as a PWA and then runs with no network:
  index.html      the race page, composed from page/app/ (redesign of 28 Dec 2026): shell.html, app.css, js/*.js in name
                  order, the icon map, and data.js (stations, timetable, cards: extracted from page/race.html)
  fonts/          the page's fonts and its icon font, bundled (page/app/fonts_build.py, page/app/icons/build_icons.py)
  worker.js       the referee: Pyodide (Python in WebAssembly) running engine/offline.py, which calls ref.py's own
                  commands; races live in IndexedDB (IDBFS mounts /jn/races and /jn/persist)
  bundle.json     engine/*.py, data/*.json, the Season scripts and page parts, and the j1-j24 result + luck records
  places.json     the real places near each station, with places-license.txt (OpenStreetMap, ODbL)
  photos.json     station photo credits; photos load from Wikimedia Commons when online and are kept for offline
  sw.js           service worker: precaches everything, so the app opens and plays offline
  pyodide/        Pyodide 0.26.4 core + the cryptography wheels (self-hosted: no CDN at run time)
"""
import base64, hashlib, json, os, re, shutil, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'app'))
PYO = '/home/claude/pyo/node_modules/pyodide'
# run from the repo's src/ (no workspace): the app at the repo's root already has Pyodide, the photos and their credits
REPO = os.path.dirname(ROOT)
if not os.path.exists(PYO) and os.path.exists(os.path.join(REPO, 'pyodide')):
    PYO = os.path.join(REPO, 'pyodide')
PYO_FILES = ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json',
             'cryptography-42.0.5-cp312-cp312-pyodide_2024_0_wasm32.whl', 'cffi-1.16.0-cp312-cp312-pyodide_2024_0_wasm32.whl',
             'openssl-1.1.1n.zip', 'pycparser-2.22-py3-none-any.whl', 'six-1.16.0-py2.py3-none-any.whl']
APP_VERSION = '1.14'
THEME = '#101A30'            # the departure board at the top of the page

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, 'pyodide'))

# ---------------------------------------------------------------- bundle.json
files = {}
for d, pat in (('engine', r'\.py$'), ('data', r'\.json$')):
    for f in sorted(os.listdir(os.path.join(ROOT, d))):
        if re.search(pat, f) and f not in ('photos_index.json', 'places.json'):     # places.json is a file of its own (the page reads it too)
                     # (the repo's backup of the photo credits; the app gets photos.json)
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
if os.path.exists(os.path.join(ROOT, 'work', 'photos_seen_all.json')):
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
else:
    PH = json.load(open(os.path.join(REPO, 'photos.json'), encoding='utf-8'))
    shutil.copytree(os.path.join(REPO, 'photos'), os.path.join(OUT, 'photos'))
    hosted = sum(1 for v in PH.values() if len(v) > 8)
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
           'start_url': './', 'scope': './', 'display': 'standalone', 'background_color': THEME, 'theme_color': THEME,
           'icons': [{'src': 'icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any maskable'},
                     {'src': 'icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'}]},
          open(os.path.join(OUT, 'manifest.webmanifest'), 'w'), indent=1)

# ---------------------------------------------------------------- worker.js
open(os.path.join(OUT, 'worker.js'), 'w').write(r"""// Japanorama offline referee: Pyodide running engine/offline.py (which calls ref.py's own commands).
importScripts('pyodide/pyodide.js');
let py = null, off = null, ready = null;
const RO = new Set(['docs', 'results', 'races', 'profiles', 'next_race_id', 'export_results', 'bot_orders', 'phase', 'verify', 'sync_list', 'sync_get']);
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
  py.FS.writeFile('/jn/data/places.json', await (await fetch('places.json')).text());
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

# ---------------------------------------------------------------- the page (page/app/: shell.html, app.css, js/*.js, icons, fonts)
APPDIR = os.path.join(ROOT, 'page', 'app')
# the page's data (stations, outlines, timetable, challenges, cards, constants), one line each, as build/page23.py writes them
# into page/race.html; page/app/data.js is the copy the app is built from, refreshed whenever race.html is there
RULES = 'jn-rules-24'
src = os.path.join(ROOT, 'page', 'race.html')
if os.path.exists(src):
    t = open(src, encoding='utf-8').read()
    lines = []
    for n in ('ST', 'PF', 'MAPA', 'MAPP', 'ED', 'RT', 'CH', 'CT', 'C'):
        m = re.search(r'^const %s=.*$' % n, t, re.M)
        assert m, n
        lines.append(m.group(0).rstrip(';') + ';')
    data = re.sub(r'"RULES":"jn-rules-\d+"', '"RULES":"%s"' % RULES, '\n'.join(lines) + '\n')
    open(os.path.join(APPDIR, 'data.js'), 'w', encoding='utf-8').write(data)
data = open(os.path.join(APPDIR, 'data.js'), encoding='utf-8').read()
# stations with their full coordinates, so the walks on the page are the referee's to the minute (rules 25)
_i = data.index('const ST=') + 9
_st, _n = json.JSONDecoder().raw_decode(data[_i:])
_w = json.load(open(os.path.join(ROOT, 'data', 'world_static.json'), encoding='utf-8'))['stations']
assert len(_st) == len(_w)
for a, b in zip(_st, _w):
    a[2], a[3] = b['lat'], b['lon']
data = data[:_i] + json.dumps(_st, ensure_ascii=False, separators=(',', ':')) + data[_i + _n:]
# how attempts unfold, with the average time at the spot worked out by the engine
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as _G  # noqa: E402
_lv = json.load(open(os.path.join(ROOT, 'data', 'live.json'), encoding='utf-8'))['ch']


def _core(p):
    if p['k'] == 'prac':
        return _G.lv_prac_left(p, 0, 1)
    if p['k'] in ('step', 'streak'):
        return sum(q * e for q, e in zip(p.get('s0') or [1], _G.lv_looks(p, 1))) * (p['att'] + p['w']) - p['w']
    return _G.lv_fresh_spot(p, 1) if p['k'] == 'spots' else None


for _p in _lv.values():
    e = _core(_p)
    if e is not None:
        _p['e'] = round(e, 1)
        for _a in (_p.get('alt') or {}).values():
            _a['e'] = round(_core(dict(_p, **_a)), 1)
data += '\nconst LV=' + json.dumps(_lv, separators=(',', ':')) + ';\n'
shutil.copy(os.path.join(ROOT, 'data', 'places.json'), os.path.join(OUT, 'places.json'))
shutil.copy(os.path.join(ROOT, 'data', 'PLACES-LICENSE.txt'), os.path.join(OUT, 'places-license.txt'))
assert '"RULES":"%s"' % RULES in data and '</script' not in data
rd = lambda *p: open(os.path.join(APPDIR, *p), encoding='utf-8').read()
code = 'const ICONS=%s;\n' % rd('icons', 'icons.json') + '\n'.join(rd('js', f) for f in sorted(os.listdir(os.path.join(APPDIR, 'js'))) if f.endswith('.js'))
code = code.replace('__APPVER__', APP_VERSION + ' (' + bver + ')')
assert '__APPVER__' not in code and '</script' not in code
shutil.copytree(os.path.join(APPDIR, 'fonts'), os.path.join(OUT, 'fonts'))
font = lambda f: '<link rel="preload" as="font" type="font/woff2" href="fonts/%s" crossorigin>' % f
s = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Japanorama</title>
<meta name="theme-color" content="%s">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png">
%s
<style>
%s</style>
</head>
<body>
%s
<script>
%s</script>
<script>
%s</script>
</body>
</html>
""" % (THEME, font('instrument-var.woff2') + font('zen-900.woff2') + font('jn-icons.woff2'), rd('app.css'), rd('shell.html'), data, code)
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
open(os.path.join(OUT, 'sw.js'), 'w').write(r"""// Japanorama offline: precache the whole app; Commons photos are kept as they are first shown.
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
  } else if (/(^|\.)wikimedia\.org$/.test(u.hostname)) {
    e.respondWith(keep(e.request, true));
  }
});
""".replace('__VER__', VER).replace('__PRE__', json.dumps(['./' + p if p != './' else './' for p in pre])))

tot = sum(os.path.getsize(os.path.join(OUT, p)) for p in pre if p != './')
print('app %s -> %s: %d files, %.1f MB, bundle %s, sw %s' % (APP_VERSION, OUT, len(pre), tot / 1e6, bver, VER))
