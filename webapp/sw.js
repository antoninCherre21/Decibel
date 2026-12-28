const CACHE_NAME = 'decibel-pwa-cache-v21';
const RELATIVE_STATIC_ASSETS = [
  '../index.html',
  'scanner.html',
  'styles/design-system.css',
  'styles/landing.css',
  'styles/scanner.css',
  'releases.js',
  'landing.js',
  'scanner.js',
  'vendor/html5-qrcode.min.js',
  'manifest.json',
  'img/LOGO.png',
  'audio/radio_static.wav',
  '../modes/music/img/logos_cartesChances/12_avance_rapide.png',
  '../modes/music/img/logos_cartesChances/19_vinyle_fatigue.png',
  '../modes/music/img/logos_cartesChances/13_chrono_5s.png',
  '../modes/music/img/logos_cartesChances/20_sous_le_tunnel.png'
];

function resolveStaticAssets() {
  const scope = (self.registration && self.registration.scope) || self.location.href;
  return RELATIVE_STATIC_ASSETS.map(path => new URL(path, scope).href);
}

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache =>
        Promise.allSettled(
          resolveStaticAssets().map(assetUrl => cache.add(assetUrl))
        )
      )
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
  // Ne pas intercepter les requêtes cross-origin (GitHub API, iTunes CDN, serveur média)
  if (url.origin !== self.location.origin) return;

  // Stratégie Network-First pour HTML, JSON, JS et CSS applicatifs afin d'appliquer immédiatement les mises à jour
  const isAppCode =
    request.mode === 'navigate' ||
    url.pathname.endsWith('.json') ||
    url.pathname.endsWith('.html') ||
    url.pathname.endsWith('.css') ||
    (url.pathname.endsWith('.js') && !url.pathname.includes('/vendor/'));

  if (isAppCode) {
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

  // Stratégie Cache-First pour les assets lourds immuables (vendor, images, polices)
  event.respondWith(
    caches.match(request).then(cached => cached || fetch(request))
  );
});
