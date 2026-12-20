// Staff app service worker: keeps the app shell available offline. API calls always go to the network,
// so feedback, history and statuses are never served stale and nothing private is cached.
const CACHE = "rafiq-staff-v2";
const SHELL = ["/", "/manifest.webmanifest", "/brand/2a-ra-eyes.svg", "/icons/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith("rafiq-staff-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.headers.has("Authorization") || url.pathname.startsWith("/api/")) return;
  if (request.method !== "GET" || url.origin !== self.location.origin) return; // API is another origin
  if (request.mode === "navigate") {
    // Network first for pages; fall back to the cached shell when offline.
    event.respondWith(fetch(request).catch(() => caches.match("/")));
    return;
  }
  event.respondWith(
    caches.match(request).then((hit) => hit || fetch(request).then((response) => {
      if (response.ok && (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/brand/") || url.pathname.startsWith("/icons/"))) {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
      }
      return response;
    })),
  );
});
