'use strict';

/*
 * Service worker «Семейной ячейки».
 * Статика — cache-first (приложение открывается мгновенно и без сети),
 * API — только сеть (данные всегда свежие, polling).
 */
const CACHE = 'family-cell-v9';
const STATIC_ASSETS = [
  '/',
  '/static/styles.css?v=9',
  '/static/app.js?v=9',
  '/static/qr.js?v=9',
  '/static/icon.svg',
  '/static/icon-192.png',
  '/static/icon-512.png',
  '/static/manifest.webmanifest',
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(STATIC_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET') return;

  // Статика и корень — cache-first с фоновым обновлением.
  if (url.pathname === '/' || url.pathname.startsWith('/static/')) {
    e.respondWith(
      caches.match(e.request).then((cached) => {
        const fresh = fetch(e.request)
          .then((res) => {
            if (res.ok) {
              const copy = res.clone();
              caches.open(CACHE).then((c) => c.put(e.request, copy));
            }
            return res;
          })
          .catch(() => cached);
        return cached || fresh;
      })
    );
  }
  // Остальное (API) — без вмешательства: только сеть.
});

/* ═══════════════ Web Push ═══════════════ */
self.addEventListener('push', (e) => {
  let data = { title: 'Семейная ячейка', body: '', url: '/' };
  try { if (e.data) data = Object.assign(data, e.data.json()); } catch (_) {}
  e.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: '/static/icon-192.png',
      badge: '/static/icon-192.png',
      data: { url: data.url || '/' },
      tag: data.tag || undefined,
      renotify: true,
    })
  );
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const target = (e.notification.data && e.notification.data.url) || '/';
  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      // Если приложение уже открыто — фокусируем его, иначе открываем новое окно.
      for (const c of clients) {
        if ('focus' in c) { c.focus(); c.navigate && c.navigate(target); return; }
      }
      if (self.clients.openWindow) return self.clients.openWindow(target);
    })
  );
});
