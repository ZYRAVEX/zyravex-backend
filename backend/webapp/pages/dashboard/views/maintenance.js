// Admin ▸ Maintenance. One switch that puts the whole web app into maintenance mode.
// While it's on, everyone except administrators sees the maintenance page and only
// administrators can sign in. Turn it off to let everyone back in.
import { el, action, form, textarea } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { loadCss } from "../../../js/core/router.js";
import { setMaintenance } from "../../../js/services/maintenance.js";
import { date } from "../../../js/core/format.js";
import { state } from "../../../js/core/state.js";

const styles = new URL("./admin-tools.css", import.meta.url).href;

export async function maintenance(page) {
  loadCss(styles);
  const current = await api("/admin/maintenance");
  const on = current.enabled;

  const status = el("section", undefined, "card maint-status");
  status.dataset.on = String(on);
  const dot = el("span", undefined, "status-orb");
  const text = el("div");
  text.append(
    el("h3", on ? "Maintenance mode is ON" : "The site is live"),
    el("p", on
      ? "Visitors and customers see the maintenance page. Only administrators can sign in."
      : "Everyone can use Zyravex normally."),
  );
  if (current.updated_at) text.append(el("p", "Last changed " + date(current.updated_at), "meta-text"));
  status.append(dot, text);
  page.append(status);

  const grid = form(page, "Message shown on the maintenance page", on ? "Update message" : "Save message", data =>
    api("/admin/maintenance", "PUT", { enabled: on, message: data.get("message") }).then(result => {
      setMaintenance(result.enabled, result.message);
      notify("Message saved.");
    }));
  textarea(grid, "message", "Message", current.message, 3, true).maxLength = 300;

  const what = el("div", undefined, "card");
  what.append(el("h3", "What happens when it’s on"));
  const list = el("ul", undefined, "plain-list");
  for (const line of [
    "Every page of the site shows the maintenance page instead.",
    "Anyone signed in as a non-admin is sent to the maintenance page within a few seconds.",
    "Only administrators can sign in, using the Admin sign in button.",
    "The API refuses requests from anyone who isn’t an admin.",
    "If the server stops responding altogether, visitors see a similar “we’ll be right back” page automatically.",
  ]) list.append(el("li", line));
  what.append(list);
  page.append(what);

  const toggle = action(on ? "Turn maintenance OFF" : "Turn maintenance ON", async () => {
    if (!on && !confirm("Turn on maintenance mode? Everyone except administrators will be locked out until you turn it off.")) return;
    const message = page.querySelector("textarea[name=message]").value.trim() || current.message;
    const result = await api("/admin/maintenance", "PUT", { enabled: !on, message });
    setMaintenance(result.enabled, result.message);
    await state.navigate?.("maintenance");
    notify(result.enabled ? "Maintenance mode is ON." : "Maintenance mode is OFF. The site is live again.");
  }, on ? "" : "danger-solid");
  toggle.classList.add("lg");
  page.append(toggle);
}
