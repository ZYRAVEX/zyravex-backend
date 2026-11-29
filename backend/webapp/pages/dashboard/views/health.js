import { el, empty, card, description, action } from "../../../js/core/dom.js";
import { state, sysAdmin } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { date } from "../../../js/core/format.js";
import { consumer } from "../shared.js";

export async function health(page) {
  page.append(action("Refresh report",()=>state.navigate("health")));
  const rows = await api(state.consumerMode ? consumer+"/device-health" : "/admin/monitoring/devices");
  if (!rows.length) empty(page,state.consumerMode ? "Pair a camera to see its health." : "No devices are registered.");
  for (const d of rows) {
    const box = card(page,d.model_code,"Serial " + d.serial_number);
    box.append(el("span",d.health,"tag "+d.health));
    description(box,[["Device ID",d.id],["Last seen",date(d.last_seen)],["Battery",d.battery == null ? "—" : d.battery+"%"],["Firmware",d.firmware],["Workflow",d.status]]);
    if (sysAdmin()) box.append(action("Provision heartbeat token",async()=>{
      if (!confirm("Issue a new token? Any previous heartbeat token will stop working.")) return;
      const {heartbeat_token} = await api("/admin/monitoring/devices/"+d.id+"/heartbeat-token","POST");
      const dialog = el("dialog");
      dialog.append(el("h2","Device heartbeat token"),el("p","Copy this token into the device’s configuration."),el("pre",heartbeat_token));
      dialog.append(action("Done",()=>dialog.close()));
      dialog.addEventListener("close",()=>dialog.remove());
      document.body.append(dialog);
      dialog.showModal();
    }));
  }
}
