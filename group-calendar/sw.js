/* Retire only this path's old shell cache after importing the original frontend. */
'use strict';
const PREFIX = 'calendar-shell:' + new URL('./', self.location.href).pathname + ':';
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => key.startsWith(PREFIX)).map(key => caches.delete(key)));
    await self.clients.claim();
    await self.registration.unregister();
  })());
});
// No fetch handler: all requests use the network. IndexedDB snapshots remain untouched.
