// Keeps the app shell (page, styles, script, icons) available instantly; data always comes fresh from the tracker.
const SHELL = "eh-shell-v2";
const FILES = ["/", "/app.css", "/world.css", "/app.js", "/world.js", "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon.svg"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(SHELL).then((c) => c.addAll(FILES))); self.skipWaiting(); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k))))); self.clients.claim(); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.startsWith("/api/") || u.pathname.startsWith("/capture/")) return;           // live data: never cached here
  if (u.pathname === "/img") {                                                                  // covers: cache first, forever
    e.respondWith(caches.open("eh-img").then(async (c) => (await c.match(e.request)) || fetch(e.request).then((r) => { if (r.ok) c.put(e.request, r.clone()); return r; })));
    return;
  }
  // app files: network first so updates arrive at once, the cached copy when the tracker is starting up
  e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); caches.open(SHELL).then((c) => c.put(e.request, copy)); return r; }).catch(() => caches.match(e.request)));
});
