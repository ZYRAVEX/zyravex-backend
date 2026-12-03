// "My work": every work item an administrator assigned to me or to one of my roles.
import { el, action } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { date } from "../../../js/core/format.js";
import { loadCss } from "../../../js/core/router.js";
import { save } from "../shared.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;
export const STATUS = { todo: "To do", in_progress: "In progress", done: "Done" };
export const statusTag = status =>
  el("span", STATUS[status], "tag " + (status === "done" ? "" : status === "todo" ? "awaiting" : "type"));

function workCard(item) {
  const box = el("article", undefined, "card work-card");
  box.dataset.status = item.status;
  const head = el("div", undefined, "work-head");
  head.append(el("h3", item.title), statusTag(item.status));
  box.append(head);

  const meta = el("div", undefined, "work-meta");
  if (item.task_label) meta.append(el("span", item.task_label, "tag type"));
  meta.append(el("span", item.role_name ? "Team task · " + item.role_name : "Assigned to you", "meta-text"));
  if (item.due_at) {
    const overdue = item.status !== "done" && item.due_at * 1000 < Date.now();
    meta.append(el("span", (overdue ? "Overdue · " : "Due ") + date(item.due_at), overdue ? "tag offline" : "meta-text"));
  }
  box.append(meta);
  if (item.description) box.append(el("p", item.description, "work-desc"));
  if (item.status === "done" && item.completed_by_name) {
    box.append(el("p", "Completed by " + item.completed_by_name + " · " + date(item.completed_at), "meta-text"));
  }

  const path = "/workspace/work/" + item.id + "/status";
  const row = el("div", undefined, "row");
  if (item.status === "todo") row.append(action("Start", () => save(path, "PUT", { status: "in_progress" }, "Marked as in progress."), "quiet"));
  if (item.status !== "done") row.append(action("Mark done", () => save(path, "PUT", { status: "done" }, "Marked as done.")));
  else row.append(action("Reopen", () => save(path, "PUT", { status: "todo" }, "Work reopened."), "quiet"));
  box.append(row);
  return box;
}

export async function work(page) {
  loadCss(styles);
  const items = await api("/workspace/work");
  const open = items.filter(i => i.status !== "done");
  const done = items.filter(i => i.status === "done");
  page.append(el("p", open.length ? `${open.length} open · ${done.length} done` : "Nothing waiting for you right now.", "count"));
  if (!items.length) {
    page.append(el("p", "When an administrator assigns work to you or your team, it will appear here automatically.", "empty"));
    return;
  }
  const grid = el("div", undefined, "work-grid");
  open.forEach(item => grid.append(workCard(item)));
  page.append(grid);
  if (done.length) {
    const finished = el("details", undefined, "done-box");
    finished.append(el("summary", `Completed (${done.length})`));
    const list = el("div", undefined, "work-grid");
    done.forEach(item => list.append(workCard(item)));
    finished.append(list);
    page.append(finished);
  }
}
