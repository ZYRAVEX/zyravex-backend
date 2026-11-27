"use strict";
const cacheName = "zyravex-shell-v7";
const assets = ["./","./index.html","./styles.css","./app.js","./manifest.webmanifest","./icons/icon-192.png","./icons/icon-512.png","./icons/maskable-512.png"];
const urls = new Set(assets.map(path=>new URL(path,self.registration.scope).href));
self.addEventListener("install",event=>{
  event.waitUntil(caches.open(cacheName).then(cache=>cache.addAll(assets)));
});
self.addEventListener("activate",event=>{
  event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith("zyravex-shell-")&&key!==cacheName).map(key=>caches.delete(key)))));
});
self.addEventListener("fetch",event=>{
  if (event.request.method !== "GET" || !urls.has(event.request.url)) return;
  event.respondWith(fetch(event.request).catch(()=>caches.match(event.request).then(response=>response || Response.error())));
});
