// Customer subscriptions: every subscription assigned to a customer. Assign a new one (find the
// customer by name, email or phone), edit dates and plan, or revoke. Administrators have it by
// default; an admin can hand it to a role (task: Manage customer subscriptions).
import { el, action, form, field, select, html } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { loadCss } from "../../../js/core/router.js";
import { save } from "../shared.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;
const lists = new URL("./admin-lists.css", import.meta.url).href;

const localInput = epoch => {
  const d = new Date(epoch * 1000), pad = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

// "Plan" is a free text box with the plan names as suggestions, so any model name still works.
function planField(parent, names, value = "") {
  const input = field(parent, "model_name", "Plan or model name", "text", value);
  const id = "plan-names-" + Math.random().toString(36).slice(2, 8);
  input.setAttribute("list", id);
  const list = el("datalist");
  list.id = id;
  names.forEach(n => list.append(new Option(n)));
  parent.append(list);
  return input;
}

function assignForm(page, names) {
  const open = el("button", "Assign subscription");
  open.type = "button";
  const box = el("div", undefined, "add-box");
  box.hidden = true;
  const grid = form(box, "Assign a subscription", "Assign", data => {
    if (!data.get("user_id")) throw new Error("Search for a customer and choose one from the list.");
    return save("/admin/subscriptions", "POST", {
      user_id: Number(data.get("user_id")), model_name: data.get("model_name"), period: data.get("period"),
      starts_at: new Date(data.get("starts_at")).toISOString(), ends_at: new Date(data.get("ends_at")).toISOString(),
    }, "Subscription assigned.");
  });

  // customer picker: type, pick from the matches
  const finder = html(`
    <div class="finder"><label>Customer<input type="search" placeholder="Search by name, email or phone" autocomplete="off"></label>
    <input type="hidden" name="user_id"><div class="finder-results" role="listbox"></div></div>`).firstElementChild;
  const search = finder.querySelector("input[type=search]");
  const hidden = finder.querySelector("input[name=user_id]");
  const results = finder.querySelector(".finder-results");
  let timer, ticket = 0;
  search.addEventListener("input", () => {
    hidden.value = "";
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const mine = ++ticket;
      const q = search.value.trim();
      if (q.length < 2) { results.replaceChildren(); return; }
      let found = [];
      try { found = await api("/admin/subscriptions/customers?q=" + encodeURIComponent(q)); } catch { /* shown by api() events */ }
      if (mine !== ticket) return;
      results.replaceChildren(...(found.length ? found : [{ none: true }]).map(c => {
        if (c.none) return el("p", "No customers match.", "meta-text");
        const pick = el("button", undefined, "finder-item quiet");
        pick.type = "button";
        pick.append(el("strong", c.name), el("small", c.email));
        pick.addEventListener("click", () => { hidden.value = c.id; search.value = `${c.name} (${c.email})`; results.replaceChildren(); });
        return pick;
      }));
    }, 250);
  });
  grid.prepend(finder);
  planField(grid, names);
  select(grid, "period", "Billing period", [["monthly", "Monthly"], ["annual", "Annual"]]);
  field(grid, "starts_at", "Starts", "datetime-local");
  field(grid, "ends_at", "Ends", "datetime-local");
  open.addEventListener("click", () => { box.hidden = !box.hidden; open.textContent = box.hidden ? "Assign subscription" : "Close form"; });
  return [open, box];
}

export async function subs(page) {
  loadCss(lists);
  loadCss(styles);
  const [list, plans] = await Promise.all([api("/admin/subscriptions"), api("/plans").catch(() => [])]);
  const names = plans.map(p => p.name);

  const [open, box] = assignForm(page, names);
  const bar = el("div", undefined, "toolbar");
  bar.append(el("p", `${list.length} assigned ${list.length === 1 ? "subscription" : "subscriptions"}`, "count"), open);
  page.append(bar, box);

  const rows = el("div", undefined, "list");
  page.append(rows);
  for (const sub of list) {
    const node = el("details", undefined, "list-item");
    const summary = el("summary");
    const who = el("div", undefined, "who");
    who.append(el("strong", sub.model_name), el("small", sub.email));
    const tags = el("span", undefined, "tags");
    tags.append(el("span", sub.period, "tag type cap"), el("span", sub.status, sub.status === "Active" ? "tag" : sub.status === "Expired" ? "tag offline" : "tag awaiting"));
    summary.append(el("span", "★", "avatar role-icon"), who, tags);
    const body = el("div", undefined, "item-body one-col");
    node.append(summary, body);
    node.addEventListener("toggle", () => {
      if (!node.open || node.dataset.built) return;
      node.dataset.built = "1";
      const edit = form(body, "Edit subscription", "Save subscription", data => save("/admin/subscriptions/" + sub.id, "PUT", {
        model_name: data.get("model_name"), period: data.get("period"),
        starts_at: new Date(data.get("starts_at")).toISOString(), ends_at: new Date(data.get("ends_at")).toISOString(),
      }, "Subscription updated."));
      planField(edit, names, sub.model_name);
      select(edit, "period", "Billing period", [["monthly", "Monthly"], ["annual", "Annual"]]).value = sub.period;
      field(edit, "starts_at", "Starts", "datetime-local", localInput(sub.starts_at));
      field(edit, "ends_at", "Ends", "datetime-local", localInput(sub.ends_at));
      body.append(action("Revoke subscription", async () => {
        if (confirm("Revoke this subscription? The customer loses access straight away.")) {
          await save("/admin/subscriptions/" + sub.id, "DELETE", undefined, "Subscription revoked.");
        }
      }, "quiet danger"));
    });
    rows.append(node);
  }
  if (!list.length) page.append(el("p", "No subscriptions have been assigned to customers yet.", "empty"));
}
