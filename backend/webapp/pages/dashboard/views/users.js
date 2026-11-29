import { el, action, form, field, select, obj } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { admin, save } from "../shared.js";

export async function users(page) {
  const [list, roleData, orgs] = await Promise.all([api(admin+"/users"),api("/admin/workflow-roles"),api(admin+"/organizations")]);
  const grid = form(page,"Add user","Create user",data=>{
    const body = obj(data);
    body.organization_id = body.organization_id ? Number(body.organization_id) : null;
    return save(admin+"/users","POST",body,"Account created.");
  });
  for (const [key,label,type] of [["first_name","First name","text"],["last_name","Last name","text"],["username","Username","text"],["email","Email","email"],["mobile","Mobile","tel"],["password","Password","password"]]) field(grid,key,label,type,"",key!=="mobile");
  select(grid,"organization_id","Organization",[["","No organization"],...orgs.map(o=>[o.id,o.name])]).required=false;
  const role = form(page,"Add role","Create role",data=>save("/admin/workflow-roles","POST",obj(data),"Role created."));
  field(role,"name","Role name");
  for (const r of roleData.roles) {
    const detail = el("details",undefined,"card");
    detail.append(el("summary",r.name));
    page.append(detail);
    const path = "/admin/workflow-roles/"+r.id;
    const grid = form(detail,"Permissions","Save permissions",data=>save(path+"/permissions","PUT",{permissions:data.getAll("permission")},"Permissions saved."));
    for (const p of roleData.available_permissions) {
      const check = field(grid,"permission",p,"checkbox",p,false);
      check.checked = r.permissions.includes(p);
    }
    const assign = form(detail,"Assign member","Assign",data=>save(path+"/members/"+data.get("user_id"),"PUT",undefined,"Member assigned."));
    select(assign,"user_id","User",list.filter(u=>!u.disabled).map(u=>[u.id,u.username||u.email]));
    for (const id of r.member_ids) {
      const member = list.find(u=>u.id===id);
      detail.append(action("Remove "+(member?.username||member?.email||id),()=>save(path+"/members/"+id,"DELETE",undefined,"Role removed.")));
    }
  }
  for (const user of list) {
    const box = el("details",undefined,"card");
    box.append(el("summary",(user.username||user.email)+" · "+(user.disabled?"deactivated":user.role)));
    page.append(box);
    if (user.disabled) continue;
    const edit = form(box,"Account details","Save account",data=>{
      const body = obj(data);
      if (!body.password) delete body.password;
      return save(admin+"/users/"+user.id,"PUT",body,"Account updated.");
    });
    field(edit,"username","Username","text",user.username);
    field(edit,"email","Email","email",user.email);
    field(edit,"mobile","Mobile","tel",user.mobile,false);
    field(edit,"password","New password","password","",false);
    box.append(action("Unlock sign-in",async()=>{
      await api(admin+"/users/"+user.id+"/unlock-login","POST");
      notify("Account sign-in cleared. Browser or IP cooldowns may still apply.");
    }));
    if (user.role !== "superadmin") box.append(action("Deactivate",async()=>{
      if (confirm("Deactivate this account and revoke sessions?")) await save(admin+"/users/"+user.id,"DELETE",undefined,"Account deactivated.");
    },"quiet danger"));
    if (user.role === "consumer") {
      const sub = form(box,"Assign model subscription","Assign subscription",async data=>{
        const body = obj(data);
        body.starts_at = new Date(body.starts_at).toISOString();
        body.ends_at = new Date(body.ends_at).toISOString();
        await api(admin+"/users/"+user.id+"/model-subscriptions","POST",body);
        notify("Subscription assigned.");
      });
      field(sub,"model_name","Model name");
      select(sub,"period","Billing period",[["monthly","Monthly"],["annual","Annual"]]);
      field(sub,"starts_at","Starts","datetime-local");
      field(sub,"ends_at","Ends","datetime-local");
    }
  }
}
