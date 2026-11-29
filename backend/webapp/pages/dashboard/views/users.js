// Admin ▸ Users tab: a searchable list of accounts. Click a row to expand it and see
// every stored field, plus the tools to edit, unlock, deactivate or subscribe the user.
import { el, action, form, field, select, obj, description } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { date } from "../../../js/core/format.js";
import { loadCss } from "../../../js/core/router.js";
import { admin, save } from "../shared.js";

const styles = new URL("./admin-lists.css", import.meta.url).href;

// Remembered between reloads so the list keeps its place after saving a change.
let openUser = null;
let query = "";
let typeFilter = "";
let statusFilter = "";

/* ---------- helpers shared with roles.js ---------- */

export const displayName = user =>
  [user.first_name, user.last_name].filter(Boolean).join(" ") || user.username || user.email || "User " + user.id;

export function avatar(user) {
  const node = el("span", displayName(user).trim().charAt(0).toUpperCase() || "?", "avatar");
  node.dataset.tone = String([...String(user.id)].reduce((sum, c) => sum + c.charCodeAt(0), 0) % 6);
  node.setAttribute("aria-hidden", "true");
  return node;
}

export function whoCell(user) {
  const who = el("div", undefined, "who");
  who.append(el("strong", displayName(user)), el("small", user.email || user.mobile || "No contact details"));
  return who;
}

export const typeTag = user => el("span", user.role || "user", "tag type cap");
export const statusTag = user => el("span", user.disabled ? "Deactivated" : "Active", user.disabled ? "tag offline" : "tag");

/* ---------- formatting every field for the "All details" panel ---------- */

const hiddenKey = /password|hash|secret|token|salt/i;
const timeKey = /(_at|_time|_seen|created|updated|login|expires)/i;
const label = key => key.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());

function formatValue(key, value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number" && timeKey.test(key) && value > 1e9) return date(value > 1e12 ? value / 1000 : value);
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
  }
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function detailRows(user, orgs, memberOf) {
  const rows = Object.entries(user)
    .filter(([key]) => !hiddenKey.test(key))
    .map(([key, value]) => key === "organization_id" && value != null
      ? ["Organization", orgs.find(o => o.id === value)?.name ?? String(value)]
      : [label(key), formatValue(key, value)]);
  rows.push(["Workflow roles", memberOf.length ? memberOf.join(", ") : "None"]);
  return rows;
}

/* ---------- expanded row: management tools ---------- */

function buildDetail(body, user, orgs, memberOf) {
  const left = el("div", undefined, "panel");
  left.append(el("h3", "All details"));
  description(left, detailRows(user, orgs, memberOf));
  const right = el("div", undefined, "panel");
  body.append(left, right);

  if (user.disabled) {
    right.append(el("p", "This account is deactivated and can’t be edited.", "empty"));
    return;
  }

  const edit = form(right, "Account details", "Save account", data => {
    const payload = obj(data);
    if (!payload.password) delete payload.password;
    return save(admin + "/users/" + user.id, "PUT", payload, "Account updated.");
  });
  field(edit, "username", "Username", "text", user.username);
  field(edit, "email", "Email", "email", user.email);
  field(edit, "mobile", "Mobile", "tel", user.mobile, false);
  field(edit, "password", "New password", "password", "", false);

  const tools = el("div", undefined, "row");
  tools.append(action("Unlock sign-in", async () => {
    await api(admin + "/users/" + user.id + "/unlock-login", "POST");
    notify("Account sign-in cleared. Browser or IP cooldowns may still apply.");
  }));
  if (user.role !== "superadmin") {
    tools.append(action("Deactivate", async () => {
      if (confirm("Deactivate this account and revoke sessions?")) {
        await save(admin + "/users/" + user.id, "DELETE", undefined, "Account deactivated.");
      }
    }, "quiet danger"));
  }
  right.append(tools);

  if (user.role === "consumer") {
    const sub = form(right, "Assign model subscription", "Assign subscription", async data => {
      const payload = obj(data);
      payload.starts_at = new Date(payload.starts_at).toISOString();
      payload.ends_at = new Date(payload.ends_at).toISOString();
      await api(admin + "/users/" + user.id + "/model-subscriptions", "POST", payload);
      notify("Subscription assigned.");
    });
    field(sub, "model_name", "Model name");
    select(sub, "period", "Billing period", [["monthly", "Monthly"], ["annual", "Annual"]]);
    field(sub, "starts_at", "Starts", "datetime-local");
    field(sub, "ends_at", "Ends", "datetime-local");
  }
}

