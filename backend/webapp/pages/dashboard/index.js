// Dashboard shell: sidebar + view switching.
// WHICH tabs a person sees is decided by the server (/workspace/manifest), never here.
// To add a tab: create views/<name>.js, import it, add it to `views`, and add the key to
// TAB_LABELS / ADMIN_TABS (or a task's `view`) in backend/api/tasks.py.
import { state } from "../../js/core/state.js";
import { el, action, empty } from "../../js/core/dom.js";
import { outageCard } from "../../js/components/outage.js";
import { markRoute, loadCss } from "../../js/core/router.js";
import { overview } from "./views/overview.js";
import { work } from "./views/work.js";
import { cameras } from "./views/cameras.js";
import { ownedDevices } from "./views/devices.js";
import { health } from "./views/health.js";
import { subscriptions } from "./views/subscriptions.js";
import { recordings } from "./views/recordings.js";
import { profile } from "./views/profile.js";
import { fleet } from "./views/fleet.js";
import { server } from "./views/server.js";
import { users } from "./views/users.js";
import { roles } from "./views/roles.js";
import { tasks } from "./views/tasks.js";
import { plans } from "./views/plans.js";
import { subs } from "./views/subs.js";
import { database } from "./views/database.js";
import { terminal } from "./views/terminal.js";
import { maintenance } from "./views/maintenance.js";
import { tickets } from "./views/support.js";
import { catalog } from "./views/catalog.js";

export const styles = new URL("./dashboard.css", import.meta.url).href;

// view key -> render function. A tab from the server whose key isn't here is ignored.
const views = {
  overview, work, cameras, devices: ownedDevices, health, subscriptions, recordings, profile,
  fleet, server, users, roles, tasks, plans, subs, maintenance, database, logs: terminal,
  support: tickets, catalog,
};

const MODE_LABELS = { admin: "Admin dashboard", consumer: "My workspace", staff: "Work dashboard" };
const knownTabs = () => state.tabs.filter(tab => views[tab.key]);

function shell() {
  const workspace = document.getElementById("workspace");
  if (workspace.dataset.ready) return;
  workspace.dataset.ready = "1";
  const aside = el("aside");
  aside.append(el("div", undefined, "aside-label"), el("nav"), el("div", undefined, "identity"));
  aside.querySelector(".aside-label").id = "workspace-label";
  aside.querySelector("nav").id = "navigation";
  aside.querySelector("nav").setAttribute("aria-label", "Workspace");
  aside.querySelector(".identity").id = "identity";
  const content = el("section", undefined, "content");
  content.id = "content";
  content.setAttribute("aria-live", "polite");
  workspace.append(aside, content);
}

function paintBadge(button, count) {
  button.querySelector(".badge")?.remove();
  if (count > 0) button.append(el("span", String(count), "badge"));
}

// Build (or refresh) the sidebar from state.tabs. With { badgesOnly } only counts update.
export function buildNavigation({ badgesOnly = false } = {}) {
  if (!state.account) return;
  loadCss(styles);
  shell();
  const tabs = knownTabs();
  if (badgesOnly) {
    for (const tab of tabs) {
      const button = document.querySelector(`#navigation button[data-view="${tab.key}"]`);
      if (button) paintBadge(button, tab.badge || 0);
    }
    return;
  }
  const account = state.account;
  const roleNames = (state.manifest?.roles || []).map(r => r.name);
  document.getElementById("identity").textContent =
    (account.display_name || account.username || account.email || "Signed in") + (roleNames.length ? " · " + roleNames.join(", ") : "");
  const roles = state.manifest?.roles || [];
  document.getElementById("workspace-label").textContent =
    state.mode === "staff" && roles.length === 1 ? roles[0].name + " dashboard" : MODE_LABELS[state.mode] || "Workspace";
  state.navItems = tabs.map(tab => [tab.key, tab.label]);
  const nodes = [];
  let group = "";
  for (const tab of tabs) {
    if (tab.group && tab.group !== group) nodes.push(el("div", tab.group, "nav-group"));
    if (tab.group !== undefined) group = tab.group;
    const button = action(tab.label, () => navigate(tab.key));
    button.dataset.view = tab.key;
    if (tab.key === state.current) button.setAttribute("aria-current", "page");
    paintBadge(button, tab.badge || 0);
    nodes.push(button);
  }
  document.getElementById("navigation").replaceChildren(...nodes);
  state.navigate = navigate;
}
state.rebuildNavigation = buildNavigation;

export function openDashboard() {
  if (!state.account) return;
  markRoute("dashboard");
  document.getElementById("landing").hidden = true;
  document.getElementById("workspace").hidden = false;
  window.scrollTo({ top: 0 });
  return navigate("overview");
}

export async function navigate(view) {
  if (!views[view] || !state.tabs.some(tab => tab.key === view)) view = "overview";
  state.release();
  state.release = () => {};
  state.current = view;
  const stamp = ++state.revision;
  for (const button of document.querySelectorAll("#navigation button")) {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  const label = state.tabs.find(tab => tab.key === view)?.label || view;
  const page = el("div", undefined, "view");
  page.append(el("h1", label));
  const loading = el("p", "Loading…", "loading");
  page.append(loading);
  document.getElementById("content").replaceChildren(page);
  try { await views[view](page); }
  catch (error) {
    if (stamp !== state.revision) return;
    if (error.kind === "outage") page.append(outageCard(() => navigate(view)));
    else if (error.kind !== "maintenance") empty(page, error.message);
  }
  finally { loading.remove(); }
}

