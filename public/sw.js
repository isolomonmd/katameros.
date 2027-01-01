// Katameros with the Fathers — offline support
const SHELL = 'katameros-shell-v26';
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

// Prayer reminders sent by the app's reminder service
self.addEventListener('push', e => {
  let m = {}; try { m = e.data ? e.data.json() : {}; } catch (x) { m = { title: 'Katameros', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(m.title || 'Katameros with the Fathers', {
    body: m.body || '', icon: 'icon-192.png', badge: 'icon-192.png', tag: m.tag || 'katameros', renotify: true,
    requireInteraction: true, data: { url: m.url || '/' }, actions: [{ action: 'open', title: 'Open' }],
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || '/', self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const c of list) if (c.url.startsWith(self.location.origin) && 'navigate' in c) return c.navigate(url).then(w => (w || c).focus());
    return self.clients.openWindow(url);
  }));
});

// If the browser renews the push sign-up, tell the reminder service about the new one.
self.addEventListener('pushsubscriptionchange', e => {
  e.waitUntil((async () => {
    const { key } = await (await fetch('/api/push/key')).json();
    const k = key.replace(/-/g, '+').replace(/_/g, '/'); const pad = '='.repeat((4 - k.length % 4) % 4);
    const sub = await self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(atob(k + pad), c => c.charCodeAt(0)) });
    const old = e.oldSubscription ? e.oldSubscription.toJSON() : null;
    const prefs = old ? null : null;
    await fetch('/api/push/renew', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ subscription: sub.toJSON(), old }) });
  })());
});
