import { renderProducts } from "../../catalog/products.js";

// Dashboard "Product catalog" tab. The grid itself lives in pages/catalog/products.js.
export async function catalog(page) {
  await renderProducts(page, { compact: true });
}
