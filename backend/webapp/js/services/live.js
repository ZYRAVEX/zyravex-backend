// Keeps the open app in step with the server. Every few seconds it asks for the
// latest manifest (signed in) or the maintenance flag (signed out). When an admin
// changes someone's role or tasks, that person's sidebar rebuilds by itself.
import { state } from "../core/state.js";
import { api } from "../core/api.js";
import { notify } from "../core/notify.js";
import { applyManifest } from "./workspace.js";
import { setMaintenance } from "./maintenance.js";

const INTERVAL = 5000;
let busy = false;

function onManifest(manifest) {
  const changed = applyManifest(manifest);
  setMaintenance(manifest.maintenance.enabled, manifest.maintenance.message);
  if (!state.account) return; // maintenance just signed us out
  if (changed) {
    state.rebuildNavigation?.();
    const stillThere = state.tabs.some(tab => tab.key === state.current);
    const onDashboard = !document.getElementById("workspace").hidden;
    // Admins make these changes themselves, so don't tell them "an administrator updated your access".
    if (onDashboard && state.mode !== "admin") {
      notify("An administrator updated your access. Your dashboard has been refreshed.");
      if (!stillThere) state.navigate?.("overview");
      else if (state.current === "overview") state.navigate?.("overview");
    }
  } else state.rebuildNavigation?.({ badgesOnly: true });
}

export async function refreshNow() {
  if (busy || document.hidden || state.outage) return;
  busy = true;
  try {
    if (state.token) onManifest(await api("/workspace/manifest"));
    else {
      let response;
      try { response = await fetch("/webapp/status", { cache: "no-store" }); }
      catch { window.dispatchEvent(new Event("zyravex:outage")); return; }
      if (response.ok) {
        const status = await response.json();
        if (status.maintenance !== state.maintenance.enabled) setMaintenance(status.maintenance, status.message);
      }
    }
  } catch { /* api() already raised the maintenance / outage events */ }
  finally { busy = false; }
}

export function startLive() {
  setInterval(refreshNow, INTERVAL);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshNow(); });
  addEventListener("focus", refreshNow);
}
