import { el, card, action } from "../../../js/core/dom.js";
import { state } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { consumer } from "../shared.js";

export async function overview(page) {
  const grid = el("div",undefined,"cards");
  page.append(grid);
  if (state.consumerMode) {
    const [devices, plans, clips] = await Promise.all([api(consumer+"/devices"),api(consumer+"/subscriptions"),api(consumer+"/recordings")]);
    for (const [name,count,view] of [["Paired devices",devices.length,"devices"],["Active subscriptions",plans.filter(x=>x.status==="Active").length,"subscriptions"],["Saved clips",clips.length,"recordings"]]) {
      const item = card(grid,name);
      item.append(el("div",count,"metric"),action("Open",()=>state.navigate(view)));
    }
    card(page,"Live cameras","Preview the camera connected to this browser.").append(action("Open live cameras",()=>state.navigate("cameras")));
  } else {
    for (const [view, label] of state.navItems.filter(([view]) => view !== "overview")) {
      card(grid, label).append(action("Open", () => state.navigate(view)));
    }
  }
}
