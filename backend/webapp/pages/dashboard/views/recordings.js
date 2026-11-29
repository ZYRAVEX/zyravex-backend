import { el, empty, card, action } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { date, bytes } from "../../../js/core/format.js";
import { consumer } from "../shared.js";

export async function recordings(page) {
  const rows = await api(consumer+"/recordings");
  if (!rows.length) empty(page,"No saved clips. Record a clip under Live cameras.");
  for (const clip of rows) {
    const box = card(page,clip.label, date(clip.created_at)+" · "+bytes(clip.size_bytes));
    box.append(action("Download",async()=>{
      const res = await api(consumer+"/recordings/"+encodeURIComponent(clip.id)+"/download","GET",undefined,true);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = el("a");
      link.href = url;
      link.download = "zyravex-"+clip.id+(blob.type==="video/mp4"?".mp4":".webm");
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }));
  }
}
