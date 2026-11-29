// Dashboard shell: sidebar, view switching and which tabs each role can see.
// To add a tab: create views/<name>.js, import it here, add it to `pages` and links().
import { state, allowed, sysAdmin } from "../../js/core/state.js";
import { el, action, empty } from "../../js/core/dom.js";
import { markRoute, loadCss } from "../../js/core/router.js";
import { overview } from "./views/overview.js";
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
import { tickets } from "./views/support.js";
import { catalog } from "./views/catalog.js";

export const styles = new URL("./dashboard.css", import.meta.url).href;

const pages = {
  overview: ["Overview", overview],
  cameras: ["Live cameras", cameras],
  devices: ["My devices", ownedDevices],
  health: ["Device health", health],
  subscriptions: ["Subscriptions", subscriptions],
  recordings: ["Recordings", recordings],
  profile: ["My profile", profile],
  fleet: ["Device operations", fleet],
  server: ["Server health", server],
  users: ["Users", users],
  roles: ["Roles", roles],
  support: ["Support", tickets],
  catalog: ["Product catalog", catalog],
};

function links() {
  const tabs = ["overview"];
  if (state.consumerMode) tabs.push("cameras", "devices", "health", "subscriptions", "recordings");
  tabs.push("profile");
  if (["device.register", "device.test", "catalog.edit", "catalog.publish"].some(allowed)) tabs.push("fleet");
  if (sysAdmin()) tabs.push("health", "server", "users", "roles");
  if (state.consumerMode || state.support || sysAdmin()) tabs.push("support");
  return [...tabs, "catalog"];
}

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

export function buildNavigation() {
  loadCss(styles);
  shell();
  const account = state.account;
  document.getElementById("identity").textContent = account.username || account.email || "Signed in";
  document.getElementById("workspace-label").textContent =
    sysAdmin() ? "Admin dashboard" : state.consumerMode ? "My workspace" : "Operations";
  state.navItems = links().map(view => [view, pages[view][0]]);
  document.getElementById("navigation").replaceChildren(...links().map(view => {
    const button = action(pages[view][0], () => navigate(view));
    button.dataset.view = view;
    return button;
  }));
  state.navigate = navigate;
}

export function openDashboard() {
  if (!state.account) return;
  markRoute("dashboard");
  document.getElementById("landing").hidden = true;
  document.getElementById("workspace").hidden = false;
  window.scrollTo({ top: 0 });
  return navigate("overview");
}

export async function navigate(view) {
  state.release();
  state.release = () => {};
  state.current = view;
  const stamp = ++state.revision;
  for (const button of document.querySelectorAll("#navigation button")) {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  const page = el("div", undefined, "view");
  page.append(el("h1", pages[view][0]));
  const loading = el("p", "Loading…", "loading");
  page.append(loading);
  const content = document.getElementById("content");
  content.replaceChildren(page);
  try { await pages[view][1](page); }
  catch (error) { if (stamp === state.revision) empty(page, error.message); }
  finally { loading.remove(); }
}
