// Admin ▸ Tasks. Two sections:
//   Assigned work : hand a concrete job to a role or a person (it appears on their dashboard)
//   Task types    : the catalogue of tasks roles can be given. Add one and it is instantly
//                   available when editing roles. No code change needed.
import { el, action, form, field, select, textarea, segmented } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { date } from "../../../js/core/format.js";
import { loadCss } from "../../../js/core/router.js";
import { state } from "../../../js/core/state.js";
import { save } from "../shared.js";
import { displayName } from "./users.js";
import { statusTag } from "./work.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;
const lists = new URL("./admin-lists.css", import.meta.url).href;
let section = "work";

function assignWork(page, definitions, roles, users) {
  const open = el("button", "Assign work");
  open.type = "button";
  const box = el("div", undefined, "add-box");
  box.hidden = true;
  const grid = form(box, "Assign work", "Assign", data => {
    const body = { title: data.get("title"), description: data.get("description") || "",
      task_key: data.get("task_key") || null, due_at: data.get("due_at") ? new Date(data.get("due_at")).toISOString() : null };
    if (data.get("kind") === "role") body.role_id = Number(data.get("role_id"));
    else body.user_id = Number(data.get("user_id"));
    return save("/admin/tasks/work", "POST", body, "Work assigned. It is on their dashboard now.");
  });
  field(grid, "title", "What needs doing");
  textarea(grid, "description", "Details (optional)", "", 3);
  select(grid, "task_key", "Task type", [["", "General work"], ...definitions.filter(d => d.is_active).map(d => [d.key, d.label])]).required = false;
  const kind = select(grid, "kind", "Assign to", [["role", "A role (every member sees it)"], ["person", "One person"]]);
  const role = select(grid, "role_id", "Role", roles.map(r => [r.id, `${r.name} (${r.member_ids.length})`]));
  const person = select(grid, "user_id", "Person", users.filter(u => !u.disabled).map(u => [u.id, `${displayName(u)} (${u.email})`]));
  person.required = false;
  person.parentElement.hidden = true;
  kind.addEventListener("change", () => {
    role.parentElement.hidden = kind.value !== "role";
    person.parentElement.hidden = kind.value !== "person";
    role.required = kind.value === "role";
    person.required = kind.value === "person";
  });
  field(grid, "due_at", "Due (optional)", "datetime-local", "", false);
  open.addEventListener("click", () => { box.hidden = !box.hidden; open.textContent = box.hidden ? "Assign work" : "Close form"; });
  return [open, box];
}

function workList(page, items) {
  if (!items.length) { page.append(el("p", "No work has been assigned yet.", "empty")); return; }
  for (const item of items) {
    const box = el("article", undefined, "card work-card");
    box.dataset.status = item.status;
    const head = el("div", undefined, "work-head");
    head.append(el("h3", item.title), statusTag(item.status));
    const meta = el("div", undefined, "work-meta");
    meta.append(el("span", item.role_name ? "Role · " + item.role_name : "Person · " + item.user_name, "tag type"));
    if (item.task_label) meta.append(el("span", item.task_label, "meta-text"));
    if (item.due_at) meta.append(el("span", "Due " + date(item.due_at), "meta-text"));
    if (item.status === "done") meta.append(el("span", "Done by " + (item.completed_by_name || "—"), "meta-text"));
    box.append(head, meta);
    if (item.description) box.append(el("p", item.description, "work-desc"));
    const row = el("div", undefined, "row");
    const body = status => ({ title: item.title, description: item.description, task_key: item.task_key,
      role_id: item.role_id, user_id: item.user_id, due_at: item.due_at ? new Date(item.due_at * 1000).toISOString() : null, status });
    if (item.status !== "done") row.append(action("Mark done", () => save("/admin/tasks/work/" + item.id, "PUT", body("done"), "Marked as done.")));
    else row.append(action("Reopen", () => save("/admin/tasks/work/" + item.id, "PUT", body("todo"), "Work reopened."), "quiet"));
    row.append(action("Delete", async () => {
      if (confirm("Delete this work item?")) await save("/admin/tasks/work/" + item.id, "DELETE", undefined, "Work deleted.");
    }, "quiet danger"));
    box.append(row);
    page.append(box);
  }
}

