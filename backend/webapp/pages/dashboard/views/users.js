// Users tab.
//  * Administrators: search every account, open one to see ALL its data, edit it, and manage its roles.
//  * Workers holding "Look up customers": the same search, read-only (and they can unlock sign-ins
//    if they also hold "Unlock accounts").
// Search runs on the server, so it stays fast with thousands of users.
import { el, action, form, field, select, obj, description, html } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { date } from "../../../js/core/format.js";
import { loadCss } from "../../../js/core/router.js";
import { state, allowed } from "../../../js/core/state.js";
import { admin, save } from "../shared.js";

const styles = new URL("./admin-lists.css", import.meta.url).href;
const PAGE = 25;

// Remembered between reloads so the list keeps its place after saving a change.
let openUser = null;
let query = "";
let typeFilter = "";
let statusFilter = "";
let offset = 0;

/* ---------- helpers shared with roles.js and tasks.js ---------- */

export const displayName = user =>
  user.name || [user.first_name, user.last_name].filter(Boolean).join(" ") || user.username || user.email || "User " + user.id;

export function avatar(user) {
  const node = el("span", displayName(user).trim().charAt(0).toUpperCase() || "?", "avatar");
  node.dataset.tone = String([...String(user.id)].reduce((sum, c) => sum + c.charCodeAt(0), 0) % 6);
  node.setAttribute("aria-hidden", "true");
  return node;
}

export function whoCell(user) {
  const who = el("div", undefined, "who");
  who.append(el("strong", displayName(user)), el("small", [user.email, user.mobile].filter(Boolean).join(" · ") || "No contact details"));
  return who;
}

export const typeTag = user => el("span", user.role || "user", "tag type cap");
export const statusTag = user => el("span", user.disabled ? "Deactivated" : "Active", user.disabled ? "tag offline" : "tag");

/* ---------- formatting every field for the "All details" panel ---------- */

const hiddenKey = /password|hash|secret|token|salt/i;
const skipKey = new Set(["workflow_roles", "name"]);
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

// Which dashboard this person gets, derived the same way the server does.
function dashboardLabel(user, memberOf) {
  if (user.role === "superadmin") return "Admin dashboard";
  const replaced = memberOf.some(r => r.dashboard_mode === "replace");
  if (user.role === "consumer" && !replaced) return memberOf.length ? "Customer dashboard + role tools" : "Customer dashboard";
  return "Work dashboard";
}

function detailRows(user, orgs) {
  const memberOf = user.workflow_roles || [];
  const rows = Object.entries(user)
    .filter(([key]) => !hiddenKey.test(key) && !skipKey.has(key))
    .map(([key, value]) => key === "organization_id" && value != null
      ? ["Organization", orgs.find(o => o.id === value)?.name ?? String(value)]
      : [label(key), formatValue(key, value)]);
  rows.push(["Workflow roles", memberOf.length ? memberOf.map(r => r.name).join(", ") : "None"]);
  rows.push(["Dashboard", dashboardLabel(user, memberOf)]);
  return rows;
}

/* ---------- expanded row ---------- */

// Roles panel: see and change which workflow roles this person holds. Their dashboard follows.
function rolesPanel(right, user, roleData) {
  const memberOf = user.workflow_roles || [];
  const box = el("div", undefined, "card");
  box.append(el("h3", "Workflow roles"));
  if (user.role === "superadmin") {
    box.append(el("p", "Administrators already have every task.", "hint-text"));
    right.append(box);
    return;
  }
  if (!memberOf.length) box.append(el("p", "No roles yet. This person only has their account’s default dashboard.", "hint-text"));
  for (const role of memberOf) {
    const row = el("div", undefined, "member-row role-row");
    const who = el("div", undefined, "who");
    who.append(el("strong", role.name), el("small", role.dashboard_mode === "replace" ? "Work dashboard" : "Adds tools"));
    row.append(el("span", "★", "avatar role-icon"), who, el("span"),
      action("Remove", () => save(`/admin/workflow-roles/${role.id}/members/${user.id}`, "DELETE", undefined, "Role removed. Their dashboard updates automatically."), "quiet danger sm"));
    box.append(row);
  }
  const available = roleData.roles.filter(r => !r.member_ids.includes(user.id));
  if (available.length) {
    const assign = form(box, "", "Assign role", data => save(`/admin/workflow-roles/${data.get("role_id")}/members/${user.id}`, "PUT", undefined, "Role assigned. Their dashboard updates automatically."));
    assign.parentElement.querySelector("h3").remove();
    select(assign, "role_id", "Hand over a role", available.map(r => [r.id, r.name + (r.dashboard_mode === "replace" ? " (work dashboard)" : "")]));
  }
  right.append(box);
}

