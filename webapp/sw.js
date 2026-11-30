const CACHE_NAME = 'decibel-pwa-cache-v3';
const STATIC_ASSETS = [
  '/Decibel/',
  '/Decibel/index.html',
  '/Decibel/webapp/scanner.html',
  '/Decibel/webapp/scanner.js',
  '/Decibel/webapp/vendor/html5-qrcode.min.js',
  '/Decibel/webapp/manifest.json',
  '/Decibel/webapp/img/LOGO.png'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(STATIC_ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(
        keys
          .filter(key => key !== CACHE_NAME)
          .map(key => caches.delete(key))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  // Ne pas intercepter les médias distants (iTunes / serveur média)
  if (url.origin !== self.location.origin) return;

  // Stratégie Network-First pour la base JSON et les pages HTML afin d'avoir toujours les mises à jour
  if (url.pathname.endsWith('.json') || request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then(response => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then(cache => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // Stratégie Cache-First pour les assets statiques locaux (JS, icônes)
  event.respondWith(
    caches.match(request).then(cached => cached || fetch(request))
  );
});
