// Pacemate service worker: sparar appens filer så att den öppnas även när datorn inte går att nå.
// API-data cachas av app.js (localStorage), inte här. Kartbiblioteket och kartbilderna kommer från andra
// domäner och går förbi den här filen, så utan uppkoppling visar passidan den platta rutten.
const CACHE = "pacemate-v5";
const SHELL = ["/", "/app.js", "/charts.js", "/passview.js", "/routemap.js", "/ui.js", "/style.css", "/icon.svg", "/manifest.webmanifest"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== CACHE).map(x => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;
  e.respondWith(
    fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || caches.match("/")))
  );
});
