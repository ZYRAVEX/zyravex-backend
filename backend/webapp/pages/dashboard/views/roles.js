// Admin ▸ Roles. A role is a named bundle of tasks. Give people a role and their dashboard
// changes by itself (within seconds) to match. A role can ADD tools to the customer
// dashboard, or REPLACE it with a work dashboard (e.g. Manufacturer).
import { el, action, form, field, select, textarea, checkbox } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { loadCss } from "../../../js/core/router.js";
import { admin, save } from "../shared.js";
import { avatar, whoCell, typeTag, displayName } from "./users.js";
import { notify } from "../../../js/core/notify.js";
import { state } from "../../../js/core/state.js";

const styles = new URL("./admin-lists.css", import.meta.url).href;
const MODES = [["replace", "Work dashboard: replaces the customer dashboard"], ["extend", "Keep the customer dashboard and add these tools"]];
// The tab each kind of task opens on the worker's dashboard.
const OPENS = { fleet: "Device operations", support: "Complaint tickets", plans: "Subscription plans", subs: "Customer subscriptions", users: "Customer lookup", work: "My work" };

// A tick-list of every task an admin can hand over. Each one says what it unlocks.
function taskChecklist(parent, tasks, checkedKeys = []) {
  for (const task of tasks) {
    const box = checkbox(parent, "permission", task.label, checkedKeys.includes(task.key));
    box.value = task.key;
    const note = [task.description, OPENS[task.view] ? `Opens the “${OPENS[task.view]}” tab.` : ""].filter(Boolean).join(" ");
    if (note) box.parentElement.append(el("small", note, "hint"));
  }
}

let openRole = null; // remembered between reloads

const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");

function buildDetail(body, role, userList, roleData) {
  const path = "/admin/workflow-roles/" + role.id;

  // Left: who has this role
  const members = el("div", undefined, "panel");
  members.append(el("h3", "Members (" + role.member_ids.length + ")"));
  if (!role.member_ids.length) members.append(el("p", "No users have this role yet.", "empty"));
  for (const id of role.member_ids) {
    const user = userList.find(u => u.id === id);
    const row = el("div", undefined, "member-row");
    if (user) row.append(avatar(user), whoCell(user), typeTag(user));
    else row.append(el("span", "?", "avatar"), el("div", "User #" + id, "who"), el("span"));
    row.append(action("Remove", () => save(path + "/members/" + id, "DELETE", undefined, "Role removed from " + (user ? displayName(user) : "user") + "."), "quiet danger sm"));
    members.append(row);
  }

  // Right: settings, assign, tasks
  const manage = el("div", undefined, "panel");
  body.append(members, manage);

  const settings = form(manage, "Role settings", "Save settings", data => save(path, "PUT", {
    name: data.get("name"), description: data.get("description") || "", dashboard_mode: data.get("dashboard_mode"),
  }, "Role updated. Members' dashboards refresh automatically."));
  field(settings, "name", "Role name", "text", role.name);
  textarea(settings, "description", "Description", role.description || "", 2);
  select(settings, "dashboard_mode", "Dashboard for members", MODES).value = role.dashboard_mode;

  const candidates = userList.filter(u => !u.disabled && !role.member_ids.includes(u.id));
  if (candidates.length) {
    const assign = form(manage, "Assign member", "Assign", data => save(path + "/members/" + data.get("user_id"), "PUT", undefined, "Member assigned. Their dashboard updates automatically."));
    select(assign, "user_id", "User", candidates.map(u => [u.id, displayName(u) + " (" + (u.email || u.username) + ")"]));
  } else {
    manage.append(el("p", "Every active user already has this role.", "empty"));
  }

  const perms = form(manage, "Tasks handed to this role", "Save tasks", data => save(path + "/permissions", "PUT", { permissions: data.getAll("permission") }, "Tasks saved. Members' dashboards refresh automatically."));
  taskChecklist(perms, roleData.available_tasks, role.permissions);
  manage.append(action("Delete role", async () => {
    if (confirm(`Delete the ${role.name} role? ${plural(role.member_ids.length, "member")} will lose its tasks.`)) {
      await save(path, "DELETE", undefined, "Role deleted.");
    }
  }, "quiet danger"));
}

export async function roles(page) {
  loadCss(styles);
  const [userList, roleData] = await Promise.all([api(admin + "/users"), api("/admin/workflow-roles")]);

  const toolbar = el("div", undefined, "toolbar");
  const count = el("p", plural(roleData.roles.length, "role"), "count");
  const add = el("button", "Add role");
  add.type = "button";
  toolbar.append(count, add);

  const addBox = el("div", undefined, "add-box");
  addBox.hidden = true;
  const grid = form(addBox, "Create a role and hand over tasks", "Create role", async data => {
    const created = await api("/admin/workflow-roles", "POST", {
      name: data.get("name"), description: data.get("description") || "", dashboard_mode: data.get("dashboard_mode"),
    });
    const tasks = data.getAll("permission");
    if (tasks.length) await api(`/admin/workflow-roles/${created.id}/permissions`, "PUT", { permissions: tasks });
    openRole = created.id;
    await state.navigate("roles");
    notify("Role created. Now assign people to it and their dashboards will change automatically.");
  });
  field(grid, "name", "Role name");
  textarea(grid, "description", "What is this role for? (optional)", "", 2);
  select(grid, "dashboard_mode", "Dashboard for members", MODES);
  const heading = el("p", "Tasks to hand over", "hint-text");
  grid.append(heading);
  taskChecklist(grid, roleData.available_tasks);
  add.addEventListener("click", () => {
    addBox.hidden = !addBox.hidden;
    add.textContent = addBox.hidden ? "Add role" : "Close form";
  });

  const listBox = el("div", undefined, "list");
  page.append(toolbar, addBox, listBox);
  if (!roleData.roles.length) page.append(el("p", "No roles yet.", "empty"));

  const items = roleData.roles.map(role => {
    const node = el("details", undefined, "list-item");
    const summary = el("summary");
    const who = el("div", undefined, "who");
    who.append(el("strong", role.name), el("small", role.description || plural(role.permissions.length, "task")));
    const tags = el("span", undefined, "tags");
    tags.append(el("span", role.dashboard_mode === "replace" ? "Work dashboard" : "Adds tools", "tag awaiting"),
      el("span", plural(role.member_ids.length, "user"), "tag type"));
    summary.append(el("span", "★", "avatar role-icon"), who, tags);
    const body = el("div", undefined, "item-body");
    node.append(summary, body);
    const build = () => { node.dataset.built = "1"; buildDetail(body, role, userList, roleData); };
    if (openRole === role.id) { build(); node.open = true; }
    node.addEventListener("toggle", () => {
      if (node.open) {
        if (!node.dataset.built) build();
        openRole = role.id;
        for (const other of items) if (other.node !== node && other.node.open) other.node.open = false;
      } else if (openRole === role.id) openRole = null;
    });
    listBox.append(node);
    return { node };
  });
}
