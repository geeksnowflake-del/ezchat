// EzChat 专用 Web Push Service Worker（支持 iPhone Safari 16.4+ PWA 离线锁屏通知）
self.addEventListener('push', function (event) {
  let payload = { title: 'EzChat 重要消息', body: '你收到一条新消息', url: './' };
  if (event.data) {
    try {
      payload = Object.assign(payload, event.data.json());
    } catch (_) {
      payload.body = event.data.text();
    }
  }

  const options = {
    body: payload.body,
    icon: './icons/Icon-192.png',
    badge: './icons/Icon-192.png',
    tag: 'ezchat-alert-' + (payload.sender_id || 'general'),
    renotify: true,
    data: { url: payload.url || './' },
  };

  event.waitUntil(self.registration.showNotification(payload.title, options));
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || './';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windowClients) {
      for (const client of windowClients) {
        if ('focus' in client) {
          return client.focus();
        }
      }
      if (clients.openWindow) {
        return clients.openWindow(targetUrl);
      }
    })
  );
});
