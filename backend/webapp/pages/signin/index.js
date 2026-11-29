import { html, obj } from "../../js/core/dom.js";
import { notify } from "../../js/core/notify.js";
import { openPublic } from "../../js/core/router.js";
import { signIn, reset } from "../../js/services/session.js";
import { addPasswordToggle } from "../../js/components/password-toggle.js";
import { socialButtons } from "../../js/components/social-buttons.js";
import { authLayout } from "../_shared/auth-layout.js";

export const styles = new URL("./signin.css", import.meta.url).href;

export function render(root) {
  const slot = authLayout(root, {
    title: "Welcome back",
    intro: "Sign in to see your cameras, clips and alerts.",
    footer: `New to Zyravex? <a href="#signup" data-route="signup">Create a free account</a>`,
  });
  slot.append(socialButtons(), html(`<p class="or"><span>or use email or mobile</span></p>
    <form id="login">
      <label>Email or mobile<input autocomplete="username" name="identifier" required></label>
      <label>Password<input type="password" autocomplete="current-password" name="password" required></label>
      <div class="row between"><button>Sign in</button><a href="/reset-password">Forgot password?</a></div>
    </form>`));
  const form = slot.querySelector("#login");
  const remask = addPasswordToggle(form.elements.password);

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button:not([type=button])");
    if (button.disabled) return;
    button.disabled = true;
    const body = obj(new FormData(form));
    form.elements.password.value = "";
    remask(false);
    notify("");
    try { await signIn(body); }
    catch (error) { reset(); await openPublic("signin"); notify(error.message, true); }
    finally { button.disabled = false; }
  });
}
