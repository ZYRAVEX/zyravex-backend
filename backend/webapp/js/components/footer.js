import { html } from "../core/dom.js";
import { logoMark } from "../core/icons.js";
import { openInstallDialog } from "./install-dialog.js";
import { isInstalled, isStandalone, markInstalled, onInstallChange } from "../services/install-state.js";

const markup = `
<div class="footer-grid">
  <div class="footer-brand">
    <a class="brand" href="#home" data-route="home">${logoMark(28)}<span>Zyravex</span></a>
    <p>Smart cameras that watch for what matters, so you don’t have to watch every minute.</p>
  </div>
  <nav aria-label="Product"><h3>Product</h3>
    <a href="#home" data-route="home">Home</a>
    <a href="#products" data-route="products">Products</a>
    <a href="#pricing" data-route="pricing">Subscription</a>
  </nav>
  <nav aria-label="Account"><h3>Account</h3>
    <a href="#signup" data-route="signup" data-guest>Create account</a>
    <a href="#signin" data-route="signin" data-guest>Sign in</a>
    <a href="#dashboard" data-route="dashboard" data-auth hidden>Dashboard</a>
  </nav>
  <nav aria-label="App"><h3>App</h3>
    <button id="install" class="link-button" type="button" data-install-only>Download app</button>
    <span class="installed-note" data-installed-only hidden>App installed on this device</span>
    <button id="reinstall" class="link-button" type="button" hidden>Not installed? Show download</button>
  </nav>
</div>
<div class="footer-base"><small>© <span id="year"></span> Zyravex. All rights reserved.</small></div>`;

export function initFooter(state) {
  const footer = document.getElementById("site-footer");
  footer.append(html(markup));
  footer.querySelector("#year").textContent = new Date().getFullYear();
  footer.querySelector("#install").addEventListener("click", openInstallDialog);
  const reinstall = footer.querySelector("#reinstall");
  reinstall.addEventListener("click", () => markInstalled(false));
  const sync = () => { reinstall.hidden = !isInstalled() || isStandalone(); };
  onInstallChange(sync);
  sync();
  addEventListener("zyravex:auth", () => {
    footer.querySelectorAll("[data-guest]").forEach(n => { n.hidden = Boolean(state.account); });
    footer.querySelectorAll("[data-auth]").forEach(n => { n.hidden = !state.account; });
  });
}
