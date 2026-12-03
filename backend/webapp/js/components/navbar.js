import { state } from "../core/state.js";
import { icon, logoMark } from "../core/icons.js";
import { html } from "../core/dom.js";
import { openInstallDialog } from "./install-dialog.js";
import { signOut } from "../services/session.js";
import { syncInstallUi, onInstallChange } from "../services/install-state.js";
import { currentTheme, toggleTheme } from "../services/theme.js";

const markup = `
<div class="nav-inner">
  <a class="brand" href="#home" data-route="home">${logoMark(30)}<span>Zyravex</span></a>
  <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="primary-nav" aria-label="Open menu">${icon("menu", 24)}</button>
  <nav id="primary-nav" class="primary-nav" aria-label="Main navigation">
    <div class="nav-links">
      <a href="#home" data-route="home">Home</a>
      <a href="#products" data-route="products">Products</a>
      <a href="#pricing" data-route="pricing">Subscription</a>
      <a href="#dashboard" data-route="dashboard" id="dashboard-link" hidden>Dashboard</a>
    </div>
    <div class="nav-actions">
      <a href="#signin" data-route="signin" data-guest class="nav-signin">Sign in</a>
      <a href="#signup" data-route="signup" data-guest class="button sm">Get started</a>
      <button id="download" type="button" class="quiet sm" data-install-only>${icon("download", 18)} Download app</button>
      <button id="logout" type="button" class="quiet sm" hidden>Sign out</button>
    </div>
  </nav>
  <button class="theme-toggle" id="theme-toggle" type="button" aria-label="Switch to dark mode">${icon("moon", 20)}${icon("sun", 20)}</button>
</div>`;

export function initNavbar() {
  const header = document.getElementById("site-header");
  header.append(html(markup));
  const toggle = header.querySelector(".nav-toggle");
  const setOpen = open => {
    header.classList.toggle("menu-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  };
  toggle.addEventListener("click", () => setOpen(!header.classList.contains("menu-open")));
  header.querySelector("#download").addEventListener("click", () => { setOpen(false); openInstallDialog(); });
  const logout = header.querySelector("#logout");
  logout.addEventListener("click", async () => {
    logout.disabled = true;
    try { await signOut(); } finally { logout.disabled = false; }
  });
  const themeButton = header.querySelector("#theme-toggle");
  themeButton.querySelector(".icon:nth-of-type(1)").classList.add("moon");
  themeButton.querySelector(".icon:nth-of-type(2)").classList.add("sun");
  const syncTheme = () => {
    const dark = currentTheme() === "dark";
    themeButton.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
    themeButton.setAttribute("aria-pressed", String(dark));
    themeButton.title = dark ? "Light mode" : "Dark mode";
  };
  themeButton.addEventListener("click", toggleTheme);
  addEventListener("zyravex:theme", syncTheme);
  syncTheme();
  addEventListener("keydown", e => { if (e.key === "Escape") setOpen(false); });
  addEventListener("scroll", () => header.classList.toggle("scrolled", scrollY > 8), { passive: true });

  const syncAuth = () => {
    header.querySelector("#logout").hidden = !state.account;
    header.querySelector("#dashboard-link").hidden = !state.account;
    header.querySelectorAll("[data-guest]").forEach(node => { node.hidden = Boolean(state.account); });
  };
  addEventListener("zyravex:auth", syncAuth);
  addEventListener("zyravex:route", event => {
    setOpen(false);
    const view = event.detail.view;
    header.querySelectorAll(".nav-links a").forEach(link => {
      if (link.dataset.route === view) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  });
  onInstallChange(() => syncInstallUi(document));
  syncAuth();
  syncInstallUi(header);
}
