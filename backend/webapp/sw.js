"use strict";
// Bump the version whenever you change any file listed below.
const cacheName = "zyravex-shell-v14";
const assets = /* ASSETS:START */ [
  "./assets/fonts/bricolage-grotesque-latin-wght-normal.woff2",
  "./assets/fonts/figtree-latin-wght-normal.woff2",
  "./assets/img/camera.svg",
  "./css/animations.css",
  "./css/base.css",
  "./css/components.css",
  "./css/layout.css",
  "./css/tokens.css",
  "./icons/apple-touch-icon.png",
  "./icons/favicon-32.png",
  "./icons/favicon.ico",
  "./icons/favicon.svg",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/maskable-512.png",
  "./js/components/footer.js",
  "./js/components/install-dialog.js",
  "./js/components/navbar.js",
  "./js/components/outage.js",
  "./js/components/password-toggle.js",
  "./js/components/social-buttons.js",
  "./js/config.js",
  "./js/core/api.js",
  "./js/core/dom.js",
  "./js/core/format.js",
  "./js/core/icons.js",
  "./js/core/notify.js",
  "./js/core/reveal.js",
  "./js/core/router.js",
  "./js/core/state.js",
  "./js/main.js",
  "./js/services/countries.js",
  "./js/services/install-state.js",
  "./js/services/live.js",
  "./js/services/maintenance.js",
  "./js/services/session.js",
  "./js/services/subscribe.js",
  "./js/services/theme.js",
  "./js/services/workspace.js",
  "./manifest.webmanifest",
  "./pages/_shared/auth-layout.js",
  "./pages/_shared/auth.css",
  "./pages/catalog/catalog.css",
  "./pages/catalog/coming-soon.js",
  "./pages/catalog/index.js",
  "./pages/catalog/products.js",
  "./pages/dashboard/dashboard.css",
  "./pages/dashboard/index.js",
  "./pages/dashboard/shared.js",
  "./pages/dashboard/views/admin-lists.css",
  "./pages/dashboard/views/admin-tools.css",
  "./pages/dashboard/views/cameras.js",
  "./pages/dashboard/views/catalog.js",
  "./pages/dashboard/views/database.css",
  "./pages/dashboard/views/database.js",
  "./pages/dashboard/views/devices.js",
  "./pages/dashboard/views/fleet.js",
  "./pages/dashboard/views/health.js",
  "./pages/dashboard/views/maintenance.js",
  "./pages/dashboard/views/overview.js",
  "./pages/dashboard/views/plans.js",
  "./pages/dashboard/views/profile.js",
  "./pages/dashboard/views/recordings.js",
  "./pages/dashboard/views/roles.js",
  "./pages/dashboard/views/server.js",
  "./pages/dashboard/views/subs.js",
  "./pages/dashboard/views/subscriptions.js",
  "./pages/dashboard/views/support.js",
  "./pages/dashboard/views/tasks.js",
  "./pages/dashboard/views/terminal.css",
  "./pages/dashboard/views/terminal.js",
  "./pages/dashboard/views/users.js",
  "./pages/dashboard/views/work.js",
  "./pages/home/hero-scene.js",
  "./pages/home/home.css",
  "./pages/home/index.js",
  "./pages/maintenance/index.js",
  "./pages/maintenance/maintenance.css",
  "./pages/pricing/faqs.js",
  "./pages/pricing/index.js",
  "./pages/pricing/pricing.css",
  "./pages/signin/index.js",
  "./pages/signin/signin.css",
  "./pages/signup/index.js",
  "./pages/signup/signup.css"
] /* ASSETS:END */;
const scope = self.registration.scope;
self.addEventListener("install", event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(["./", "./index.html", ...assets])));
  self.skipWaiting();
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("zyravex-shell-") && key !== cacheName).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
// Network first, fall back to the cached app shell when offline. Only files under /app/ are touched; API calls are never cached.
self.addEventListener("fetch", event => {
  const { request } = event;
  if (request.method !== "GET" || !request.url.startsWith(scope)) return;
  event.respondWith(fetch(request).then(response => {
    if (response.ok) { const copy = response.clone(); caches.open(cacheName).then(cache => cache.put(request, copy)); }
    return response;
  }).catch(() => caches.match(request).then(hit => hit || (request.mode === "navigate" ? caches.match("./index.html") : Response.error()))));
});
