import { html } from "../../js/core/dom.js";
import { state } from "../../js/core/state.js";
import { icon } from "../../js/core/icons.js";

// Shown when no products are published yet. Edit the copy below when devices launch.
export function comingSoon({ compact = false } = {}) {
  const signedIn = Boolean(state.account);
  const actions = signedIn
    ? (state.consumerMode ? `<button type="button" data-open-devices>Pair a device you own</button>` : "")
    : `<a class="button" href="#signup" data-route="signup">Create a free account</a>
       <a class="button quiet" href="#pricing" data-route="pricing">See plans</a>`;
  const node = html(`
  <section class="coming-soon${compact ? " compact" : ""}" aria-labelledby="cs-title">
    <div class="cs-art" aria-hidden="true">
      <svg viewBox="0 0 360 300">
        <g class="cs-rings" fill="none" stroke="#5B4DF5" stroke-width="1.5">
          <circle cx="180" cy="150" r="60"/><circle cx="180" cy="150" r="60"/><circle cx="180" cy="150" r="60"/>
        </g>
        <g class="cs-camera">
          <rect x="158" y="66" width="44" height="22" rx="7" fill="#C7CCEC"/>
          <rect x="84" y="92" width="192" height="116" rx="38" fill="#fff" stroke="#C7CCEC" stroke-width="2"/>
          <circle cx="180" cy="150" r="44" fill="#161B4D"/>
          <circle cx="180" cy="150" r="36" fill="#2A2F86" stroke="#5B4DF5" stroke-width="3"/>
          <circle cx="180" cy="150" r="13" fill="#0B0F33" stroke="#2DE3F0" stroke-width="1.5"/>
          <circle cx="168" cy="137" r="5" fill="#fff" opacity=".75"/>
          <circle class="cs-led" cx="250" cy="112" r="4.5" fill="#2DE3F0"/>
        </g>
        <path class="cs-beam" d="M180 150 L40 290 H320 Z" fill="#5B4DF5" opacity=".08"/>
      </svg>
    </div>
    <div class="cs-copy">
      <span class="pill">${icon("spark", 16)} Coming soon</span>
      <h2 id="cs-title">Devices will be added soon</h2>
      <p>We’re finishing our first Zyravex cameras. They’ll show up here as soon as they’re published, with photos, specs and pricing.</p>
      <div class="row">${actions}</div>
    </div>
  </section>`);
  node.querySelector("[data-open-devices]")?.addEventListener("click", () => state.navigate?.("devices"));
  return node;
}
