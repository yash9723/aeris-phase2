// AERIS field PWA: cache the app shell so it opens instantly and survives patchy ghat networks.
// API calls and the WebSocket always go to the network (tasks must be live, never stale).
const CACHE = "aeris-field-v1";
const SHELL = ["/field", "/static/field/field.js", "/static/i18n/i18n.js", "/static/ops/app.css",
  "/static/i18n/en.json", "/static/i18n/te.json", "/static/i18n/hi.json", "/static/field/icon-192.png"];

self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => {                       // network first, cache as fallback
    if (r.ok && SHELL.includes(url.pathname)) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return r;
  }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});
