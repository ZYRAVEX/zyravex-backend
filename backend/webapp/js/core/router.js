import { state, statusBlocked } from "./state.js";
import { brand } from "../config.js";
import { syncInstallUi } from "../services/install-state.js";
import { reveal } from "./reveal.js";

// Each public route lazy-loads its page folder. To add a page: create
// pages/<name>/index.js (export render + styles) and add one line here.
const pageModules = {
  home: () => import("../../pages/home/index.js"),
  products: () => import("../../pages/catalog/index.js"),
  pricing: () => import("../../pages/pricing/index.js"),
  signin: () => import("../../pages/signin/index.js"),
  signup: () => import("../../pages/signup/index.js"),
  maintenance: () => import("../../pages/maintenance/index.js"),
};
const titles = {
  home: "AI security cameras that tell you what happened",
  products: "Products", pricing: "Plans & pricing",
  signin: "Sign in", signup: "Create your account", dashboard: "Dashboard",
  maintenance: "We’ll be right back",
};

const landing = () => document.getElementById("landing");
const workspace = () => document.getElementById("workspace");
const loadedCss = new Set();

export function loadCss(href) {
  if (!href || loadedCss.has(String(href))) return;
  loadedCss.add(String(href));
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = href;
  document.head.append(link);
}

export function markRoute(view, push = false) {
  // The status page never changes the address, so we can return to where the visitor was.
  if (view !== "maintenance" && location.hash.slice(1) !== view) history[push ? "pushState" : "replaceState"](null, "", "#" + view);
  document.title = (titles[view] || brand.name) + " · " + brand.name;
  window.dispatchEvent(new CustomEvent("zyravex:route", { detail: { view } }));
}

export async function openPublic(view, { push = false } = {}) {
  state.release();
  state.release = () => {};
  state.current = "";
  const stamp = ++state.revision;
  workspace().hidden = true;
  landing().hidden = false;
  if (state.account && ["signin", "signup"].includes(view)) view = "home";
  if (!pageModules[view]) view = "home";
  if (statusBlocked()) view = "maintenance";
  markRoute(view, push);

  const mod = await pageModules[view]();
  if (stamp !== state.revision) return;
  loadCss(mod.styles);
  const root = landing();
  root.dataset.view = view;
  root.replaceChildren();
  root.classList.remove("page-enter");
  void root.offsetWidth; // restart the entrance animation
  root.classList.add("page-enter");
  window.scrollTo({ top: 0 });
  const cleanup = await mod.render(root, { stamp });
  if (stamp !== state.revision) { cleanup?.(); return; }
  if (typeof cleanup === "function") state.release = cleanup;
  syncInstallUi(root);
  reveal(root);
}

// go("dashboard") opens the workspace; anything else is a public page.
export async function go(view, options) {
  if (statusBlocked()) return openPublic("maintenance");
  if (view === "dashboard") {
    if (!state.account) return openPublic("signin", options);
    const dash = await import("../../pages/dashboard/index.js");
    return dash.openDashboard();
  }
  return openPublic(view, options);
}
