// App entry point: wires the shell (navbar, footer), routing and the service worker.
import { state } from "./core/state.js";
import { notify } from "./core/notify.js";
import { go, openPublic } from "./core/router.js";
import { publicRoutes } from "./config.js";
import { initNavbar } from "./components/navbar.js";
import { initFooter } from "./components/footer.js";
import { initInstallState, syncInstallUi } from "./services/install-state.js";
import { handleSocialReturn } from "./services/session.js";

initInstallState();
initNavbar();
initFooter(state);
syncInstallUi();

// Any element with data-route="pricing" etc. navigates without a page reload.
document.addEventListener("click", event => {
  const link = event.target.closest("[data-route]");
  if (!link) return;
  event.preventDefault();
  notify("");
  go(link.dataset.route, { push: true });
});

let shown = "";
addEventListener("zyravex:route", e => { shown = e.detail.view; });
addEventListener("hashchange", () => {
  const view = location.hash.slice(1);
  if (view && view !== shown) go(publicRoutes.includes(view) || view === "dashboard" ? view : "home");
});
addEventListener("pagehide", () => state.release());

const initial = location.hash.slice(1);
openPublic(publicRoutes.includes(initial) ? initial : "home");
handleSocialReturn();

if ("serviceWorker" in navigator) navigator.serviceWorker.register("./sw.js").catch(() => {});
