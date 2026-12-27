/* SCLERO37 offline support. Version: 8d6816b30d17
   The page and its data are always fetched fresh when online, so a clinician
   never reads stale research from cache. Only large immutable assets
   (3Dmol.js, RCSB PDB files) are cached, and those never change in place. */
const VERSION = '8d6816b30d17';
const ASSETS = 'sclero37-assets-v1';
const PAGES  = 'sclero37-pages-' + VERSION;
const IMMUTABLE = /\.(pdb|js|woff2?|png|svg|jpg)$/i;

// Precache the page shell on install, so the very first visit survives going offline.
self.addEventListener('install', e => {
  e.waitUntil((async () => {
    try {
      const c = await caches.open(PAGES);
      await c.addAll(['./', './assets/3Dmol-min.js']);
    } catch (_) { /* a missing asset must not block installation */ }
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', e => e.waitUntil((async () => {
  const keep = new Set([ASSETS, PAGES]);
  for (const k of await caches.keys()) if (!keep.has(k)) await caches.delete(k);
  await self.clients.claim();
})()));

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // Immutable assets: serve from cache, fall back to network.
  if (IMMUTABLE.test(url.pathname)) {
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) (await caches.open(ASSETS)).put(req, res.clone());
      return res;
    })());
    return;
  }

  // Everything else (HTML, PDFs, reports): network first, cache only as a fallback.
  event.respondWith((async () => {
    try {
      const res = await fetch(req);
      if (res.ok) (await caches.open(PAGES)).put(req, res.clone());
      return res;
    } catch (err) {
      const hit = await caches.match(req);
      if (hit) return hit;
      // A navigation with a query string or hash still maps to the cached shell.
      if (req.mode === 'navigate') {
        const shell = await caches.match('./') || await caches.match('index.html');
        if (shell) return shell;
      }
      throw err;
    }
  })());
});
