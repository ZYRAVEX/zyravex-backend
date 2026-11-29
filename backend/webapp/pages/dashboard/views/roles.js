// Admin ▸ Roles tab: every workflow role with its member count. Click a role to see
// exactly which users have it, add or remove members, and edit its permissions.
import { el, action, form, field, select, obj } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { loadCss } from "../../../js/core/router.js";
import { admin, save } from "../shared.js";
import { avatar, whoCell, typeTag, displayName } from "./users.js";

const styles = new URL("./admin-lists.css", import.meta.url).href;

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

  // Right: assign + permissions
  const manage = el("div", undefined, "panel");
  body.append(members, manage);

  const candidates = userList.filter(u => !u.disabled && !role.member_ids.includes(u.id));
  if (candidates.length) {
    const assign = form(manage, "Assign member", "Assign", data => save(path + "/members/" + data.get("user_id"), "PUT", undefined, "Member assigned."));
    select(assign, "user_id", "User", candidates.map(u => [u.id, displayName(u) + " (" + (u.email || u.username) + ")"]));
  } else {
    manage.append(el("p", "Every active user already has this role.", "empty"));
  }

  const perms = form(manage, "Permissions", "Save permissions", data => save(path + "/permissions", "PUT", { permissions: data.getAll("permission") }, "Permissions saved."));
  for (const p of roleData.available_permissions) {
    field(perms, "permission", p, "checkbox", p, false).checked = role.permissions.includes(p);
  }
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
  const grid = form(addBox, "Add role", "Create role", data => save("/admin/workflow-roles", "POST", obj(data), "Role created."));
  field(grid, "name", "Role name");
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
    who.append(el("strong", role.name), el("small", plural(role.permissions.length, "permission")));
    const tags = el("span", undefined, "tags");
    tags.append(el("span", plural(role.member_ids.length, "user"), "tag type"));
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
