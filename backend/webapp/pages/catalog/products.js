import { el, card, action, description, html } from "../../js/core/dom.js";
import { api } from "../../js/core/api.js";
import { money } from "../../js/core/format.js";
import { comingSoon } from "./coming-soon.js";
import { outageCard } from "../../js/components/outage.js";

const fallbackImage = new URL("../../assets/img/camera.svg", import.meta.url).href;

function productCard(grid, product) {
  const box = card(grid, product.name, product.description);
  box.classList.add("product-card");
  const urls = (product.gallery_image_ids || []).map(id => "/catalog/gallery-images/" + encodeURIComponent(id));
  if (!urls.length && product.images?.length) {
    urls.push("/catalog/product-image?" + new URLSearchParams({ model_code: product.model_code, kind: product.images[0] }));
  }
  const picture = el("img", undefined, "product");
  picture.alt = product.name;
  picture.loading = "lazy";
  picture.src = urls[0] || fallbackImage;
  picture.addEventListener("error", () => { picture.src = fallbackImage; }, { once: true });
  box.prepend(picture);
  if (urls.length > 1) {
    let selected = 0;
    box.append(action("Next image", () => { selected = (selected + 1) % urls.length; picture.src = urls[selected]; }));
  }
  description(box, [
    ["Model", product.model_code],
    ["Price", product.price_minor == null ? "Coming soon" : money(product.price_minor)],
  ]);
}

// Renders the product grid into `container`. Empty catalog -> "coming soon" panel.
export async function renderProducts(container, { compact = false } = {}) {
  const holder = el("div", undefined, "products-holder");
  container.append(holder);
  const load = async () => {
    holder.replaceChildren(el("p", "Loading products…", "loading"));
    try {
      const rows = await api("/catalog/products");
      holder.replaceChildren();
      if (!rows.length) { holder.append(comingSoon({ compact })); return; }
      const grid = el("div", undefined, "cards product-grid");
      holder.append(grid);
      rows.forEach(product => productCard(grid, product));
    } catch (error) {
      if (error.kind === "outage") { holder.replaceChildren(outageCard(load, "Products can’t load right now. They’ll be back shortly.")); return; }
      const box = html(`<div class="state-box"><h3>We couldn’t load products</h3><p></p></div>`);
      box.querySelector("p").textContent = error.message;
      const retry = action("Try again", load);
      box.querySelector(".state-box").append(retry);
      holder.replaceChildren(box);
    }
  };
  await load();
}
