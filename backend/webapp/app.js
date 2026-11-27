"use strict";
const $ = id => document.getElementById(id);
const content = $("content");
const consumer = "/consumer/dashboard";
const admin = "/admin/manage";
const workflow = "/device-workflow/devices";
let token = "", account, grants = [], consumerMode = false, support = false, current = "", revision = 0;
let release = () => {};
let installPrompt;

function el(tag, text, cls) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function notify(text, error = false) {
  const banner = $("notice");
  banner.hidden = !text;
  banner.textContent = text;
  banner.dataset.error = String(error);
}
function reset() {
  release();
  release = () => {};
  revision++;
  token = "";
  account = undefined;
  grants = [];
  support = false;
  consumerMode = false;
  current = "";
  content.replaceChildren();
  syncAuthNav();
  openPublic("home");
}

function syncAuthNav() {
  $("logout").hidden = !account;
  $("dashboard-link").hidden = !account;
  document.querySelectorAll("[data-guest]").forEach(link => { link.hidden = Boolean(account); });
}

function publicRoute(view) {
  history.replaceState(null, "", "#" + view);
  for (const link of $("public-nav").querySelectorAll("a")) {
    if (link.getAttribute("href") === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

async function openPublic(view) {
  release();
  release = () => {};
  current = "";
  const stamp = ++revision;
  $("workspace").hidden = true;
  $("landing").hidden = false;
  if (account && ["signin","signup"].includes(view)) view = "home";
  for (const panel of document.querySelectorAll("[data-public-panel]")) panel.hidden = panel.id !== view;
  publicRoute(view);

  if (view === "signup") {
    const select = $("register").elements.country;
    try { await fillCountries(select); }
    catch (error) { if (stamp === revision) notify(error.message, true); }
  }
  if (view !== "products") return;
  const panel = $("public-catalog");
  const results = el("div");
  const loading = el("p", "Loading products…");
  panel.replaceChildren(loading, results);
  try { await catalog(results); }
  catch (error) { if (stamp === revision) empty(results, error.message); }
  finally { loading.remove(); }
}

function openDashboard() {
  if (!account) return openPublic("signin");
  publicRoute("dashboard");
  $("landing").hidden = true;
  $("workspace").hidden = false;
  return navigate("overview");
}

document.querySelectorAll("[data-public], a[href='#signin']").forEach(link => {
  link.addEventListener("click", event => {
    event.preventDefault();
    notify("");
    openPublic(link.dataset.public || "signin");
  });
});
$("dashboard-link").addEventListener("click", event => {
  event.preventDefault();
  notify("");
  openDashboard();
});
$("year").textContent = new Date().getFullYear();

async function api(path, method = "GET", body, raw = false) {
  const session = token;
  const headers = session ? {Authorization: "Bearer " + session} : {};
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(path, {method, headers, body, cache: "no-store", redirect: "error"});
  if (response.ok && raw) return response;
  if (response.status === 204) return;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && session && token === session) reset();
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map(x => x.loc.at(-1) + ": " + x.msg).join(" · ")
      : "Request failed (HTTP " + response.status + ").");
  }
  return data;
}
function action(label, fn, cls = "quiet") {
  const button = el("button", label, cls);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    notify("");
    try { await fn(); } catch (error) { notify(error.message, true); }
    finally { button.disabled = false; }
  });
  return button;
}
function form(parent, title, save, fn) {
  const box = el("form", undefined, "card");
  box.append(el("h3", title));
  const grid = el("div", undefined, "field-grid");
  const button = el("button", save);
  box.append(grid, button);
  parent.append(box);
  box.addEventListener("submit", async event => {
    event.preventDefault();
    button.disabled = true;
    notify("");
    try { await fn(new FormData(box)); } catch (error) { notify(error.message, true); }
    finally { button.disabled = false; }
  });
  return grid;
}
let passwordFieldNumber = 0;
function addPasswordToggle(input) {
  const label = input.parentElement;
  const wrapper = el("div", undefined, "password-field");
  label.before(wrapper);
  wrapper.append(label);
  input.id ||= "zyravex-password-" + (++passwordFieldNumber);

  const button = el("button", undefined, "password-toggle");
  button.type = "button";
  button.setAttribute("aria-controls", input.id);

  const svgNS = "http://www.w3.org/2000/svg";
  const icon = document.createElementNS(svgNS, "svg");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("fill", "none");
  icon.setAttribute("stroke", "currentColor");
  icon.setAttribute("stroke-width", "1.7");
  icon.setAttribute("stroke-linecap", "round");
  icon.setAttribute("stroke-linejoin", "round");
  const eye = document.createElementNS(svgNS, "path");
  eye.setAttribute("d", "M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z");
  const slash = document.createElementNS(svgNS, "path");
  slash.setAttribute("d", "M4 4l16 16");
  icon.append(eye, slash);
  button.append(icon);
  wrapper.append(button);

  function setVisible(visible) {
    input.type = visible ? "text" : "password";
    const caption = (visible ? "Hide " : "Show ") + label.textContent.trim().toLowerCase();
    button.setAttribute("aria-label", caption);
    button.title = caption;
    slash.style.display = visible ? "" : "none";
  }
  setVisible(false);
  button.addEventListener("click", () => setVisible(input.type === "password"));
  input.form?.addEventListener("reset", () => setVisible(false));
  return setVisible;
}
const remaskSignIn = addPasswordToggle($("login").elements.password);
for (const name of ["password", "confirm_password"]) {
  addPasswordToggle($("register").elements[name]);
}

