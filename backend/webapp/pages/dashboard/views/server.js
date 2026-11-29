import { el, card, action } from "../../../js/core/dom.js";
import { state } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { bytes } from "../../../js/core/format.js";

export async function server(page) {
  page.append(action("Refresh report",()=>state.navigate("server")));
  const start = performance.now();
  const data = await api("/admin/monitoring/server");
  const latency = Math.round(performance.now()-start);
  const grid = el("div",undefined,"cards");
  page.append(grid);
  for (const [label,value] of [["API status",data.status],["Database",data.database],["Uptime",Math.floor(data.uptime_seconds/60)+" min"],["Free disk",bytes(data.disk_free_bytes)]]) {
    card(grid,label).append(el("div",value,"metric"));
  }
  const box = card(page,"Server response","Read-only output from the server health endpoint.");
  box.append(el("pre","GET /admin/monitoring/server  ·  HTTP 200  ·  "+latency+" ms\n\n"+JSON.stringify(data,null,2)));
}
