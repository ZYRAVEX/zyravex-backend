import { html, obj } from "../../js/core/dom.js";
import { api } from "../../js/core/api.js";
import { notify } from "../../js/core/notify.js";
import { openPublic } from "../../js/core/router.js";
import { signIn, reset } from "../../js/services/session.js";
import { fillCountries, prepareMobile } from "../../js/services/countries.js";
import { getPendingPlan } from "../../js/services/subscribe.js";
import { addPasswordToggle } from "../../js/components/password-toggle.js";
import { socialButtons } from "../../js/components/social-buttons.js";
import { authLayout } from "../_shared/auth-layout.js";

export const styles = new URL("./signup.css", import.meta.url).href;

export async function render(root, { stamp } = {}) {
  const slot = authLayout(root, {
    title: "Create your account",
    intro: "Free to start. Add cameras, save clips and upgrade whenever you’re ready.",
    footer: `Already registered? <a href="#signin" data-route="signin">Sign in</a>`,
  });
  const pending = getPendingPlan();
  if (pending) {
    const banner = html(`<p class="plan-banner"></p>`);
    banner.querySelector("p").textContent = "You picked the " + pending.name + " plan. Create your account and we’ll pick up from there.";
    slot.append(banner);
  }
  slot.append(socialButtons(), html(`<p class="or"><span>or sign up with your details</span></p>
    <form id="register">
      <div class="field-grid">
        <label>First name<input name="first_name" autocomplete="given-name" required maxlength="80"></label>
        <label>Last name<input name="last_name" autocomplete="family-name" required maxlength="80"></label>
        <label>Username<input name="username" autocomplete="username" required minlength="3" maxlength="40" pattern="[A-Za-z0-9_]+"></label>
        <label>Email<input name="email" type="email" autocomplete="email" required maxlength="254"></label>
        <label>Country and dialing code<select name="country" autocomplete="tel-country-code" required><option value="">Loading countries…</option></select></label>
        <label>Mobile number<input name="mobile" type="tel" autocomplete="tel-national" required maxlength="32"></label>
        <label>Password<input name="password" type="password" autocomplete="new-password" required></label>
        <label>Confirm password<input name="confirm_password" type="password" autocomplete="new-password" required></label>
      </div>
      <button>Create account</button>
    </form>`));
  const form = slot.querySelector("#register");
  for (const name of ["password", "confirm_password"]) addPasswordToggle(form.elements[name]);

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button:not([type=button])");
    if (button.disabled) return;
    const body = obj(new FormData(form));
    if (body.password !== body.confirm_password) { notify("Passwords do not match.", true); return; }
    delete body.confirm_password;
    button.disabled = true;
    notify("");
    let created = false;
    try {
      prepareMobile(body);
      await api("/webapp/signup", "POST", body);
      const defaultCountry = form.elements.country.value;
      created = true;
      form.reset();
      form.elements.country.value = defaultCountry || "IN";
      await signIn({ identifier: body.email, password: body.password });
      notify("Account created. Welcome to Zyravex.");
    } catch (error) {
      if (created) {
        reset();
        await openPublic("signin");
        notify("Account created. Sign in to continue. " + error.message, true);
      } else notify(error.message, true);
    } finally { button.disabled = false; }
  });

  try { await fillCountries(form.elements.country); }
  catch (error) { if (stamp === undefined || document.contains(form)) notify(error.message, true); }
}
