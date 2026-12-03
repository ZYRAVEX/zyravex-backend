import { el, card, description, form, field, select, obj } from "../../../js/core/dom.js";
import { state } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { consumer } from "../shared.js";
import { fillCountries, prepareMobile } from "../../../js/services/countries.js";
import { addPasswordToggle } from "../../../js/components/password-toggle.js";

export async function profile(page) {
  const me = await api(state.isConsumerAccount ? consumer+"/profile" : "/auth/me");
  description(card(page,"Account details"),[["Name",[me.first_name,me.last_name].filter(Boolean).join(" ") || "—"],["Username",me.username],["Email",me.email],["Mobile",me.mobile]]);
  if (!state.isConsumerAccount) return;
  const details = el("details",undefined,"card");
  details.append(el("summary","Update details"));
  page.append(details);
  const parent = form(details,"Edit profile","Save changes",async values=>{
    const body = obj(values);
    prepareMobile(body);
    const updated = await api("/webapp/profile","PUT",body);
    state.account = {...state.account, username:updated.username, email:updated.email};
    document.getElementById("identity").textContent = updated.username || updated.email;
    if (state.current === "profile") await state.navigate("profile");
    notify("Profile updated.");
  });
  for (const [key,label,type] of [["first_name","First name","text"],["last_name","Last name","text"],["username","Username","text"],["email","Email","email"]]) {
    field(parent,key,label,type,me[key]);
  }
  const country = select(parent,"country","Country and dialing code",[["","Loading countries…"]]);
  const mobile = field(parent,"mobile","Mobile number","tel");
  const password = field(parent,"current_password","Current password","password");
  password.autocomplete = "current-password";
  addPasswordToggle(password);
  const recovery = el("a","Reset password");
  recovery.href = "/reset-password";
  details.append(recovery);
  mobile.value = await fillCountries(country, me.mobile || "");
}
