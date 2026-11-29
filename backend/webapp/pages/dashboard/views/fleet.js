import { el, empty, card, action, form, field, select, obj, stripEmptyFiles } from "../../../js/core/dom.js";
import { allowed, sysAdmin } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { admin, workflow, save } from "../shared.js";

export async function fleet(page) {
  if (allowed("device.register")) {
    const grid = form(page,"Register a product device","Register device",data=>save(workflow+"/with-images","POST",stripEmptyFiles(data),"Device registered."));
    field(grid,"serial_number","Serial number");
    field(grid,"model_code","Model code");
    for (const [key,label] of [["pcb","PCB"],["enclosure","Enclosure"],["assembled","Assembled device"]]) field(grid,key+"_image",label,"file","",false);
  }
  const list = await api("/admin/manage/devices");
  if (!list.length) empty(page,"No registered devices.");
  for (const device of list) {
    const box = card(page,device.model_code,"Serial "+device.serial_number+" · "+device.status.replaceAll("_"," "));
    const details = el("details");
    details.append(el("summary","Device actions"));
    box.append(details);
    const base = workflow+"/"+device.id;
    if (sysAdmin()) {
      const edit = form(details,"Device details","Update device",data=>save(admin+"/devices/"+device.id,"PUT",obj(data),"Device updated."));
      field(edit,"serial_number","Serial number","text",device.serial_number);
      if (device.status === "pending_test") field(edit,"model_code","Model code","text",device.model_code);
      details.append(action("Delete device",async()=>{
        if (confirm("Delete this device, its tests and linked listing?")) await save(admin+"/devices/"+device.id,"DELETE",undefined,"Device deleted.");
      },"quiet danger"));
    }
    if (allowed("device.test") && device.status!=="published") {
      const grid = form(details,"Device test","Save test",data=>save(base+"/tests","POST",{passed:data.get("decision")==="pass",notes:data.get("notes")},"Test recorded."));
      select(grid,"decision","Result",[["pass","Pass"],["fail","Fail"]]);
      field(grid,"notes","Notes","text","",false);
    }
    if (allowed("catalog.publish") && device.status==="test_passed") {
      const grid = form(details,"Publish product","Publish product",data=>save(base+"/publish","POST",obj(data),"Product published."));
      field(grid,"name","Product name");
      field(grid,"description","Description","text","",false);
    }
    if (allowed("catalog.edit") && device.status==="published") {
      const grid = form(details,"Edit catalog listing","Save listing",data=>{
        if (data.get("price_minor")==="") data.delete("price_minor");
        return save(admin+"/devices/"+device.id+"/catalog","PUT",stripEmptyFiles(data),"Listing saved.");
      });
      field(grid,"name","Product name","text",device.name);
      field(grid,"description","Description","text",device.description,false);
      field(grid,"price_minor","Price in minor units","number",device.price_minor,false);
      const images = el("div");
      let count = 0;
      function addImage() { field(images,"product_images","Product image "+(++count),"file","",false); }
      addImage();
      images.append(action("Add more images",addImage));
      grid.append(images);
    }
    if (sysAdmin() && ["test_passed","published"].includes(device.status)) details.append(action("Issue pairing code",async()=>{
      const value = await api(admin+"/devices/"+device.id+"/pairing-code","POST");
      showSecret("One-time pairing code",value.pairing_code);
    }));
  }
}
function showSecret(title, value) {
  const dialog = el("dialog");
  dialog.append(el("h2",title),el("pre",value),action("Done",()=>dialog.close()));
  dialog.addEventListener("close",()=>dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
