import { html } from "../../js/core/dom.js";
import { icon } from "../../js/core/icons.js";
import { state } from "../../js/core/state.js";
import { openInstallDialog } from "../../js/components/install-dialog.js";
import { heroScene } from "./hero-scene.js";

export const styles = new URL("./home.css", import.meta.url).href;

const features = [
  ["eye", "Detection that ignores the noise", "Zyravex tells people, vehicles and packages apart from swaying trees, headlights and passing shadows, so what you see is worth seeing.", "wide",
    `<div class="chips"><span class="chip-c">Person</span><span class="chip-c">Vehicle</span><span class="chip-c amber">Package</span></div>`],
  ["bell", "Alerts worth opening", "One clear message with a saved clip: what it saw, where, and when."],
  ["film", "Clips, kept for you", "Record a moment from any camera and find it again under Recordings, ready to download."],
  ["pulse", "Know your cameras are on", "Online status, battery and firmware for every device, so a dead camera never goes unnoticed.", "wide",
    `<div class="chips"><span class="tag">online</span><span class="tag awaiting">Battery 82%</span><span class="tag">Firmware current</span></div>`],
  ["lock", "Your cameras, your account", "Devices pair with a one-time code, and only the account that pairs a camera can open it.", "half"],
  ["phone", "Works on every screen", "Open it in a browser or install it on Windows, Android, iOS or Mac.", "half"],
];
const steps = [
  ["Mount your camera", "Put it where you want coverage and switch it on."],
  ["Pair it to your account", "Enter the serial number and one-time pairing code from the box."],
  ["Pick a plan", "Start on Free. Upgrade when you want AI alerts or more cameras."],
  ["Let it watch", "Get an alert when something happens, then open the clip."],
];
const places = [
  ["home", "Homes", "Know when a courier, a visitor or a stranger is at the door."],
  ["store", "Shops", "Keep an eye on the counter, the stockroom and the street outside."],
  ["building", "Offices", "See who arrives after hours without reviewing a night of footage."],
  ["box", "Warehouses", "Watch loading bays and gates across several cameras at once."],
];
const faqs = [
  ["Do I need special hardware?", "Zyravex cameras are built to pair with the app. See the Products page for what’s available and what’s coming."],
  ["What does the AI detect?", "People, vehicles and packages on every paid plan. The Pro plan adds loitering detection."],
  ["Is there a free plan?", "Yes. Free includes one camera, live view and short clips, with no payment details."],
  ["Where do my clips go?", "Clips you record are saved to your own account under Recordings. You can download them whenever you like."],
  ["Can I use it on my phone?", "Yes. Zyravex runs in any modern browser and installs as an app on Windows, Android, iOS and Mac."],
];

const bento = ([ic, title, text, size, extra = ""]) => `
  <article class="tile ${size || ""}">
    <span class="tile-icon">${icon(ic, 24)}</span>
    <h3>${title}</h3><p>${text}</p>${extra}
  </article>`;

export function render(root) {
  const guest = !state.account;
  const page = html(`
  <div class="home">
    <section class="hero on-dark">
      <div class="container hero-grid">
        <div class="hero-copy">
          <h1>Security cameras that know what they’re looking at.</h1>
          <p class="lede">Zyravex adds AI to your CCTV. It spots people, vehicles and packages, alerts you only when it matters, and saves the clip, so you never scrub through hours of footage again.</p>
          <div class="row">
            ${guest
              ? `<a class="button lg" href="#signup" data-route="signup">Start free</a>`
              : `<a class="button lg" href="#dashboard" data-route="dashboard">Open dashboard</a>`}
            <a class="button lg ghost" href="#pricing" data-route="pricing">See plans</a>
          </div>
          <ul class="hero-points">
            <li>${icon("check", 18)} Free plan, no card</li>
            <li>${icon("check", 18)} Installs like an app</li>
            <li>${icon("check", 18)} Clips stay in your account</li>
          </ul>
        </div>
        ${heroScene()}
      </div>
    </section>

    <section class="section container" id="features">
      <header class="section-head"><h2>Everything between the lens and your phone</h2>
      <p>One account for your cameras, your alerts and your recordings.</p></header>
      <div class="bento" data-reveal-group>${features.map(bento).join("")}</div>
    </section>

    <section class="section steps-band">
      <div class="container">
        <header class="section-head"><h2>Up and running in four steps</h2></header>
        <ol class="steps" data-reveal-group>${steps.map(([t, d]) => `<li><h3>${t}</h3><p>${d}</p></li>`).join("")}</ol>
      </div>
    </section>

    <section class="section container">
      <header class="section-head"><h2>Made for places that can’t be watched all day</h2></header>
      <div class="places" data-reveal-group>${places.map(([ic, t, d]) => `<div>${icon(ic, 28)}<h3>${t}</h3><p>${d}</p></div>`).join("")}</div>
    </section>

    <section class="container plans-teaser" data-reveal>
      <div class="teaser on-dark">
        <div>
          <h2>Start free. Upgrade when your cameras do.</h2>
          <p>Plans for one camera or a whole site, billed monthly or yearly.</p>
        </div>
        <a class="button lg light" href="#pricing" data-route="pricing">View subscription plans</a>
      </div>
    </section>

    <section class="section container app-band">
      <div class="app-copy">
        <h2>Take Zyravex with you</h2>
        <p data-install-only>Install the app for one-tap access, a full-screen view and quick start-up, even on a weak connection.</p>
        <p data-installed-only hidden>Zyravex is installed on this device. Open it from your home screen or desktop for the full-screen view.</p>
        <div class="row" data-install-only>
          <button type="button" class="lg" data-open-install>${icon("download", 20)} Download the app</button>
        </div>
      </div>
      <div class="phone" aria-hidden="true">
        <div class="phone-screen"><div class="phone-feed"><i></i><i></i></div><div class="phone-alert">${icon("bell", 14)} Person at the front gate</div><div class="phone-row"></div><div class="phone-row short"></div></div>
      </div>
    </section>

    <section class="section container faq-home">
      <header class="section-head"><h2>Questions, answered</h2></header>
      <div class="faq-list">${faqs.map(([q, a]) => `<details><summary>${q}</summary><p>${a}</p></details>`).join("")}</div>
    </section>

    <section class="container final-cta" data-reveal>
      <h2>See what matters, the moment it happens.</h2>
      <div class="row center">
        ${guest ? `<a class="button lg" href="#signup" data-route="signup">Create a free account</a>` : `<a class="button lg" href="#dashboard" data-route="dashboard">Go to dashboard</a>`}
        <a class="button lg quiet" href="#products" data-route="products">Browse products</a>
      </div>
    </section>
  </div>`);
  page.querySelector("[data-open-install]")?.addEventListener("click", openInstallDialog);
  root.append(page);
}
