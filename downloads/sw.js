const CACHE = 'matrix-academy-v5.1.0';
const ASSETS = [
    './',
    'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css'
];

self.addEventListener('install', e => {
    e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)));
    self.skipWaiting();
});

self.addEventListener('activate', e => {
    e.waitUntil(
        caches.keys().then(keys =>
            Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
        )
    );
    self.clients.claim();
});

self.addEventListener('fetch', e => {
    const url = e.request.url;
    // HTML و JSON دائماً من الشبكة اولاً (للتحديثات)
    if (url.endsWith('.html') || url.endsWith('.json') || url.includes('invoice_version')) {
        e.respondWith(
            fetch(e.request).then(res => {
                if (res.ok && e.request.method === 'GET') {
                    const clone = res.clone();
                    caches.open(CACHE).then(c => c.put(e.request, clone));
                }
                return res;
            }).catch(() => caches.match(e.request))
        );
    } else {
        // باقي الموارد (CSS, خطوط, صور) من الكاش اولاً
        e.respondWith(
            caches.match(e.request).then(r => r || fetch(e.request).then(res => {
                if (res.ok && e.request.method === 'GET') {
                    const clone = res.clone();
                    caches.open(CACHE).then(c => c.put(e.request, clone));
                }
                return res;
            }))
        );
    }
});

// ===== تنبيهات فاتورة المصفوفة (تصل والتطبيق مغلق) =====
self.addEventListener('push', e => {
    let d = {}; try { d = e.data ? e.data.json() : {}; } catch {}
    e.waitUntil(self.registration.showNotification(d.title || 'فاتورة المصفوفة', { body: d.body || '', tag: d.tag, icon: 'icon-192.png', badge: 'icon-192.png', dir: 'rtl', lang: 'ar' }));
});
self.addEventListener('notificationclick', e => {
    e.notification.close();
    e.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(ws => {
        const w = ws.find(x => decodeURIComponent(x.url).includes('فاتورة_المصفوفة'));
        return w ? w.focus() : clients.openWindow('فاتورة_المصفوفة_v3.html');
    }));
});
