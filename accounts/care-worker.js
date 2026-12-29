self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('push', event => event.waitUntil((async () => {
  const payload = event.data?.json() || {};
  const test = payload.test;
  const id = Number(payload.dose) || 0;
  await self.registration.showNotification(test ? 'Medigurdian · Test alert' : 'Medigurdian · Reminder', {
    body: test ? 'Your browser received this test. No dose is due from this alert.' : 'Open your schedule to check your reminders.',
    tag: test ? 'care-test' : 'care-' + id,
    icon: '/app-icon/192.png',
    timestamp: Date.now(),
    data: { id }
  });
  if (test) await fetch('/api/push-receipt/', {method:'POST', body:test, credentials:'omit'});
})()));
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const id = Number(event.notification.data?.id);
  event.waitUntil(clients.openWindow('/dashboard/' + (id ? '#dose-' + id : '#device-alerts')));
});
