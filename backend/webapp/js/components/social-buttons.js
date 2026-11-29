import { api } from "../core/api.js";
import { html } from "../core/dom.js";

const providers = [
  ["google", "Continue with Google"],
  ["apple", "Continue with Apple"],
  ["microsoft", "Continue with Microsoft (Outlook)"],
];
let enabledPromise;
const loadEnabled = () => enabledPromise ||= api("/webapp/social/providers")
  .then(({ providers }) => new Set(providers)).catch(() => new Set());

// Returns a fragment with the three provider buttons + a status line.
export function socialButtons() {
  const fragment = html(`
    <div class="social-buttons" aria-label="Account providers">
      ${providers.map(([id, text]) => `<button type="button" class="quiet" data-provider="${id}" disabled>${text}</button>`).join("")}
    </div>
    <p class="social-status">Checking provider setup…</p>`);
  const buttons = [...fragment.querySelectorAll("[data-provider]")];
  const status = fragment.querySelector(".social-status");
  loadEnabled().then(enabled => {
    for (const button of buttons) {
      const provider = button.dataset.provider;
      button.disabled = !enabled.has(provider);
      if (button.disabled) button.textContent += " · Unavailable";
      else button.addEventListener("click", () => window.location.assign("/webapp/social/" + provider + "/start"));
    }
    status.hidden = enabled.size === 3;
    status.textContent = enabled.size
      ? "Some providers still need setup."
      : "Social sign-in is awaiting setup. You can continue with your Zyravex account details.";
  });
  return fragment;
}
