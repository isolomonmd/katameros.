// Katameros with the Fathers — offline support
const SHELL = 'katameros-shell-v21';
const DATA = 'katameros-data-v1';
const SHELL_FILES = ['./', './index.html', './agpeya.json', './days/index.json', './coptic-cross.png', './icon-192.png', './icon-512.png', './manifest.webmanifest'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== SHELL && k !== DATA).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === location.origin) {
    // Day files: cache first (they never change). App shell: network first so updates arrive.
    if (url.pathname.includes('/months/') || (url.pathname.includes('/days/') && !url.pathname.endsWith('index.json'))) {
      e.respondWith(caches.open(DATA).then(c => c.match(req).then(hit => hit || fetch(req).then(r => { if (r.ok) c.put(req, r.clone()); return r; }))));
    } else {
      e.respondWith(fetch(req, { cache: 'no-cache' }).then(r => { if (r.ok) caches.open(SHELL).then(c => c.put(req, r.clone())); return r; })
        .catch(() => caches.match(req, { ignoreSearch: true }).then(hit => hit || caches.match('./index.html'))));
    }
  } else if (url.hostname.endsWith('fonts.googleapis.com') || url.hostname.endsWith('fonts.gstatic.com')) {
    e.respondWith(caches.open(SHELL).then(c => c.match(req).then(hit => hit || fetch(req).then(r => { c.put(req, r.clone()); return r; }).catch(() => hit))));
  }
});
