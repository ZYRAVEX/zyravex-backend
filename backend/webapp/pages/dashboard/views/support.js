import { getPendingPlan, clearPendingPlan, planSubject } from "../../../js/services/subscribe.js";
import { el, empty, card, action, form, field, obj, stripEmptyFiles } from "../../../js/core/dom.js";
import { state, sysAdmin } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { save } from "../shared.js";

export async function tickets(page) {
  if (state.consumerMode && !state.support) {
    const grid = form(page,"Open a ticket","Send ticket",async data=>{
      await save("/support/tickets","POST",stripEmptyFiles(data),"Ticket submitted.");
      clearPendingPlan();
    });
    const subject = field(grid,"subject","Subject");
    const pending = getPendingPlan();
    if (pending) subject.value = planSubject(pending);
    field(grid,"description","Description");
    field(grid,"image","Attachment","file","",false);
  }
  const rows = await api("/support/tickets?limit=100");
  if (!rows.length) empty(page,"No support tickets.");
  for (const ticket of rows) {
    const box = card(page,ticket.subject,ticket.review_status+" · "+ticket.status);
    const detail = el("div");
    box.append(action("Open ticket",async()=>{
      const data = await api("/support/tickets/"+ticket.id);
      detail.replaceChildren();
      const path = "/support/tickets/"+ticket.id;
      for (const message of data.messages) detail.append(el("p",message.message));
      if (data.image_url) detail.append(action("View attachment",async()=>{
        const response = await api(path+"/image","GET",undefined,true);
        const url = URL.createObjectURL(await response.blob());
        const img = el("img",undefined,"product");
        img.src=url;
        img.alt="Ticket attachment";
        img.onload=img.onerror=()=>URL.revokeObjectURL(url);
        detail.append(img);
      }));
      if ((state.support || sysAdmin()) && data.review_status==="pending" && data.requester_id !== state.account.id) {
        detail.append(action("Approve",()=>save(path+"/review","POST",{decision:"approved"},"Ticket approved.")),action("Reject",()=>save(path+"/review","POST",{decision:"rejected"},"Ticket rejected.")));
      }
      if (data.review_status==="approved" && data.status!=="resolved") {
        const reply = form(detail,"Reply","Send reply",values=>save(path+"/messages","POST",obj(values),"Reply sent."));
        field(reply,"message","Message");
        if (state.support || sysAdmin()) detail.append(action("Resolve",()=>save(path+"/resolve","POST",undefined,"Ticket resolved.")));
      }
    }),detail);
  }
}