function field(parent, name, labelText, type = "text", value = "", required = true) {
  const label = el("label", labelText);
  const input = el("input");
  input.type = type;
  input.name = name;
  input.required = required;
  if (type !== "file") input.value = value ?? "";
  if (type === "file") input.accept = "image/png,image/jpeg";
  if (type === "number") input.min = "0";
  label.append(input);
  parent.append(label);
  return input;
}
function select(parent, name, labelText, pairs) {
  const label = el("label", labelText);
  const input = el("select");
  input.name = name;
  input.required = true;
  for (const [value, label] of pairs) input.add(new Option(label, value));
  label.append(input);
  parent.append(label);
  return input;
}
function card(parent, title, desc) {
  const box = el("article", undefined, "card");
  box.append(el("h3", title));
  if (desc) box.append(el("p", desc));
  parent.append(box);
  return box;
}
function empty(parent, text) { parent.append(el("p", text, "empty")); }
function description(parent, rows) {
  const list = el("dl");
  for (const [key, value] of rows) list.append(el("dt", key), el("dd", value ?? "—"));
  parent.append(list);
}
const allowed = grant => account?.role === "superadmin" || grants.includes(grant);
const sysAdmin = () => account?.role === "superadmin";
const date = v => v == null ? "—" : new Date(v * 1000).toLocaleString();
const bytes = v => v == null ? "—" : (v / 1048576).toFixed(1) + " MiB";
const obj = data => Object.fromEntries(data);
function stripEmptyFiles(data) {
  for (const key of new Set(data.keys())) {
    const values = data.getAll(key);
    if (values.some(item => item instanceof File && !item.name)) {
      data.delete(key);
      for (const value of values) if (!(value instanceof File) || value.name) data.append(key, value);
    }
  }
  return data;
}
async function save(path, method, body, message) {
  const view = current, stamp = revision;
  await api(path, method, body);
  if (token && current === view && stamp === revision) {
    await navigate(view);
    if (current === view && token) notify(message);
  }
}

const pages = {
  overview: ["Overview", overview],
  cameras: ["Live cameras", cameras],
  devices: ["My devices", ownedDevices],
  health: ["Device health", health],
  subscriptions: ["Subscriptions", subscriptions],
  recordings: ["Recordings", recordings],
  profile: ["My profile", profile],
  fleet: ["Device operations", fleet],
  server: ["Server health", server],
  users: ["Users & roles", users],
  support: ["Support", tickets],
  catalog: ["Product catalog", catalog],
};
function links() {
  const tabs = ["overview"];
  if (consumerMode) tabs.push("cameras","devices","health","subscriptions","recordings");
  tabs.push("profile");
  if (["device.register","device.test","catalog.edit","catalog.publish"].some(allowed)) tabs.push("fleet");
  if (sysAdmin()) tabs.push("health","server","users");
  if (consumerMode || support || sysAdmin()) tabs.push("support");
  return [...tabs,"catalog"];
}
async function navigate(view) {
  release();
  release = () => {};
  current = view;
  const stamp = ++revision;
  for (const button of $("navigation").querySelectorAll("button")) {
    if (button.dataset.view === view) button.setAttribute("aria-current","page");
    else button.removeAttribute("aria-current");
  }
  const page = el("div");
  page.append(el("h1", pages[view][0]));
  const loading = el("p", "Loading…");
  page.append(loading);
  content.replaceChildren(page);
  try { await pages[view][1](page); }
  catch (error) { if (stamp === revision) empty(page, error.message); }
  finally { loading.remove(); }
}
async function signIn(body) {
  await openSession((await api("/auth/login","POST",body)).access_token);
}