/* ---------- the tab ---------- */

export async function users(page) {
  loadCss(styles);
  const [list, roleData, orgs] = await Promise.all([
    api(admin + "/users"), api("/admin/workflow-roles"), api(admin + "/organizations"),
  ]);
  const rolesOf = id => roleData.roles.filter(r => r.member_ids.includes(id)).map(r => r.name);

  // Toolbar: search, filters, add button
  const toolbar = el("div", undefined, "toolbar");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Search name, email, username or mobile";
  search.setAttribute("aria-label", "Search users");
  search.value = query;
  const types = [...new Set(list.map(u => u.role).filter(Boolean))].sort();
  const typeSelect = el("select");
  typeSelect.setAttribute("aria-label", "Filter by account type");
  typeSelect.add(new Option("All account types", ""));
  types.forEach(t => typeSelect.add(new Option(t, t)));
  typeSelect.value = typeFilter;
  const statusSelect = el("select");
  statusSelect.setAttribute("aria-label", "Filter by status");
  [["", "Any status"], ["active", "Active"], ["disabled", "Deactivated"]].forEach(([v, t]) => statusSelect.add(new Option(t, v)));
  statusSelect.value = statusFilter;
  const add = el("button", "Add user");
  add.type = "button";
  toolbar.append(search, typeSelect, statusSelect, add);

  // Create-user form (hidden until "Add user" is pressed)
  const addBox = el("div", undefined, "add-box");
  addBox.hidden = true;
  const grid = form(addBox, "Add user", "Create user", data => {
    const payload = obj(data);
    payload.organization_id = payload.organization_id ? Number(payload.organization_id) : null;
    return save(admin + "/users", "POST", payload, "Account created.");
  });
  for (const [key, text, type] of [["first_name", "First name", "text"], ["last_name", "Last name", "text"], ["username", "Username", "text"], ["email", "Email", "email"], ["mobile", "Mobile", "tel"], ["password", "Password", "password"]]) {
    field(grid, key, text, type, "", key !== "mobile");
  }
  select(grid, "organization_id", "Organization", [["", "No organization"], ...orgs.map(o => [o.id, o.name])]).required = false;
  add.addEventListener("click", () => {
    addBox.hidden = !addBox.hidden;
    add.textContent = addBox.hidden ? "Add user" : "Close form";
  });

  const count = el("p", undefined, "count");
  const none = el("p", "No users match your search.", "empty");
  const listBox = el("div", undefined, "list");
  page.append(toolbar, addBox, count, listBox, none);

  // One expandable row per user. The detail body is built the first time it opens.
  const items = list.map(user => {
    const node = el("details", undefined, "list-item");
    const summary = el("summary");
    const tags = el("span", undefined, "tags");
    tags.append(typeTag(user), statusTag(user));
    summary.append(avatar(user), whoCell(user), tags);
    const body = el("div", undefined, "item-body");
    node.append(summary, body);
    const build = () => { node.dataset.built = "1"; buildDetail(body, user, orgs, rolesOf(user.id)); };
    if (openUser === user.id) { build(); node.open = true; }
    node.addEventListener("toggle", () => {
      if (node.open) {
        if (!node.dataset.built) build();
        openUser = user.id;
        for (const other of items) if (other.node !== node && other.node.open) other.node.open = false;
      } else if (openUser === user.id) openUser = null;
    });
    const text = Object.values(user).filter(v => typeof v === "string" || typeof v === "number").join(" ").toLowerCase();
    listBox.append(node);
    return { node, user, text };
  });

  function apply() {
    const needle = query.trim().toLowerCase();
    let shown = 0;
    for (const item of items) {
      const visible = (!needle || item.text.includes(needle))
        && (!typeFilter || item.user.role === typeFilter)
        && (!statusFilter || (statusFilter === "disabled") === Boolean(item.user.disabled));
      item.node.hidden = !visible;
      if (visible) shown++;
    }
    count.textContent = shown + " of " + items.length + (items.length === 1 ? " user" : " users");
    none.hidden = shown > 0 || items.length === 0;
  }
  search.addEventListener("input", () => { query = search.value; apply(); });
  typeSelect.addEventListener("change", () => { typeFilter = typeSelect.value; apply(); });
  statusSelect.addEventListener("change", () => { statusFilter = statusSelect.value; apply(); });
  if (!items.length) page.append(el("p", "No users yet.", "empty"));
  apply();
}
