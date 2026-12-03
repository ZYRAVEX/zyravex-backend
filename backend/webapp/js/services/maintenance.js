// Maintenance mode and outage handling.
//  - maintenance: an admin switched it on; only admins can use the site.
//  - outage: the server can't be reached; show the same page with "try again".
import { state, statusBlocked } from "../core/state.js";
import { openPublic, go } from "../core/router.js";
import { reset } from "./session.js";

const HEALTH_TIMEOUT = 4000;
const RECOVERY_MS = 5000;
let recoveryTimer;

export async function ping() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), HEALTH_TIMEOUT);
  try {
    const response = await fetch("/health", { cache: "no-store", signal: controller.signal });
    return response.ok;
  } catch { return false; } finally { clearTimeout(timer); }
}

// Reflect the status on <body> so CSS can hide navigation, and show the admin banner.
export function syncBodyFlags() {
  const maintenanceBlock = state.maintenance.enabled && state.account?.role !== "superadmin";
  document.body.toggleAttribute("data-maintenance", maintenanceBlock);
  document.body.toggleAttribute("data-outage", state.outage && !maintenanceBlock);
  const banner = document.getElementById("site-banner");
  if (!banner) return;
  const show = state.maintenance.enabled && state.account?.role === "superadmin";
  banner.hidden = !show;
  if (show && !banner.firstChild) {
    const manage = document.createElement("button");
    manage.type = "button";
    manage.textContent = "Manage";
    manage.addEventListener("click", async () => { await go("dashboard"); state.navigate?.("maintenance"); });
    banner.append("Maintenance mode is ON. Visitors see the maintenance page and only administrators can sign in.", manage);
  }
}

const statusPageShown = () => document.getElementById("landing")?.dataset.view === "maintenance";

export async function recover() {
  clearInterval(recoveryTimer);
  recoveryTimer = undefined;
  state.outage = false;
  syncBodyFlags();
  if (state.account) await go("dashboard");
  else {
    const view = location.hash.slice(1);
    await openPublic(view && view !== "maintenance" ? view : "home");
  }
}

export async function checkNow() {
  if (!(await ping())) return false;
  state.outage = false;
  if (state.maintenance.enabled && state.account?.role !== "superadmin") return true; // still in maintenance
  await recover();
  return true;
}

function watchForRecovery() {
  if (recoveryTimer) return;
  recoveryTimer = setInterval(async () => { if (await ping()) { await checkNow(); } }, RECOVERY_MS);
}

// Called with the latest maintenance flag from the server.
export function setMaintenance(enabled, message = "") {
  const before = state.maintenance;
  state.maintenance = { enabled, message };
  syncBodyFlags();
  const blocked = enabled && state.account?.role !== "superadmin";
  if (blocked) {
    if (state.account) reset(); // a signed-in non-admin is signed out locally; reset() shows the page
    else if (!statusPageShown() || before.message !== message) openPublic("maintenance");
  } else if (before.enabled && !enabled && statusPageShown()) {
    recover();
  }
}

export function initStatus() {
  addEventListener("zyravex:maintenance", event => setMaintenance(true, event.detail?.message || state.maintenance.message));
  addEventListener("zyravex:auth", syncBodyFlags);
  addEventListener("zyravex:outage", async () => {
    if (state.outage || statusBlocked()) return;
    if (await ping()) return; // only one endpoint failed: that page shows its own inline message
    state.outage = true;
    syncBodyFlags();
    openPublic("maintenance");
    watchForRecovery();
  });
  addEventListener("online", () => { if (state.outage) checkNow(); });
}

export async function bootStatus() {
  try {
    const response = await fetch("/webapp/status", { cache: "no-store" });
    if (!response.ok) throw new Error("status");
    const status = await response.json();
    state.maintenance = { enabled: status.maintenance, message: status.message };
  } catch {
    state.outage = true;
    watchForRecovery();
  }
  syncBodyFlags();
}