function buildAdminDetail(body, user, ctx) {
  const left = el("div", undefined, "panel");
  left.append(el("h3", "All details"));
  description(left, detailRows(user, ctx.orgs));
  const right = el("div", undefined, "panel");
  body.append(left, right);

  if (user.disabled) {
    right.append(el("p", "This account is deactivated and can’t be edited.", "empty"));
    return;
  }
  rolesPanel(right, user, ctx.roleData);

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
    const planNames = ctx.plans.map(p => p.name);
    if (planNames.length) select(sub, "model_name", "Plan", planNames.map(n => [n, n]));
    else field(sub, "model_name", "Plan name");
    select(sub, "period", "Billing period", [["monthly", "Monthly"], ["annual", "Annual"]]);
    field(sub, "starts_at", "Starts", "datetime-local");
    field(sub, "ends_at", "Ends", "datetime-local");
  }
}

// Read-only detail for workers who can look customers up.
function buildReadOnlyDetail(body, user) {
  const left = el("div", undefined, "panel");
  left.append(el("h3", "Account details"));
  description(left, detailRows(user, []));
  body.append(left);
  if (allowed("security.unlock") && !user.disabled) {
    const right = el("div", undefined, "panel");
    right.append(el("h3", "Sign-in"), el("p", "If this person is locked out after too many wrong attempts, you can clear the lock.", "hint-text"),
      action("Unlock sign-in", async () => {
        await api(admin + "/users/" + user.id + "/unlock-login", "POST");
        notify("Sign-in lock cleared for " + displayName(user) + ".");
      }));
    body.append(right);
  }
}

/* ---------- the tab ---------- */

