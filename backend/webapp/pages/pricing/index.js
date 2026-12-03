// Subscription page. Plans, prices and the comparison table come from the database, so an
// administrator edits them in the dashboard (Subscription plans). No code change needed.
import { html, el } from "../../js/core/dom.js";
import { api } from "../../js/core/api.js";
import { icon } from "../../js/core/icons.js";
import { money } from "../../js/core/format.js";
import { choosePlan } from "../../js/services/subscribe.js";
import { outageCard } from "../../js/components/outage.js";
import { faqs } from "./faqs.js";

export const styles = new URL("./pricing.css", import.meta.url).href;

const saving = plan => plan.monthly_minor > 0 && plan.annual_minor != null
  ? Math.round((1 - plan.annual_minor / (plan.monthly_minor * 12)) * 100) : 0;

function planCard(plan) {
  const card = html(`
  <article class="plan${plan.is_popular ? " popular" : ""}" data-plan="${plan.id}">
    ${plan.is_popular ? `<span class="ribbon">Most popular</span>` : ""}
    <h2></h2><p class="plan-tagline"></p>
    <div class="price" aria-live="polite"><span class="amount"></span><span class="per"></span></div>
    <p class="bill-note"></p>
    <button type="button" class="${plan.is_popular ? "" : "quiet"} block"></button>
    <ul>${plan.highlights.map(() => `<li>${icon("check", 18)}<span></span></li>`).join("")}</ul>
  </article>`).firstElementChild;
  card.querySelector("h2").textContent = plan.name;
  card.querySelector(".plan-tagline").textContent = plan.tagline;
  card.querySelector("button").textContent = plan.cta_label;
  card.querySelectorAll("li span").forEach((s, i) => { s.textContent = plan.highlights[i]; });
  card.querySelector("button").addEventListener("click", () => choosePlan(plan, card.closest("[data-period]").dataset.period));
  return card;
}

function updatePrices(root, plans, period) {
  root.dataset.period = period;
  root.querySelectorAll(".plan").forEach(card => {
    const plan = plans.find(p => String(p.id) === card.dataset.plan);
    const amount = card.querySelector(".amount"), per = card.querySelector(".per"), note = card.querySelector(".bill-note");
    if (plan.monthly_minor == null) { amount.textContent = "Custom"; per.textContent = ""; note.textContent = "Priced to your site"; }
    else if (plan.monthly_minor === 0) { amount.textContent = money(0); per.textContent = "forever"; note.textContent = "No card needed"; }
    else if (period === "annual" && plan.annual_minor != null) {
      amount.textContent = money(Math.round(plan.annual_minor / 1200) * 100);
      per.textContent = "/ month";
      note.textContent = `Billed ${money(plan.annual_minor)} a year` + (saving(plan) > 0 ? ` · save ${saving(plan)}%` : "");
    } else { amount.textContent = money(plan.monthly_minor); per.textContent = "/ month"; note.textContent = "Billed monthly"; }
    amount.classList.remove("tick");
    void amount.offsetWidth;
    amount.classList.add("tick");
  });
}

