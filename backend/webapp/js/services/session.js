// Sign in / sign out / restore session. The only place that creates or clears the session.
import { state } from "../core/state.js";
import { api } from "../core/api.js";
import { notify } from "../core/notify.js";
import { openPublic } from "../core/router.js";
import { applyManifest } from "./workspace.js";
import { resumePendingPlan } from "./subscribe.js";

const announce = () => window.dispatchEvent(new Event("zyravex:auth"));

export function reset() {
  state.release();
  state.release = () => {};
  state.revision++;
  state.token = "";
  state.account = undefined;
  state.manifest = null;
  state.mode = "";
  state.tabs = [];
  state.grants = [];
  state.support = false;
  state.consumerMode = false;
  state.isConsumerAccount = false;
  state.current = "";
  document.getElementById("content")?.replaceChildren();
  document.getElementById("navigation")?.replaceChildren();
  announce();
  return openPublic("home");
}

export async function signIn(body) {
  await openSession((await api("/auth/login", "POST", body)).access_token);
}

export async function openSession(accessToken) {
  state.token = accessToken;
  try {
    const manifest = await api("/workspace/manifest");
    if (manifest.maintenance.enabled && manifest.account.role !== "superadmin") {
      throw new Error("Zyravex is in maintenance. Only administrators can sign in right now.");
    }
    applyManifest(manifest);
  } catch (error) {
    state.token = "";
    state.account = undefined;
    throw error;
  }
  const dashboard = await import("../../pages/dashboard/index.js");
  dashboard.buildNavigation();
  announce();
  await dashboard.openDashboard();
  resumePendingPlan();
}

export async function signOut() {
  try {
    if (state.token) await api("/auth/logout", "POST");
    await reset();
    notify("You signed out.");
  } catch {
    await reset();
    notify("Local session cleared. Server sign-out could not be confirmed.", true);
  }
}

// Handles the ?social=complete redirect from Google/Apple/Microsoft sign-in.
export function handleSocialReturn() {
  const result = new URLSearchParams(window.location.search).get("social");
  if (!result) return false;
  history.replaceState(null, "", window.location.pathname + window.location.hash);
  if (result === "complete") {
    api("/webapp/social/redeem", "POST").then(r => openSession(r.access_token))
      .catch(error => { reset(); openPublic("signin"); notify(error.message, true); });
  } else notify("Sign-in could not be completed. If you already have an account, use your existing sign-in method.", true);
  return result === "complete";
}

window.addEventListener("zyravex:unauthorized", () => reset());
