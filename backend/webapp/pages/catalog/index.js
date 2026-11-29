import { html } from "../../js/core/dom.js";
import { renderProducts } from "./products.js";

export const styles = new URL("./catalog.css", import.meta.url).href;

export async function render(root) {
  root.append(html(`
    <header class="page-head container">
      
      <h1>Cameras that understand what they see</h1>
      <p class="lede">Every Zyravex device is tested before it’s listed, then paired to your account with a one-time code.</p>
    </header>
    <div class="container catalog-body" id="public-catalog" aria-live="polite"></div>`));
  await renderProducts(root.querySelector("#public-catalog"));
}
