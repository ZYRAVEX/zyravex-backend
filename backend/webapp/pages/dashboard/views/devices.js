import { empty, card, form, field, obj } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { consumer, save } from "../shared.js";

export async function ownedDevices(page) {
  const grid = form(page,"Pair a camera","Pair device",data=>save(consumer+"/devices","POST",obj(data),"Device paired."));
  field(grid,"serial_number","Serial number");
  field(grid,"pairing_code","Pairing code","password");
  const list = await api(consumer+"/devices");
  if (!list.length) empty(page,"No devices paired.");
  for (const d of list) card(page,d.name || d.model_code,"Serial " + d.serial_number);
}
