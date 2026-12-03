// Light / dark mode. Remembers the choice; follows the system setting until the user picks.
// The first paint is handled by the tiny script in index.html so there is no flash.
const KEY = "zyravex.theme";
const COLORS = { light: "#FFFFFF", dark: "#0A0F2C" }; // browser toolbar colour

const stored = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
const systemTheme = () => (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

export const currentTheme = () => document.documentElement.dataset.theme || systemTheme();

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", COLORS[theme]);
  window.dispatchEvent(new CustomEvent("zyravex:theme", { detail: { theme } }));
}

export function setTheme(theme) {
  try { localStorage.setItem(KEY, theme); } catch { /* storage blocked: still apply for this visit */ }
  applyTheme(theme);
}

export const toggleTheme = () => setTheme(currentTheme() === "dark" ? "light" : "dark");

export function initTheme() {
  applyTheme(stored() || systemTheme());
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => {
    if (!stored()) applyTheme(systemTheme());
  });
}
