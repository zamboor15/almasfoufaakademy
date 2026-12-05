// تطبيق الزبون — تنبيهات تصل والتطبيق مغلق
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
    let d = {}; try { d = e.data ? e.data.json() : {}; } catch {}
    e.waitUntil(self.registration.showNotification(d.title || 'متاجري', { body: d.body || '', tag: d.tag, icon: 'icon-192.png', badge: 'icon-192.png', dir: 'rtl', lang: 'ar' }));
});
self.addEventListener('notificationclick', e => {
    e.notification.close();
    e.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(ws => ws.length ? ws[0].focus() : clients.openWindow('تطبيق_الزبون.html')));
});