// One row per feature label (in the order admins wrote them); one column per plan.
function comparisonTable(plans) {
  const labels = [...new Set(plans.flatMap(p => p.features.map(f => f.label)))];
  if (!labels.length) return "";
  const cell = (plan, label) => {
    const value = plan.features.find(f => f.label === label)?.value;
    if (value === true) return icon("check", 18) + `<span class="sr-only">Included</span>`;
    if (value === undefined || value === false) return `<span class="dash" aria-hidden="true">–</span><span class="sr-only">Not included</span>`;
    return "";
  };
  const text = (plan, label) => {
    const value = plan.features.find(f => f.label === label)?.value;
    return typeof value === "string" ? value : null;
  };
  const table = html(`
    <section class="container compare" aria-labelledby="compare-title" data-reveal>
      <h2 id="compare-title">Compare plans</h2>
      <div class="table-wrap"><table>
        <thead><tr><th scope="col"><span class="sr-only">Feature</span></th>${plans.map(() => `<th scope="col"></th>`).join("")}</tr></thead>
        <tbody>${labels.map(() => `<tr><th scope="row"></th>${plans.map(() => `<td></td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>
    </section>`);
  table.querySelectorAll("thead th:not(:first-child)").forEach((th, i) => { th.textContent = plans[i].name; });
  table.querySelectorAll("tbody tr").forEach((row, r) => {
    row.querySelector("th").textContent = labels[r];
    row.querySelectorAll("td").forEach((td, c) => {
      const t = text(plans[c], labels[r]);
      if (t !== null) td.textContent = t; else td.innerHTML = cell(plans[c], labels[r]);
    });
  });
  return table;
}

export async function render(root) {
  const holder = el("div", undefined, "pricing");
  holder.dataset.period = "monthly";
  holder.append(html(`
    <header class="page-head container">
      <h1>Start free. Pay when you need more cameras or smarter alerts.</h1>
      <p class="lede">Every plan includes live view and short clips. Paid plans add AI detection, more cameras and priority help.</p>
      <div class="billing-slot"></div>
    </header>`));
  const body = el("div");
  holder.append(body);
  root.append(holder);

  async function load() {
    body.replaceChildren(el("p", "Loading plans…", "loading container"));
    let plans;
    try { plans = await api("/plans"); }
    catch (error) {
      body.replaceChildren(error.kind === "outage"
        ? html(`<div class="container"></div>`).firstElementChild
        : html(`<div class="container state-box"><h3>We couldn’t load the plans</h3><p></p></div>`).firstElementChild);
      if (error.kind === "outage") body.firstElementChild.append(outageCard(load, "The plans can’t load right now. Please try again in a moment."));
      else body.querySelector("p").textContent = error.message;
      return;
    }
    if (!plans.length) {
      body.replaceChildren(html(`<div class="container"><p class="empty">Our plans are being updated. Please check back shortly.</p></div>`));
      return;
    }
    const topSaving = Math.max(0, ...plans.map(saving));
    const hasAnnual = plans.some(p => p.annual_minor != null && p.monthly_minor > 0);
    const slot = holder.querySelector(".billing-slot");
    slot.replaceChildren();
    if (hasAnnual) {
      slot.append(html(`
        <div class="billing" role="radiogroup" aria-label="Billing period">
          <span class="thumb" aria-hidden="true"></span>
          <button type="button" role="radio" aria-checked="true" data-period-btn="monthly">Monthly</button>
          <button type="button" role="radio" aria-checked="false" data-period-btn="annual">Annual${topSaving > 0 ? ` <em>save up to ${topSaving}%</em>` : ""}</button>
        </div>`));
    }
    holder.dataset.period = "monthly";
    const grid = html(`<section class="container plans" data-reveal-group></section>`).firstElementChild;
    plans.forEach(plan => grid.append(planCard(plan)));
    body.replaceChildren(grid);
    const table = comparisonTable(plans);
    if (table) body.append(table);
    body.append(html(`
      <section class="container faq" aria-labelledby="faq-title" data-reveal>
        <h2 id="faq-title">Questions about plans</h2>
        <div class="faq-list">${faqs.map(([q, a]) => `<details><summary>${q}</summary><p>${a}</p></details>`).join("")}</div>
      </section>`));
    updatePrices(holder, plans, "monthly");
    holder.querySelectorAll("[data-period-btn]").forEach(button => button.addEventListener("click", () => {
      holder.querySelectorAll("[data-period-btn]").forEach(b => b.setAttribute("aria-checked", String(b === button)));
      updatePrices(holder, plans, button.dataset.periodBtn);
    }));
    import("../../js/core/reveal.js").then(m => m.reveal(body));
  }
  await load();
}
