// Remembers whether Zyravex is installed/downloaded on THIS device+browser so the
// Download buttons can disappear. Browsers cannot see other devices.
const KEY = "zyravex.installed";
const listeners = new Set();
let deferredPrompt;

const safeGet = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };
const safeSet = on => { try { on ? localStorage.setItem(KEY, "1") : localStorage.removeItem(KEY); } catch { /* storage blocked */ } };

export const isStandalone = () =>
  matchMedia("(display-mode: standalone)").matches ||
  matchMedia("(display-mode: window-controls-overlay)").matches ||
  navigator.standalone === true;

export const isInstalled = () => isStandalone() || safeGet();

export function markInstalled(on = true) {
  safeSet(on);
  listeners.forEach(fn => fn(isInstalled()));
}
export const onInstallChange = fn => { listeners.add(fn); return () => listeners.delete(fn); };

export const takePrompt = () => { const p = deferredPrompt; deferredPrompt = undefined; return p; };
export const hasPrompt = () => Boolean(deferredPrompt);

export function initInstallState() {
  if (isStandalone()) safeSet(true);
  window.addEventListener("beforeinstallprompt", event => { event.preventDefault(); deferredPrompt = event; });
  window.addEventListener("appinstalled", () => { deferredPrompt = undefined; markInstalled(true); });
  matchMedia("(display-mode: standalone)").addEventListener?.("change", () => markInstalled(isStandalone() || safeGet()));
}

// Hide every [data-install-only] element once the app is installed; show [data-installed-only] instead.
export function syncInstallUi(root = document) {
  const installed = isInstalled();
  root.querySelectorAll("[data-install-only]").forEach(node => { node.hidden = installed; });
  root.querySelectorAll("[data-installed-only]").forEach(node => { node.hidden = !installed; });
}