async function openSession(accessToken) {
  token = accessToken;
  account = await api("/auth/me");
  consumerMode = account.role === "consumer";
  grants = (await api("/device-workflow/capabilities")).permissions;
  support = (await api("/support/capabilities").catch(() => ({}))).can_handle_support;
  if (!account) throw new Error("Please sign in again.");
  $("identity").textContent = account.username || account.email || "Signed in";
  $("workspace-label").textContent = sysAdmin() ? "ADMIN DASHBOARD" : consumerMode ? "CONSUMER DASHBOARD" : "OPERATIONS DASHBOARD";
  $("navigation").replaceChildren(...links().map(view => {
    const button = action(pages[view][0], () => navigate(view));
    button.dataset.view = view;
    return button;
  }));
  syncAuthNav();
  await openDashboard();
}

$("login").addEventListener("submit", async event => {
  event.preventDefault();
  const button = $("login").querySelector("button");
  if (button.disabled) return;
  button.disabled = true;
  const body = obj(new FormData($("login")));
  $("login").elements.password.value = "";
  remaskSignIn(false);
  notify("");
  try { await signIn(body); }
  catch (error) { reset(); await openPublic("signin"); notify(error.message,true); }
  finally { button.disabled = false; }
});

let countryOptions;
async function fillCountries(select, internationalMobile = "") {
  if (!countryOptions) {
    const display = new Intl.DisplayNames(["en"], {type:"region"});
    countryOptions = (await api("/webapp/country-codes")).map(item => ({
      region: item.region, code: "+" + item.code, name: display.of(item.region) || item.region,
    })).sort((a,b)=>a.name.localeCompare(b.name));
  }
  const previous = select.value;
  select.replaceChildren(new Option("Select a country",""),
    ...countryOptions.map(country=>new Option(country.name+" ("+country.code+")", country.region)));
  const match = countryOptions.filter(country=>internationalMobile.startsWith(country.code))
    .sort((a,b)=>b.code.length-a.code.length)[0];
  select.value = match?.region || previous || "IN";
  return match ? internationalMobile.slice(match.code.length) : internationalMobile;
}
function prepareMobile(body) {
  const country = countryOptions?.find(option=>option.region===body.country);
  if (!country) throw new Error("Select a country and dialing code.");
  const local = body.mobile.trim().replace(/[ ()-]/g,"");
  if (!/^\d+$/.test(local)) throw new Error("Enter the mobile number without the country code.");
  body.mobile = local;
}

$("register").addEventListener("submit", async event => {
  event.preventDefault();
  const form = $("register");
  const button = form.querySelector("button");
  if (button.disabled) return;
  const body = obj(new FormData(form));
  if (body.password !== body.confirm_password) {
    notify("Passwords do not match.",true);
    return;
  }
  delete body.confirm_password;
  button.disabled = true;
  notify("");
  let created = false;
  try {
    prepareMobile(body);
    await api("/webapp/signup","POST",body);
    const defaultCountry = form.elements.country.value;
    created = true;
    form.reset();
    form.elements.country.value = defaultCountry || "IN";
    await signIn({identifier:body.email,password:body.password});
    notify("Account created. Welcome to Zyravex.");
  } catch (error) {
    if (created) {
      reset();
      await openPublic("signin");
      notify("Account created. Sign in to continue. " + error.message,true);
    } else notify(error.message,true);
  } finally { button.disabled = false; }
});

$("logout").addEventListener("click", async () => {
  const button = $("logout");
  button.disabled = true;
  try {
    if (token) await api("/auth/logout","POST");
    reset();
    notify("You signed out.");
  } catch (error) {
    reset();
    notify("Local session cleared. Server sign-out could not be confirmed.",true);
  } finally { button.disabled = false; }
});

