// Japanorama offline: precache the whole app; Commons photos are kept as they are first shown.
const V = 'jn-3ddea2ae89c3';
const PRE = ["./bundle.json", "./fonts/OFL-instrument.txt", "./fonts/OFL-notoemoji.txt", "./fonts/OFL-plex.txt", "./fonts/OFL-zen.txt", "./fonts/instrument-var.woff2", "./fonts/jn-icons.woff2", "./fonts/plexmono-400.woff2", "./fonts/plexmono-500.woff2", "./fonts/plexmono-600.woff2", "./fonts/zen-700.woff2", "./fonts/zen-900.woff2", "./icon-192.png", "./icon-512.png", "./index.html", "./manifest.webmanifest", "./photos.json", "./places-license.txt", "./places.json", "./pyodide/cffi-1.16.0-cp312-cp312-pyodide_2024_0_wasm32.whl", "./pyodide/cryptography-42.0.5-cp312-cp312-pyodide_2024_0_wasm32.whl", "./pyodide/openssl-1.1.1n.zip", "./pyodide/pycparser-2.22-py3-none-any.whl", "./pyodide/pyodide-lock.json", "./pyodide/pyodide.asm.js", "./pyodide/pyodide.asm.wasm", "./pyodide/pyodide.js", "./pyodide/python_stdlib.zip", "./pyodide/six-1.16.0-py2.py3-none-any.whl", "./worker.js", "./"];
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
