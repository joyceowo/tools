/* Persistent snapshots contain display data only: never initData, hashes or tokens. */
(function(root, factory) {
  const api = factory(root);
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CalendarSnapshotCache = api;
})(typeof window !== 'undefined' ? window : globalThis, function(env) {
  'use strict';
  const MAX_AGE = 7 * 24 * 60 * 60 * 1000;
  const scriptUrl = env.document?.currentScript?.src;
  const assetBase = scriptUrl ? new URL('./', scriptUrl).href : null;
  let database, writes = Promise.resolve();
  const validId = id => typeof id === 'string' && /^[1-9]\d{0,15}$/.test(id);
  const validDate = d => typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) && !isNaN(Date.parse(d+'T00:00:00Z')) && new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
  function identityHint(tg, hash = '') {
    try {
      let user = tg?.initDataUnsafe?.user;
      if (!user) {
        const initData = tg?.initData || new URLSearchParams(hash.replace(/^#/, '')).get('tgWebAppData');
        if (initData) user = JSON.parse(new URLSearchParams(initData).get('user') || 'null');
      }
      const id = String(user?.id || ''); return validId(id) ? id : null;
    } catch (_) { return null; }
  }
  function key(backend, userId) {
    if (!validId(String(userId))) return null;
    try {
      const url = new URL(backend);
      if (url.origin !== 'https://script.google.com' || !/^\/macros\/s\/[A-Za-z0-9_-]+\/exec$/.test(url.pathname)) return null;
      return JSON.stringify([url.origin+url.pathname, String(userId)]);
    } catch (_) { return null; }
  }
  function sanitize(snapshot, userId) {
    try {
      if (snapshot?.schemaVersion !== 3 || snapshot.me?.UserID !== String(userId) || snapshot.me.Active !== true || !validId(String(userId))) return null;
      if (!Array.isArray(snapshot.events) || snapshot.events.length > 5000 || !Array.isArray(snapshot.members) || snapshot.members.length > 1000) return null;
      if (!validDate(snapshot.coverage?.start) || !validDate(snapshot.coverage?.end) || snapshot.coverage.start > snapshot.coverage.end) return null;
      const member = m => {
        if (!(validId(m.UserID) || m.UserID === 'shared') || typeof m.Name !== 'string' || m.Name.length > 60 || !/^#[a-f\d]{6}$/i.test(m.Color)) throw new Error('member');
        return {UserID:m.UserID,Name:m.Name,Color:m.Color,Active:m.Active===true,Available:m.Available===true};
      };
      const ids = new Set();
      const events = snapshot.events.map(e => {
        if (typeof e.EventID !== 'string' || !e.EventID || ids.has(e.EventID) || typeof e.Title !== 'string' || !e.Title || e.Title.length>120 || !validDate(e.StartDate) || !validDate(e.EndDate) || e.EndDate<e.StartDate) throw new Error('event');
        if (!Array.isArray(e.Members) || !e.Members.length || e.Members.length>100 || !e.Members.every(id=>validId(id)||id==='shared') || typeof e.UpdatedAt!=='string' || isNaN(Date.parse(e.UpdatedAt))) throw new Error('event');
        for (const time of [e.Time||'',e.EndTime||'']) if (typeof time!=='string' || !/^$|^([01]\d|2[0-3]):[0-5]\d$/.test(time)) throw new Error('time');
        if (e.Note !== undefined && (typeof e.Note!=='string'||e.Note.length>1000)) throw new Error('note');
        ids.add(e.EventID);
        return {EventID:e.EventID,Title:e.Title,StartDate:e.StartDate,EndDate:e.EndDate,Time:e.Time||'',EndTime:e.EndTime||'',Members:e.Members.slice(),Note:e.Note||'',UpdatedAt:e.UpdatedAt};
      });
      const clean = {schemaVersion:3,me:member(snapshot.me),members:snapshot.members.map(member),events,coverage:{start:snapshot.coverage.start,end:snapshot.coverage.end}};
      if (JSON.stringify(clean).length > 1000000) return null;
      return clean;
    } catch (_) { return null; }
  }
  function pack(snapshot, userId, now=Date.now()) {
    const clean=sanitize(snapshot,userId);return clean?{version:1,savedAt:now,snapshot:clean}:null;
  }
  function unpack(record, userId, now=Date.now()) {
    if (record?.version!==1 || !Number.isFinite(record.savedAt) || record.savedAt>now+60000 || now-record.savedAt>MAX_AGE) return null;
    const snapshot=sanitize(record.snapshot,userId);return snapshot?{snapshot,savedAt:record.savedAt}:null;
  }
  function open() {
    if (database) return database;
    database=new Promise(resolve=>{
      if (!env.indexedDB) {resolve(null);return;}
      let done=false;
      const finish=value=>{if(done){value?.close();return;}done=true;clearTimeout(timer);resolve(value);};
      const timer=setTimeout(()=>finish(null),1200);
      try {
        const request=env.indexedDB.open('telegram-group-calendar-snapshots',1);
        request.onupgradeneeded=()=>{if(!request.result.objectStoreNames.contains('snapshots'))request.result.createObjectStore('snapshots');};
        request.onsuccess=()=>{request.result.onversionchange=()=>request.result.close();finish(request.result);};
        request.onerror=request.onblocked=()=>finish(null);
      } catch (_) {finish(null);}
    });
    return database;
  }
  async function operation(mode, cacheKey, value) {
    const db=await open();if(!db||!cacheKey)return null;
    return new Promise(resolve=>{
      let done=false,tx,result=null;
      const finish=v=>{if(done)return;done=true;clearTimeout(timer);resolve(v);};
      const timer=setTimeout(()=>{try{tx?.abort();}catch(_){}finish(null);},1200);
      try {
        tx=db.transaction('snapshots',mode==='get'?'readonly':'readwrite');
        const store=tx.objectStore('snapshots');
        const request=mode==='get'?store.get(cacheKey):mode==='put'?store.put(value,cacheKey):store.delete(cacheKey);
        request.onsuccess=()=>{result=mode==='get'?request.result:true;};
        tx.oncomplete=()=>finish(result);tx.onerror=tx.onabort=()=>finish(null);
      } catch (_) {finish(null);}
    });
  }
  function enqueue(fn) {const task=writes.then(fn,fn);writes=task.catch(()=>null);return task;}
  function remove(cacheKey) {return enqueue(()=>operation('delete',cacheKey));}
  async function load(cacheKey,userId) {
    const record=await operation('get',cacheKey);const value=unpack(record,userId);
    if(record&&!value)await remove(cacheKey);return value;
  }
  function save(cacheKey,userId,snapshot) {
    const record=pack(snapshot,userId);if(!cacheKey||!record)return Promise.resolve(false);
    return enqueue(()=>operation('put',cacheKey,record));
  }
  async function registerShell() {
    try {
      if (!assetBase || !env.location?.href?.startsWith(assetBase) || !env.navigator?.serviceWorker || !/^https?:$/.test(env.location.protocol)) return false;
      const registration=await env.navigator.serviceWorker.register(new URL('sw.js',assetBase).href,{scope:assetBase,updateViaCache:'none'});
      registration.update().catch(()=>{});return true;
    } catch (_) {return false;}
  }
  return Object.freeze({identityHint,key,sanitize,pack,unpack,load,save,remove,registerShell,MAX_AGE});
});
