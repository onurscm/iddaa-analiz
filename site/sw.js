// Bu uygulama artık service worker kullanmıyor. Eski sürümden kalan kaydı ve önbellekleri
// temizleyip kendini kaldırır; ardından açık sayfaları ağdan yeniden yükler.
// (iOS Safari, service worker'ın önbellekten verdiği yönlendirilmiş sayfayı göstermeyip beyaz ekran açıyordu.)
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.map(k => caches.delete(k)));
    await self.registration.unregister();
    const clients = await self.clients.matchAll({ type: 'window' });
    clients.forEach(c => c.navigate(c.url));
  })());
});
