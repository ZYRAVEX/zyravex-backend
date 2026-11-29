import { html } from "../../js/core/dom.js";
import { icon } from "../../js/core/icons.js";
import { money } from "../../js/core/format.js";
import { choosePlan } from "../../js/services/subscribe.js";
import { plans, comparison, faqs } from "./plans.js";

export const styles = new URL("./pricing.css", import.meta.url).href;

const saving = plan => plan.monthly ? Math.round((1 - plan.annual / (plan.monthly * 12)) * 100) : 0;
const topSaving = Math.max(...plans.map(saving));

function planCard(plan) {
  const card = html(`
  <article class="plan${plan.popular ? " popular" : ""}" data-plan="${plan.id}">
    ${plan.popular ? `<span class="ribbon">Most popular</span>` : ""}
    <h2></h2><p class="plan-tagline"></p>
    <div class="price" aria-live="polite"><span class="amount"></span><span class="per"></span></div>
    <p class="bill-note"></p>
    <button type="button" class="${plan.popular ? "" : "quiet"} block"></button>
    <ul>${plan.highlights.map(() => `<li>${icon("check", 18)}<span></span></li>`).join("")}</ul>
  </article>`).firstElementChild;
  card.querySelector("h2").textContent = plan.name;
  card.querySelector(".plan-tagline").textContent = plan.tagline;
  card.querySelector("button").textContent = plan.cta;
  card.querySelectorAll("li span").forEach((s, i) => { s.textContent = plan.highlights[i]; });
  card.querySelector("button").addEventListener("click", () => choosePlan(plan, card.closest("[data-period]").dataset.period));
  return card;
}

function updatePrices(root, period) {
  root.dataset.period = period;
  root.querySelectorAll(".plan").forEach(card => {
    const plan = plans.find(p => p.id === card.dataset.plan);
    const amount = card.querySelector(".amount"), per = card.querySelector(".per"), note = card.querySelector(".bill-note");
    if (plan.monthly === null) { amount.textContent = "Custom"; per.textContent = ""; note.textContent = "Priced to your site"; }
    else if (plan.monthly === 0) { amount.textContent = money(0); per.textContent = "forever"; note.textContent = "No card needed"; }
    else {
      const effective = period === "annual" ? Math.round(plan.annual / 1200) * 100 : plan.monthly;
      amount.textContent = money(effective);
      per.textContent = "/ month";
      note.textContent = period === "annual" ? `Billed ${money(plan.annual)} a year · save ${saving(plan)}%` : "Billed monthly";
    }
    amount.classList.remove("tick");
    void amount.offsetWidth;
    amount.classList.add("tick");
  });
}

export function render(root) {
  const page = html(`
  <div class="pricing" data-period="monthly">
    <header class="page-head container">
      
      <h1>Start free. Pay when you need more cameras or smarter alerts.</h1>
      <p class="lede">Every plan includes live view and short clips. Paid plans add AI detection, more cameras and priority help.</p>
      <div class="billing" role="radiogroup" aria-label="Billing period">
        <span class="thumb" aria-hidden="true"></span>
        <button type="button" role="radio" aria-checked="true" data-period-btn="monthly">Monthly</button>
        <button type="button" role="radio" aria-checked="false" data-period-btn="annual">Annual <em>save up to ${topSaving}%</em></button>
      </div>
    </header>
    <section class="container plans" data-reveal-group></section>
    <section class="container compare" aria-labelledby="compare-title" data-reveal>
      <h2 id="compare-title">Compare plans</h2>
      <div class="table-wrap"><table>
        <thead><tr><th scope="col"><span class="sr-only">Feature</span></th>${plans.map(p => `<th scope="col">${p.name}</th>`).join("")}</tr></thead>
        <tbody>${comparison.map(([label, values]) => `<tr><th scope="row">${label}</th>${values.map(v =>
          `<td>${v === true ? icon("check", 18) + `<span class="sr-only">Included</span>` : v === false ? `<span class="dash" aria-hidden="true">–</span><span class="sr-only">Not included</span>` : v}</td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>
    </section>
    <section class="container faq" aria-labelledby="faq-title" data-reveal>
      <h2 id="faq-title">Questions about plans</h2>
      <div class="faq-list">${faqs.map(([q, a]) => `<details><summary>${q}</summary><p>${a}</p></details>`).join("")}</div>
    </section>
  </div>`);
  const container = page.querySelector(".pricing");
  const grid = page.querySelector(".plans");
  plans.forEach(plan => grid.append(planCard(plan)));
  updatePrices(container, "monthly");
  for (const button of page.querySelectorAll("[data-period-btn]")) {
    button.addEventListener("click", () => {
      const period = button.dataset.periodBtn;
      page.querySelectorAll("[data-period-btn]").forEach(b => b.setAttribute("aria-checked", String(b === button)));
      updatePrices(container, period);
    });
  }
  root.append(page);
}