export async function users(page) {
  loadCss(styles);
  const readOnly = state.mode !== "admin";
  const endpoint = readOnly ? "/directory/users" : "/admin/users/search";
  const ctx = { readOnly };
  if (!readOnly) {
    const [roleData, orgs, plans] = await Promise.all([api("/admin/workflow-roles"), api(admin + "/organizations"), api("/admin/plans").catch(() => [])]);
    Object.assign(ctx, { roleData, orgs, plans });
  }

  // Search bar: type, then press Enter or the Search button.
  const search = html(`
    <form class="search-bar" role="search">
      <input type="search" name="q" placeholder="Search by name, email, username or phone number" aria-label="Search users" autocomplete="off">
      <button type="submit">Search</button>
      <button type="button" class="quiet" data-clear hidden>Clear</button>
    </form>`).firstElementChild;
  const input = search.elements.q;
  input.value = query;
  const clear = search.querySelector("[data-clear]");

  const filters = el("div", undefined, "toolbar");
  const typeSelect = el("select");
  typeSelect.setAttribute("aria-label", "Filter by account type");
  typeSelect.add(new Option("All account types", ""));
  const statusSelect = el("select");
  statusSelect.setAttribute("aria-label", "Filter by status");
  [["", "Any status"], ["active", "Active"], ["disabled", "Deactivated"]].forEach(([v, t]) => statusSelect.add(new Option(t, v)));
  statusSelect.value = statusFilter;
  const summary = el("p", "Loading…", "count");
  filters.append(summary);
  if (!readOnly) filters.append(typeSelect);
  filters.append(statusSelect);

  // Add-user form (admins only; hidden until the button is pressed)
  let addBox;
  if (!readOnly) {
    const add = el("button", "Add user");
    add.type = "button";
    addBox = el("div", undefined, "add-box");
    addBox.hidden = true;
    const grid = form(addBox, "Add user", "Create user", data => {
      const payload = obj(data);
      payload.organization_id = payload.organization_id ? Number(payload.organization_id) : null;
      return save(admin + "/users", "POST", payload, "Account created.");
    });
    for (const [key, text, type] of [["first_name", "First name", "text"], ["last_name", "Last name", "text"], ["username", "Username", "text"], ["email", "Email", "email"], ["mobile", "Mobile", "tel"], ["password", "Password", "password"]]) {
      field(grid, key, text, type, "", key !== "mobile");
    }
    select(grid, "organization_id", "Organization", [["", "No organization"], ...ctx.orgs.map(o => [o.id, o.name])]).required = false;
    add.addEventListener("click", () => { addBox.hidden = !addBox.hidden; add.textContent = addBox.hidden ? "Add user" : "Close form"; });
    filters.append(add);
  }

  const listBox = el("div", undefined, "list");
  const none = el("p", undefined, "empty");
  none.hidden = true;
  const pager = el("div", undefined, "pager");
  page.append(search);
  page.append(filters);
  if (addBox) page.append(addBox);
  page.append(listBox, none, pager);

  let ticket = 0; // ignore answers to searches that have been replaced by a newer one
  async function load() {
    const mine = ++ticket;
    const params = new URLSearchParams({ limit: PAGE, offset });
    if (query.trim()) params.set("q", query.trim());
    if (typeFilter && !readOnly) params.set("role", typeFilter);
    if (statusFilter) params.set("status", statusFilter);
    summary.textContent = "Searching…";
    let result;
    try { result = await api(endpoint + "?" + params); }
    catch (error) { if (mine === ticket) { summary.textContent = ""; notify(error.message, true); } return; }
    if (mine !== ticket) return;

    if (result.account_roles && typeSelect.options.length === 1) {
      result.account_roles.forEach(r => typeSelect.add(new Option(r, r)));
      typeSelect.value = typeFilter;
    }
    clear.hidden = !query.trim();
    const from = result.total ? offset + 1 : 0, to = offset + result.users.length;
    summary.textContent = query.trim()
      ? `${result.total} ${result.total === 1 ? "user matches" : "users match"} “${query.trim()}”`
      : `${result.total} ${result.total === 1 ? "user" : "users"}`;
    none.hidden = result.total > 0;
    none.textContent = query.trim() ? `No users match “${query.trim()}”. Try a name, an email, a username or part of a phone number.` : "No users yet.";
    listBox.replaceChildren(...result.users.map(user => userRow(user, ctx)));

    pager.replaceChildren();
    if (result.total > PAGE) {
      const prev = el("button", "← Previous", "quiet sm");
      prev.type = "button"; prev.disabled = offset === 0;
      prev.addEventListener("click", () => { offset = Math.max(0, offset - PAGE); load(); window.scrollTo({ top: 0, behavior: "smooth" }); });
      const next = el("button", "Next →", "quiet sm");
      next.type = "button"; next.disabled = to >= result.total;
      next.addEventListener("click", () => { offset += PAGE; load(); window.scrollTo({ top: 0, behavior: "smooth" }); });
      pager.append(prev, el("span", `${from}–${to} of ${result.total}`, "count"), next);
    }
  }

  search.addEventListener("submit", event => { event.preventDefault(); query = input.value; offset = 0; openUser = null; load(); });
  clear.addEventListener("click", () => { input.value = ""; query = ""; offset = 0; load(); input.focus(); });
  typeSelect.addEventListener("change", () => { typeFilter = typeSelect.value; offset = 0; load(); });
  statusSelect.addEventListener("change", () => { statusFilter = statusSelect.value; offset = 0; load(); });
  await load();
}

// One expandable row per user. The detail body is built the first time it opens.
function userRow(user, ctx) {
  const node = el("details", undefined, "list-item");
  const summary = el("summary");
  const tags = el("span", undefined, "tags");
  for (const role of user.workflow_roles || []) tags.append(el("span", role.name, "tag awaiting"));
  tags.append(typeTag(user), statusTag(user));
  summary.append(avatar(user), whoCell(user), tags);
  const body = el("div", undefined, "item-body" + (ctx.readOnly ? " one-col" : ""));
  node.append(summary, body);
  const build = () => {
    node.dataset.built = "1";
    if (ctx.readOnly) buildReadOnlyDetail(body, user); else buildAdminDetail(body, user, ctx);
  };
  if (openUser === user.id) { build(); node.open = true; }
  node.addEventListener("toggle", () => {
    if (node.open) {
      if (!node.dataset.built) build();
      openUser = user.id;
      for (const other of node.parentElement?.children || []) if (other !== node && other.open) other.open = false;
    } else if (openUser === user.id) openUser = null;
  });
  return node;
}
