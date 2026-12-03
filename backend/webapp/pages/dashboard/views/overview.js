import { el, card, action } from "../../../js/core/dom.js";
import { state } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { loadCss } from "../../../js/core/router.js";
import { consumer } from "../shared.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;

const BLURBS = {
  profile: "Your own account details.",
  support: "Review and resolve customer complaint tickets.",
  fleet: "Register, test and publish devices.",
  catalog: "The public product catalogue.",
  users: "Search every account. Open one to see all its data.",
  roles: "Create roles and hand over tasks. Dashboards change by themselves.",
  tasks: "Task types, and work you assign to roles or people.",
  plans: "Edit the plans on the Subscription page.",
  subs: "Assign, edit or revoke customers’ subscriptions.",
  health: "Device health across the fleet.",
  server: "Uptime, disk space and request timing.",
  maintenance: "Lock the site for everyone except admins.",
  database: "Browse every table in the SQLite database.",
  logs: "Watch the backend log live.",
};
const hasTab = key => state.tabs.some(tab => tab.key === key);

// The tasks an administrator has granted to this person, as cards that open the matching tool.
function taskCards(page) {
  const tasks = state.manifest?.tasks || [];
  if (!tasks.length) return;
  page.append(el("h2", "Your tasks", "section-title"));
  const grid = el("div", undefined, "cards");
  page.append(grid);
  for (const task of tasks) {
    const item = card(grid, task.label, task.description);
    if (hasTab(task.view)) item.append(action("Open", () => state.navigate(task.view)));
  }
}

function workCard(grid) {
  const open = state.manifest?.open_work || 0;
  if (!hasTab("work")) return;
  const item = card(grid, "Work for you");
  item.append(el("div", open, "metric"), el("p", open ? "open items assigned to you or your team" : "Nothing waiting. New work shows up here automatically."));
  item.append(action("Open my work", () => state.navigate("work")));
}

export async function overview(page) {
  loadCss(styles);
  const grid = el("div", undefined, "cards");
  page.append(grid);

  if (state.consumerMode) {
    const [devices, plans, clips] = await Promise.all([api(consumer + "/devices"), api(consumer + "/subscriptions"), api(consumer + "/recordings")]);
    for (const [name, count, view] of [["Paired devices", devices.length, "devices"], ["Active subscriptions", plans.filter(x => x.status === "Active").length, "subscriptions"], ["Saved clips", clips.length, "recordings"]]) {
      const item = card(grid, name);
      item.append(el("div", count, "metric"), action("Open", () => state.navigate(view)));
    }
    workCard(grid);
    card(page, "Live cameras", "Preview the camera connected to this browser.").append(action("Open live cameras", () => state.navigate("cameras")));
    taskCards(page);
    return;
  }

  if (state.mode === "staff") {
    page.querySelector("h1").after(el("p", "This is your work dashboard. What you see here is set by your administrator and updates automatically.", "lede"));
    workCard(grid);
    if (!grid.children.length) grid.remove();
    taskCards(page);
    if (!state.manifest?.tasks?.length && !hasTab("work")) page.append(el("p", "No tasks have been assigned to you yet.", "empty"));
    return;
  }

  // Administrators: shortcut cards, grouped like the sidebar.
  grid.remove();
  const groups = new Map();
  for (const tab of state.tabs.filter(t => t.key !== "overview")) {
    const name = tab.group || "General";
    groups.set(name, [...(groups.get(name) || []), tab]);
  }
  for (const [name, tabs] of groups) {
    page.append(el("h2", name, "section-title"));
    const cards = el("div", undefined, "cards");
    page.append(cards);
    for (const tab of tabs) card(cards, tab.label, BLURBS[tab.key]).append(action("Open", () => state.navigate(tab.key)));
  }
}
