import { state } from "../../../js/core/state.js";
import { go } from "../../../js/core/router.js";
import { empty, card, description, action } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { date } from "../../../js/core/format.js";
import { consumer } from "../shared.js";

export async function subscriptions(page) {
  const rows = await api(consumer+"/subscriptions");
  if (state.consumerMode) page.append(action("Browse plans",()=>go("pricing")));
  if (!rows.length) empty(page,"No model subscriptions have been assigned.");
  for (const p of rows) {
    const box = card(page,p.model_name,p.period + " · " + p.status);
    description(box,[["Starts",date(p.starts_at)],["Ends",date(p.ends_at)]]);
  }
}
