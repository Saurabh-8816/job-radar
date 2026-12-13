// Job Radar service worker. The page (with the job list built in) is fetched from the
// network whenever possible, so the list is never stale online; offline it comes from
// the cache. Icons and the manifest are cache-first. __VERSION__ is stamped per build.
const CACHE = "__SPACE__-__VERSION__";
const OLD = /^__SPACE__-\d/;       // this space's earlier copies; the other space's are left alone
const SHELL = ["./", "manifest.webmanifest", "icon-192.png", "icon-512.png", "favicon-32.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE && OLD.test(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;

  const inside = new URL(req.url).pathname.slice(new URL(self.registration.scope).pathname.length);
  if (inside.startsWith("me/")) return;                        // the other space has its own worker

  if (req.mode === "navigate" || req.url.endsWith("/index.html")) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("./", copy));
          return res;
        })
        .catch(() => caches.open(CACHE).then((c) => c.match("./")))
    );
    return;
  }
  event.respondWith(caches.match(req).then((hit) => hit || fetch(req)));
});
