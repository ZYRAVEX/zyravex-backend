// Subscription plans. Edit everything the public Subscription page shows (names, prices,
// highlights, the comparison table, which plan is "popular", which are hidden).
// Administrators have it by default; an admin can also hand it to a role (task: Edit subscription plans).
import { el, action, form, field, textarea, checkbox } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { money } from "../../../js/core/format.js";
import { loadCss } from "../../../js/core/router.js";
import { save } from "../shared.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;
const lists = new URL("./admin-lists.css", import.meta.url).href;

/* ---------- conversions between what people type and what the API stores ---------- */
const toMinor = text => (text === "" || text == null ? null : Math.round(Number.parseFloat(text) * 100));
const fromMinor = minor => (minor == null ? "" : String(minor / 100));
const lines = text => (text || "").split("\n").map(s => s.trim()).filter(Boolean);
const featuresToText = features => features.map(f => `${f.label}: ${f.value === true ? "yes" : f.value === false ? "no" : f.value}`).join("\n");

function textToFeatures(text) {
  return lines(text).map(line => {
    const at = line.indexOf(":");
    const label = (at < 0 ? line : line.slice(0, at)).trim();
    const raw = at < 0 ? "yes" : line.slice(at + 1).trim();
    const key = raw.toLowerCase();
    const value = ["yes", "true", "included"].includes(key) ? true : ["no", "false", "-", "–", ""].includes(key) ? false : raw;
    return { label, value };
  });
}

const priceText = plan => plan.monthly_minor == null ? "Custom price"
  : plan.monthly_minor === 0 ? "Free" : money(plan.monthly_minor) + " / month";

/* ---------- plan form (used to create and to edit) ---------- */
function planForm(parent, plan, title, submitLabel, send) {
  const grid = form(parent, title, submitLabel, data => send({
    name: data.get("name"),
    slug: data.get("slug") || undefined,
    tagline: data.get("tagline") || "",
    monthly_minor: toMinor(data.get("monthly")),
    annual_minor: toMinor(data.get("annual")),
    cta_label: data.get("cta_label"),
    sort_order: Number(data.get("sort_order") || 100),
    is_popular: data.get("is_popular") !== null,
    is_active: data.get("is_active") !== null,
    highlights: lines(data.get("highlights")),
    features: textToFeatures(data.get("features")),
  }));
  field(grid, "name", "Plan name", "text", plan.name);
  field(grid, "slug", "Identifier (optional)", "text", plan.slug || "", false);
  field(grid, "tagline", "Tagline", "text", plan.tagline, false);
  field(grid, "cta_label", "Button text", "text", plan.cta_label);
  const monthly = field(grid, "monthly", "Monthly price (leave empty for “custom”)", "number", fromMinor(plan.monthly_minor), false);
  const annual = field(grid, "annual", "Annual price (total per year)", "number", fromMinor(plan.annual_minor), false);
  monthly.step = annual.step = "any";
  field(grid, "sort_order", "Display order (small = first)", "number", plan.sort_order, false);
  const flags = el("div", undefined, "flags");
  checkbox(flags, "is_popular", "Show “Most popular” badge", plan.is_popular);
  checkbox(flags, "is_active", "Visible on the Subscription page", plan.is_active);
  grid.append(flags);
  textarea(grid, "highlights", "Highlights on the plan card (one per line)", (plan.highlights || []).join("\n"), 5);
  textarea(grid, "features", "Comparison table rows (one per line as “Label: value”; use yes or no for ticks)", featuresToText(plan.features || []), 8);
  return grid;
}

const blank = { name: "", slug: "", tagline: "", cta_label: "Choose plan", monthly_minor: 0, annual_minor: 0, sort_order: 100, is_popular: false, is_active: true, highlights: [], features: [] };

function planSection(page, plans) {
  const open = el("button", "Add plan");
  open.type = "button";
  const box = el("div", undefined, "add-box");
  box.hidden = true;
  planForm(box, blank, "Add plan", "Create plan", body => save("/admin/plans", "POST", body, "Plan created."));
  open.addEventListener("click", () => { box.hidden = !box.hidden; open.textContent = box.hidden ? "Add plan" : "Close form"; });
  const bar = el("div", undefined, "toolbar");
  bar.append(el("p", `${plans.length} plans · changes appear on the Subscription page straight away`, "count"), open);
  page.append(bar, box);

  const list = el("div", undefined, "list");
  page.append(list);
  for (const plan of plans) {
    const node = el("details", undefined, "list-item");
    const summary = el("summary");
    const who = el("div", undefined, "who");
    who.append(el("strong", plan.name), el("small", priceText(plan)));
    const tags = el("span", undefined, "tags");
    if (plan.is_popular) tags.append(el("span", "Popular", "tag type"));
    if (!plan.is_active) tags.append(el("span", "Hidden", "tag offline"));
    summary.append(el("span", plan.name.charAt(0).toUpperCase(), "avatar role-icon"), who, tags);
    const body = el("div", undefined, "item-body one-col");
    node.append(summary, body);
    node.addEventListener("toggle", () => {
      if (!node.open || node.dataset.built) return;
      node.dataset.built = "1";
      planForm(body, plan, "Edit plan", "Save plan", payload => save("/admin/plans/" + plan.id, "PUT", payload, "Plan saved."));
      body.append(action("Delete plan", async () => {
        if (confirm(`Delete the ${plan.name} plan? Customers keep any subscriptions already assigned to them.`)) {
          await save("/admin/plans/" + plan.id, "DELETE", undefined, "Plan deleted.");
        }
      }, "quiet danger"));
    });
    list.append(node);
  }
  if (!plans.length) page.append(el("p", "No plans yet. Add one to show it on the Subscription page.", "empty"));
}

export async function plans(page) {
  loadCss(lists);
  loadCss(styles);
  planSection(page, await api("/admin/plans"));
}
