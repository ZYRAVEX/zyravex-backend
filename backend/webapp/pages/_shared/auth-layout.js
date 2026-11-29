import { html } from "../../js/core/dom.js";
import { icon } from "../../js/core/icons.js";
import { loadCss } from "../../js/core/router.js";

const styles = new URL("./auth.css", import.meta.url).href;

// Two-column auth screen: brand panel on the left, form on the right.
// Returns the element where the page should append its form.
export function authLayout(root, { title, intro, footer }) {
  loadCss(styles);
  const node = html(`
  <div class="auth">
    <aside class="auth-side on-dark" aria-hidden="true">
      <div class="auth-side-inner">
        <h2>Cameras that pay attention.</h2>
        <ul>
          <li>${icon("eye", 20)}<span>AI spots people and vehicles, not shadows</span></li>
          <li>${icon("bell", 20)}<span>Alerts only when something needs you</span></li>
          <li>${icon("film", 20)}<span>Clips saved to your account</span></li>
        </ul>
        <svg class="auth-boxes" viewBox="0 0 280 150"><rect pathLength="1" x="14" y="20" width="128" height="104" rx="6"/><rect pathLength="1" x="152" y="52" width="112" height="72" rx="6"/><text x="20" y="14">person</text><text x="158" y="46">vehicle</text></svg>
      </div>
    </aside>
    <section class="auth-main">
      <div class="auth-card">
        <h1>${title}</h1>
        <p class="lede">${intro}</p>
        <div class="auth-slot"></div>
        <p class="auth-footer">${footer}</p>
      </div>
    </section>
  </div>`);
  const slot = node.querySelector(".auth-slot");
  root.append(node);
  return slot;
}
