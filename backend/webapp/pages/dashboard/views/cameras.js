import { el, card, action, select } from "../../../js/core/dom.js";
import { state } from "../../../js/core/state.js";
import { api } from "../../../js/core/api.js";
import { notify } from "../../../js/core/notify.js";
import { consumer } from "../shared.js";

export function cameras(page) {
  const box = card(page,"Local camera preview");
  const media = navigator.mediaDevices;
  const source = select(box,"camera","Camera source",[["","Default camera"]]);
  const status = el("p","Start a preview to request camera access.");
  const video = el("video");
  video.autoplay = true;
  video.muted = true;
  video.playsInline = true;
  const row = el("div",undefined,"row");
  let stream, recorder, timer, request = 0, leaving = false;
  function stopPreview() {
    request++;
    if (recorder?.state === "recording") recorder.stop();
    stream?.getTracks().forEach(track=>track.stop());
    stream = undefined;
    video.srcObject = null;
    status.textContent = "Preview stopped.";
  }
  state.release = () => { leaving = true; clearTimeout(timer); stopPreview(); };
  const start = action("Start preview",async()=>{
    if (!media?.getUserMedia) throw new Error("Camera access requires HTTPS or localhost.");
    if (recorder) throw new Error("Finish saving the clip before changing cameras.");
    const choice = source.value;
    stopPreview();
    const stamp = request;
    const acquired = await media.getUserMedia({video:choice?{deviceId:{exact:choice}}:true,audio:false});
    if (leaving || request!==stamp) { acquired.getTracks().forEach(track=>track.stop()); return; }
    stream = acquired;
    video.srcObject = stream;
    try { await video.play(); }
    catch (error) { if (request===stamp) stopPreview(); throw error; }
    if (leaving || request!==stamp) return;
    acquired.getVideoTracks()[0]?.addEventListener("ended",()=>{
      if (stream===acquired) { stopPreview(); status.textContent = "Camera disconnected."; }
    },{once:true});
    status.textContent = "Live preview";
    const devices = await media.enumerateDevices().catch(()=>[]);
    source.replaceChildren(new Option("Default camera",""));
    devices.filter(d=>d.kind==="videoinput"&&d.deviceId).forEach((d,i)=>source.add(new Option(d.label||"Camera "+(i+1),d.deviceId)));
    source.value = stream?.getVideoTracks()[0]?.getSettings().deviceId || "";
  }, "");
  const record = action("Record clip",()=>{
    if (!stream || recorder) throw new Error("Start a preview or wait for the current clip to save.");
    if (!window.MediaRecorder) throw new Error("Recording is unavailable in this browser.");
    const mimeType = ["video/webm","video/mp4"].find(t=>MediaRecorder.isTypeSupported(t));
    if (!mimeType) throw new Error("This browser cannot record WebM or MP4.");
    const chunks = [];
    let size = 0;
    const label = stream.getVideoTracks()[0]?.label || "Camera recording";
    const clip = new MediaRecorder(stream,{mimeType,videoBitsPerSecond:1000000});
    recorder = clip;
    clip.ondataavailable = e => {
      size += e.data.size;
      if (size <= 25*1048576 && e.data.size) chunks.push(e.data);
      else if (clip.state==="recording") clip.stop();
    };
    clip.onstop = async () => {
      clearTimeout(timer);
      try {
        if (leaving) return;
        if (!chunks.length || size>25*1048576) throw new Error("The clip was empty or too large.");
        const data = new FormData();
        data.append("recording",new Blob(chunks,{type:mimeType}),mimeType==="video/mp4"?"clip.mp4":"clip.webm");
        data.append("label",label.slice(0,120));
        await api(consumer+"/recordings","POST",data);
        if (!leaving) notify("Clip saved to Recordings.");
      } catch (e) { if (!leaving) notify(e.message,true); }
      finally { recorder = undefined; }
    };
    clip.start(1000);
    timer = setTimeout(()=>{if(clip.state==="recording")clip.stop();},120000);
    status.textContent = "Recording · up to two minutes";
  });
  row.append(start,action("Stop preview",stopPreview),record,action("Stop and save",()=>{
    if (recorder?.state !== "recording") throw new Error("No recording in progress.");
    recorder.stop();
    status.textContent = "Saving clip…";
  }));
  box.append(row,video,status);
}
