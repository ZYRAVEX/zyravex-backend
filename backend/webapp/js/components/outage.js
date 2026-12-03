import { html } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { loadCss } from "../core/router.js";

const styles = new URL("../../pages/maintenance/maintenance.css", import.meta.url).href;

// Small animated card shown IN PLACE of a page section that can't load (server error / gateway down).
// `retry` is called when the visitor presses "Try again".
export function outageCard(retry, text = "This part of Zyravex can’t load right now. Your data is safe, and it should be back shortly.") {
  loadCss(styles);
  const card = html(`
    <div class="outage-card" role="status">
      <span class="outage-icon">${icon("wrench", 26)}</span>
      <div><h3>This page is taking a break</h3><p></p><button type="button" class="quiet sm">Try again</button></div>
    </div>`).firstElementChild;
  card.querySelector("p").textContent = text;
  card.querySelector("button").addEventListener("click", retry);
  return card;
}
