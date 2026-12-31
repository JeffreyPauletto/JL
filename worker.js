// Japanorama offline referee: Pyodide running engine/offline.py (which calls ref.py's own commands).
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