function taskTypes(page, definitions) {
  const open = el("button", "Add task type");
  open.type = "button";
  const box = el("div", undefined, "add-box");
  box.hidden = true;
  const grid = form(box, "Add task type", "Create task type", data =>
    save("/admin/tasks/definitions", "POST", { label: data.get("label"), description: data.get("description") || "" }, "Task type created. You can now give it to roles."));
  field(grid, "label", "Name");
  textarea(grid, "description", "What does this task cover?", "", 2);
  open.addEventListener("click", () => { box.hidden = !box.hidden; open.textContent = box.hidden ? "Add task type" : "Close form"; });
  page.append(el("p", "Task types are what you give to roles. Built-in ones control real tools (like testing devices); the ones you add here appear as work for the people who hold them.", "hint-text"));
  const bar = el("div", undefined, "toolbar");
  bar.append(el("p", definitions.length + " task types", "count"), open);
  page.append(bar, box);

  const list = el("div", undefined, "list");
  page.append(list);
  for (const def of definitions) {
    const node = el("details", undefined, "list-item");
    const summary = el("summary");
    const who = el("div", undefined, "who");
    who.append(el("strong", def.label), el("small", def.key));
    const tags = el("span", undefined, "tags");
    tags.append(el("span", def.builtin ? "Built-in" : "Custom", "tag type"));
    if (!def.is_active) tags.append(el("span", "Off", "tag offline"));
    tags.append(el("span", def.roles_using + (def.roles_using === 1 ? " role" : " roles"), "tag awaiting"));
    summary.append(el("span", "✓", "avatar role-icon"), who, tags);
    const body = el("div", undefined, "item-body one-col");
    node.append(summary, body);
    node.addEventListener("toggle", () => {
      if (!node.open || node.dataset.built) return;
      node.dataset.built = "1";
      const edit = form(body, "Edit task type", "Save", data => save("/admin/tasks/definitions/" + encodeURIComponent(def.key), "PUT",
        { label: data.get("label"), description: data.get("description") || "", sort_order: Number(data.get("sort_order") || 100), is_active: def.builtin ? true : data.get("is_active") !== null }, "Task type saved."));
      field(edit, "label", "Name", "text", def.label);
      textarea(edit, "description", "Description", def.description, 2);
      field(edit, "sort_order", "Display order", "number", def.sort_order, false);
      if (!def.builtin) {
        const label = el("label", undefined, "check");
        const active = el("input");
        active.type = "checkbox"; active.name = "is_active"; active.checked = def.is_active;
        label.append(active, document.createTextNode(" Available to give to roles"));
        edit.append(label);
        body.append(action("Delete task type", async () => {
          if (confirm("Delete this task type? Roles will lose it.")) await save("/admin/tasks/definitions/" + encodeURIComponent(def.key), "DELETE", undefined, "Task type deleted.");
        }, "quiet danger"));
      }
    });
    list.append(node);
  }
}

export async function tasks(page) {
  loadCss(lists);
  loadCss(styles);
  const [definitions, items, roleData, users] = await Promise.all([
    api("/admin/tasks/definitions"), api("/admin/tasks/work"), api("/admin/workflow-roles"), api("/admin/manage/users"),
  ]);
  segmented(page, [["work", `Assigned work (${items.filter(i => i.status !== "done").length} open)`], ["types", "Task types"]], section, key => {
    section = key;
    state.navigate("tasks");
  });
  if (section === "types") { taskTypes(page, definitions); return; }
  const [open, box] = assignWork(page, definitions, roleData.roles, users);
  const bar = el("div", undefined, "toolbar");
  bar.append(el("p", items.length + " work items", "count"), open);
  page.append(bar, box);
  workList(page, items);
}
