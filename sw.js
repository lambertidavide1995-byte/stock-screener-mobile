const CACHE_NAME = 'screener-mobile-v3';
const SHELL = ['./', './index.html', './manifest.webmanifest', './assets/icon-192.png', './assets/apple-touch-icon.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.includes('mobile_bundle.json') || url.pathname.endsWith('/report.html')) {
    const cacheKey = url.pathname.includes('mobile_bundle.json') ? './data/mobile_bundle.json' : './report.html';
    // Always try fresh data/report from network first, fall back to cached copy if offline
    event.respondWith(
      fetch(event.request, { cache: 'no-store' })
        .then((resp) => {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((c) => c.put(cacheKey, clone));
          return resp;
        })
        .catch(() => caches.match(cacheKey))
    );
    return;
  }
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const net = fetch(event.request).then((resp) => {
        if (resp && resp.status === 200 && resp.type === 'basic') {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((c) => c.put(event.request, clone));
        }
        return resp;
      }).catch(() => cached);
      return cached || net;
    })
  );
});
