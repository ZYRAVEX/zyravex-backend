import { currency } from "../config.js";

export const date = v => v == null ? "—" : new Date(v * 1000).toLocaleString();
export const bytes = v => v == null ? "—" : (v / 1048576).toFixed(1) + " MiB";

// money(29900) -> "₹299"   (minor units in, display string out)
export function money(minor) {
  const major = minor / 100;
  return new Intl.NumberFormat(currency.locale, {
    style: "currency",
    currency: currency.code,
    maximumFractionDigits: Number.isInteger(major) ? 0 : 2,
  }).format(major);
}