async function overview(page) {
  const grid = el("div",undefined,"cards");
  page.append(grid);
  if (consumerMode) {
    const [devices, plans, clips] = await Promise.all([api(consumer+"/devices"),api(consumer+"/subscriptions"),api(consumer+"/recordings")]);
    for (const [name,count,view] of [["Paired devices",devices.length,"devices"],["Active subscriptions",plans.filter(x=>x.status==="Active").length,"subscriptions"],["Saved clips",clips.length,"recordings"]]) {
      const item = card(grid,name);
      item.append(el("div",count,"metric"),action("Open",()=>navigate(view)));
    }
    card(page,"Live cameras","Preview the camera connected to this browser.").append(action("Open live cameras",()=>navigate("cameras")));
  } else {
    const names = links().filter(view => view !== "overview");
    for (const view of names) {
      card(grid,pages[view][0]).append(action("Open",()=>navigate(view)));
    }
  }
}
async function ownedDevices(page) {
  const grid = form(page,"Pair a camera","Pair device",data=>save(consumer+"/devices","POST",obj(data),"Device paired."));
  field(grid,"serial_number","Serial number");
  field(grid,"pairing_code","Pairing code","password");
  const list = await api(consumer+"/devices");
  if (!list.length) empty(page,"No devices paired.");
  for (const d of list) card(page,d.name || d.model_code,"Serial " + d.serial_number);
}
async function profile(page) {
  const me = await api(consumerMode ? consumer+"/profile" : "/auth/me");
  description(card(page,"Account details"),[["Name",[me.first_name,me.last_name].filter(Boolean).join(" ") || "—"],["Username",me.username],["Email",me.email],["Mobile",me.mobile]]);
  if (!consumerMode) return;
  const details = el("details",undefined,"card");
  details.append(el("summary","Update details"));
  page.append(details);
  const parent = form(details,"Edit profile","Save changes",async values=>{
    const body = obj(values);
    prepareMobile(body);
    const updated = await api("/webapp/profile","PUT",body);
    account = {...account, username:updated.username, email:updated.email};
    $("identity").textContent = updated.username || updated.email;
    if (current === "profile") await navigate("profile");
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
async function subscriptions(page) {
  const rows = await api(consumer+"/subscriptions");
  if (!rows.length) empty(page,"No model subscriptions have been assigned.");
  for (const p of rows) {
    const box = card(page,p.model_name,p.period + " · " + p.status);
    description(box,[["Starts",date(p.starts_at)],["Ends",date(p.ends_at)]]);
  }
}
async function health(page) {
  page.append(action("Refresh report",()=>navigate("health")));
  const rows = await api(consumerMode ? consumer+"/device-health" : "/admin/monitoring/devices");
  if (!rows.length) empty(page,consumerMode ? "Pair a camera to see its health." : "No devices are registered.");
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
async function server(page) {
  page.append(action("Refresh report",()=>navigate("server")));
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
async function recordings(page) {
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
function cameras(page) {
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
  release = () => { leaving = true; clearTimeout(timer); stopPreview(); };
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
async function fleet(page) {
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
async function users(page) {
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
async function tickets(page) {
  if (consumerMode && !support) {
    const grid = form(page,"Open a ticket","Send ticket",data=>save("/support/tickets","POST",stripEmptyFiles(data),"Ticket submitted."));
    field(grid,"subject","Subject");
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
      if ((support || sysAdmin()) && data.review_status==="pending" && data.requester_id !== account.id) {
        detail.append(action("Approve",()=>save(path+"/review","POST",{decision:"approved"},"Ticket approved.")),action("Reject",()=>save(path+"/review","POST",{decision:"rejected"},"Ticket rejected.")));
      }
      if (data.review_status==="approved" && data.status!=="resolved") {
        const reply = form(detail,"Reply","Send reply",values=>save(path+"/messages","POST",obj(values),"Reply sent."));
        field(reply,"message","Message");
        if (support || sysAdmin()) detail.append(action("Resolve",()=>save(path+"/resolve","POST",undefined,"Ticket resolved.")));
      }
    }),detail);
  }
}
async function catalog(page) {
  const rows = await api("/catalog/products");
  if (!rows.length) empty(page,"No products published.");
  const grid = el("div",undefined,"cards");
  page.append(grid);
  for (const product of rows) {
    const box = card(grid,product.name,product.description);
    const urls = (product.gallery_image_ids||[]).map(id=>"/catalog/gallery-images/"+encodeURIComponent(id));
    if (!urls.length && product.images?.length) urls.push("/catalog/product-image?"+new URLSearchParams({model_code:product.model_code,kind:product.images[0]}));
    if (urls.length) {
      let selected = 0;
      const picture = el("img",undefined,"product");
      picture.src = urls[0];
      picture.alt = product.name;
      picture.loading="lazy";
      box.prepend(picture);
      if (urls.length>1) box.append(action("Next image",()=>{selected=(selected+1)%urls.length;picture.src=urls[selected];}));
    }
    description(box,[["Model",product.model_code],["Price (minor units)",product.price_minor]]);
  }
}
function downloadWindows() {
  const appUrl = new URL("./", window.location.href);
  if (!["http:", "https:"].includes(appUrl.protocol)) {
    notify("Open Zyravex through your FastAPI server first.", true);
    return;
  }

  const shortcut = new Blob(
    ["[InternetShortcut]\r\nURL=" + appUrl.href + "\r\n"],
    { type: "application/internet-shortcut" }
  );
  const url = URL.createObjectURL(shortcut);
  const link = el("a");
  link.href = url;
  link.download = "Zyravex.url";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  notify("Zyravex shortcut downloaded. Open it from Downloads or move it to your desktop.");
}
window.addEventListener("beforeinstallprompt",event=>{event.preventDefault();installPrompt=event;});
function showDownloads() {
  $("platform-help").textContent = "";
  $("install-dialog").showModal();
}

$("download").addEventListener("click", showDownloads);
$("install").addEventListener("click", showDownloads);
const platformHelp = {
  android: "On Android, open this site in Chrome and choose Install app or Add to Home screen.",
  ios: "On iPhone or iPad, open this site in Safari and choose Share → Add to Home Screen.",
  mac: "On Mac, open this site in Safari and choose File → Add to Dock, or use the browser’s install control.",
};
for (const button of $("install-dialog").querySelectorAll("[data-platform]")) {
  button.addEventListener("click", async () => {
    const platform = button.dataset.platform;
    if (platform === "windows") {
      downloadWindows();
      $("platform-help").textContent = "Open Zyravex.url from Downloads.";
      return;
    }
    const agent = navigator.userAgent;
    const matching = platform === "android" && /Android/i.test(agent)
      || platform === "mac" && /Macintosh/i.test(agent) && navigator.maxTouchPoints < 2;
    if (matching && installPrompt) {
      const prompt = installPrompt;
      installPrompt = undefined;
      try { await prompt.prompt(); }
      catch { $("platform-help").textContent = platformHelp[platform]; }
    } else {
      $("platform-help").textContent = platformHelp[platform];
    }
  });
}

const initialView = window.location.hash.slice(1);
openPublic(["products","signup","signin"].includes(initialView) ? initialView : "home");
window.addEventListener("pagehide",()=>release());
if ("serviceWorker" in navigator) navigator.serviceWorker.register("./sw.js").catch(()=>{});


function renderSocialProviders(providers) {
  const enabled = new Set(providers);
  for (const button of document.querySelectorAll("[data-provider]")) {
    const provider = button.dataset.provider;
    button.disabled = !enabled.has(provider);
    if (button.disabled) {
      button.textContent += " · Unavailable";
    } else {
      button.addEventListener("click", () => {
        window.location.assign("/webapp/social/" + provider + "/start");
      });
    }
  }
  for (const status of document.querySelectorAll("[data-social-status]")) {
    status.hidden = enabled.size === 3;
    status.textContent = enabled.size
      ? "Some providers still need setup."
      : "Social sign-in is awaiting setup. You can continue with your Zyravex account details.";
  }
}
api("/webapp/social/providers").then(({providers}) => renderSocialProviders(providers))
  .catch(() => renderSocialProviders([]));

const socialResult = new URLSearchParams(window.location.search).get("social");
if (socialResult) {
  history.replaceState(null, "", window.location.pathname + window.location.hash);
  if (socialResult === "complete") {
    api("/webapp/social/redeem","POST").then(result => openSession(result.access_token))
      .catch(error => { reset(); openPublic("signin"); notify(error.message,true); });
  } else notify("Sign-in could not be completed. If you already have an account, use your existing sign-in method.",true);
}
