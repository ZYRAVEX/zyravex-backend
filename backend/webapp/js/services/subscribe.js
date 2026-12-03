// What happens when someone picks a plan on the Subscription page.
// There is no payment gateway yet, so paid plans become a support request.
// When you add real checkout, replace the body of showPlanDialog() only.
import { state } from "../core/state.js";
import { el } from "../core/dom.js";
import { notify } from "../core/notify.js";
import { go } from "../core/router.js";

const KEY = "zyravex.plan";

export function getPendingPlan() {
  try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; }
}
export function clearPendingPlan() { try { sessionStorage.removeItem(KEY); } catch { /* ignore */ } }
const setPendingPlan = value => { try { sessionStorage.setItem(KEY, JSON.stringify(value)); } catch { /* ignore */ } };

export const planSubject = ({ name, period }) => `Plan request: ${name} (${period})`;

// `plan` is a plan from GET /plans. Free = price 0; custom = no price. Both come from the
// admin-edited data, not from hard-coded plan names.
export async function choosePlan(plan, period) {
  const isFree = plan.monthly_minor === 0;
  const isCustom = plan.monthly_minor == null;
  const selection = { id: plan.slug, name: plan.name, period: isCustom ? "custom" : period };
  if (isFree) {
    clearPendingPlan();
    return go(state.account ? "dashboard" : "signup", { push: true });
  }
  setPendingPlan(selection);
  if (!state.account) {
    notify("Create a free account to continue with " + plan.name + ".");
    return go("signup", { push: true });
  }
  showPlanDialog(selection);
}

export function resumePendingPlan() {
  const pending = getPendingPlan();
  if (pending && state.account?.role === "consumer") showPlanDialog(pending);
}

export function showPlanDialog(selection) {
  if (state.account?.role !== "consumer") {
    notify("Plans are assigned to consumer accounts. Admins can assign one under Users & roles.", true);
    return;
  }
  const dialog = el("dialog", undefined, "plan-dialog");
  const close = () => dialog.close();
  const subject = el("pre", planSubject(selection));
  const open = el("button", "Open support ticket");
  open.type = "button";
  open.addEventListener("click", async () => { close(); await go("dashboard"); state.navigate?.("support"); });
  const later = el("button", "Not now", "quiet");
  later.type = "button";
  later.addEventListener("click", () => { clearPendingPlan(); close(); });
  const row = el("div", undefined, "row");
  row.append(open, later);
  dialog.append(
    el("h2", "Activate " + selection.name),
    el("p", "Online checkout isn’t switched on yet. Open a support ticket with this subject and our team will activate the plan on your account."),
    subject, row,
  );
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
