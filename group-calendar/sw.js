/* Atomic, scope-limited shell cache. Private RPC responses and Telegram SDK are never cached here. */
'use strict';
const BUILD = '4.0.11';
const BASE = new URL('./',self.location.href);
const PREFIX = 'calendar-shell:' + BASE.pathname + ':';
const CACHE = PREFIX + BUILD;
const FILES = ['index.html','styles.css','config.js','transport.js','model.js','cache.js','app.js'];
const ASSETS = FILES.map(name=>new URL(name==='index.html'?name:name+'?v='+BUILD,BASE).href)
  .concat([new URL('assets/rilakkuma-theme-preview.png',BASE).href]);
const ALLOWED = new Set(ASSETS);
const INDEX = new URL('index.html',BASE).href;
self.addEventListener('install',event=>{
  event.waitUntil((async()=>{
    const cache=await caches.open(CACHE);
    try {
      await Promise.all(ASSETS.map(async url=>{
        const response=await fetch(new Request(url,{cache:'reload',credentials:'same-origin'}));
        if (!response.ok || response.redirected || new URL(response.url||url).origin!==BASE.origin) throw new Error('Incomplete calendar release');
        if (url===INDEX && !(await response.clone().text()).includes('data-calendar-build="'+BUILD+'"')) throw new Error('Mixed calendar release');
        await cache.put(url,response);
      }));
    } catch(error) {await caches.delete(CACHE);throw error;}
    // No skipWaiting: existing pages keep their matching scripts until closed.
  })());
});
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    const keys=await caches.keys();await Promise.all(keys.filter(k=>k.startsWith(PREFIX)&&k!==CACHE).map(k=>caches.delete(k)));
    await self.clients.claim();
  })());
});
self.addEventListener('fetch',event=>{
  const request=event.request,url=new URL(request.url);
  if (request.method!=='GET'||url.origin!==BASE.origin) return;
  const navigation=request.mode==='navigate'&&(url.pathname===BASE.pathname||url.pathname===new URL(INDEX).pathname);
  const target=navigation?INDEX:request.url;
  if (!navigation&&!ALLOWED.has(target)) return;
  event.respondWith((async()=>{
    const cache=await caches.open(CACHE),cached=await cache.match(target);
    if(cached)return cached;
    // Runtime fallback never writes an independently updated file into this release cache.
    return fetch(request);
  })());
});
