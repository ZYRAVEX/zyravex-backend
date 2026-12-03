// The maintenance / outage page. Shown in place of the whole site when an admin switches
// maintenance mode on (only admins can sign in) or when the server can't be reached.
import { html, obj } from "../../js/core/dom.js";
import { icon } from "../../js/core/icons.js";
import { state } from "../../js/core/state.js";
import { notify } from "../../js/core/notify.js";
import { signIn } from "../../js/services/session.js";
import { checkNow } from "../../js/services/maintenance.js";
import { addPasswordToggle } from "../../js/components/password-toggle.js";

export const styles = new URL("./maintenance.css", import.meta.url).href;

// A gear outline as an SVG path (teeth around a ring, hole in the middle).
function gear(cx, cy, outer, inner, teeth, hole) {
  const step = (Math.PI * 2) / teeth, points = [];
  const at = (r, a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  for (let i = 0; i < teeth; i++) {
    const a = i * step;
    points.push(at(inner, a - step * 0.3), at(outer, a - step * 0.17), at(outer, a + step * 0.17), at(inner, a + step * 0.3));
  }
  const ring = "M" + points.map(p => p.map(n => n.toFixed(1)).join(" ")).join("L") + "Z";
  return `${ring}M${cx + hole} ${cy}A${hole} ${hole} 0 1 0 ${cx - hole} ${cy}A${hole} ${hole} 0 1 0 ${cx + hole} ${cy}Z`;
}

const art = () => `
<svg viewBox="0 0 440 340" role="presentation">
  <ellipse class="m-ground" cx="220" cy="304" rx="150" ry="14"/>
  <g class="rings" fill="none" stroke-width="2"><circle cx="220" cy="168" r="70"/><circle cx="220" cy="168" r="70"/><circle cx="220" cy="168" r="70"/></g>
  <g class="gears">
    <path class="gear g1" fill-rule="evenodd" d="${gear(96, 92, 46, 36, 10, 14)}"/>
    <path class="gear g2" fill-rule="evenodd" d="${gear(352, 232, 56, 45, 12, 17)}"/>
    <path class="gear g3" fill-rule="evenodd" d="${gear(356, 74, 30, 23, 8, 9)}"/>
  </g>
  <g class="m-camera">
    <rect class="m-mount" x="196" y="78" width="48" height="26" rx="8"/>
    <rect class="m-body" x="120" y="100" width="200" height="124" rx="40"/>
    <circle class="m-lens-ring" cx="220" cy="168" r="46"/>
    <circle class="m-lens" cx="220" cy="168" r="38"/>
    <circle class="m-pupil" cx="220" cy="168" r="14"/>
    <circle class="m-glint" cx="207" cy="155" r="5"/>
    <circle class="m-led" cx="296" cy="124" r="5"/>
  </g>
  <path class="m-beam" d="M220 168 L120 300 H320 Z"/>
  <g class="sparks"><circle cx="150" cy="60" r="3"/><circle cx="300" cy="40" r="2.5"/><circle cx="60" cy="210" r="3"/><circle cx="400" cy="150" r="2.5"/></g>
</svg>`;

export function render(root) {
  const outage = state.outage && !state.maintenance.enabled;
  root.dataset.kind = outage ? "outage" : "maintenance";
  const page = html(`
  <section class="maint" data-kind="${outage ? "outage" : "maintenance"}" aria-labelledby="maint-title">
    <div class="maint-art" aria-hidden="true">${art()}</div>
    <div class="maint-copy">
      <span class="pill maint-pill"><i class="live-dot"></i><span id="maint-pill"></span></span>
      <h1 id="maint-title"></h1>
      <p class="lede" id="maint-message"></p>
      <div class="maint-progress" role="progressbar" aria-label="Working on it"><span></span></div>
      <div class="row maint-actions"></div>
      <p class="maint-hint" id="maint-hint"></p>
      <form class="maint-admin" id="admin-login" hidden>
        <h2>Administrator sign in</h2>
        <label>Email or mobile<input name="identifier" autocomplete="username" required></label>
        <label>Password<input name="password" type="password" autocomplete="current-password" required></label>
        <div class="row"><button>Sign in as admin</button><button type="button" class="quiet" data-cancel>Cancel</button></div>
      </form>
    </div>
  </section>`);

  const set = (id, text) => { page.querySelector(id).textContent = text; };
  const actions = page.querySelector(".maint-actions");

  if (outage) {
    set("#maint-pill", "Reconnecting");
    set("#maint-title", "We can’t reach Zyravex right now");
    set("#maint-message", "Something between you and our servers isn’t responding. Your data is safe. We’re checking the connection again and will bring you back automatically.");
    set("#maint-hint", "Checking every few seconds.");
    page.querySelector("#admin-login").remove(); // admin sign-in only exists during maintenance
    const retry = html(`<button type="button" class="lg">${icon("pulse", 20)} Try again</button>`).firstElementChild;
    retry.addEventListener("click", async () => {
      retry.disabled = true;
      if (!(await checkNow())) notify("Still can’t reach Zyravex. We’ll keep trying.", true);
      retry.disabled = false;
    });
    actions.append(retry);
  } else {
    set("#maint-pill", "Scheduled maintenance");
    set("#maint-title", "We’ll be right back");
    set("#maint-message", state.maintenance.message || "We’re making Zyravex better. We’ll be back shortly.");
    set("#maint-hint", "This page refreshes by itself as soon as we’re done.");
    // The ONLY control during maintenance: administrators can still sign in.
    const adminButton = html(`<button type="button" class="quiet lg">${icon("lock", 20)} Admin sign in</button>`).firstElementChild;
    const form = page.querySelector("#admin-login");
    adminButton.addEventListener("click", () => {
      form.hidden = !form.hidden;
      if (!form.hidden) form.elements.identifier.focus();
    });
    form.querySelector("[data-cancel]").addEventListener("click", () => { form.hidden = true; });
    const remask = addPasswordToggle(form.elements.password);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const submit = form.querySelector("button:not([type=button])");
      if (submit.disabled) return;
      submit.disabled = true;
      const body = obj(new FormData(form));
      form.elements.password.value = "";
      remask(false);
      notify("");
      try { await signIn(body); }
      catch (error) { notify(error.message, true); }
      finally { submit.disabled = false; }
    });
    actions.append(adminButton);
  }
  root.append(page);
}
