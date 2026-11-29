import { el } from "../core/dom.js";
import { notify } from "../core/notify.js";
import { markInstalled, takePrompt, hasPrompt } from "../services/install-state.js";

const help = {
  android: "On Android, open this site in Chrome and choose Install app or Add to Home screen.",
  ios: "On iPhone or iPad, open this site in Safari and choose Share → Add to Home Screen.",
  mac: "On Mac, open this site in Safari and choose File → Add to Dock, or use the browser’s install control.",
};
let dialog, status;

function downloadWindows() {
  const appUrl = new URL("./", window.location.href);
  if (!["http:", "https:"].includes(appUrl.protocol)) {
    notify("Open Zyravex through your FastAPI server first.", true);
    return false;
  }
  const blob = new Blob(["[InternetShortcut]\r\nURL=" + appUrl.href + "\r\n"], { type: "application/internet-shortcut" });
  const url = URL.createObjectURL(blob);
  const link = el("a");
  link.href = url;
  link.download = "Zyravex.url";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return true;
}

async function choose(platform) {
  if (platform === "windows") {
    if (downloadWindows()) {
      status.textContent = "Downloaded. Open Zyravex.url from your Downloads folder.";
      markInstalled(true);
    }
    return;
  }
  const agent = navigator.userAgent;
  const matches = platform === "android" && /Android/i.test(agent)
    || platform === "mac" && /Macintosh/i.test(agent) && navigator.maxTouchPoints < 2;
  if (matches && hasPrompt()) {
    const prompt = takePrompt();
    try {
      await prompt.prompt();
      const { outcome } = await prompt.userChoice;
      if (outcome === "accepted") { markInstalled(true); dialog.close(); }
    } catch { status.textContent = help[platform]; }
  } else status.textContent = help[platform];
}

function build() {
  dialog = el("dialog", undefined, "install-dialog");
  dialog.id = "install-dialog";
  const platforms = el("div", undefined, "platforms");
  for (const [id, label, cls] of [["windows", "Download for Windows", ""], ["android", "Install on Android", "quiet"], ["ios", "Install on iOS", "quiet"], ["mac", "Install on Mac", "quiet"]]) {
    const button = el("button", label, cls);
    button.type = "button";
    button.addEventListener("click", () => choose(id));
    platforms.append(button);
  }
  status = el("p", undefined, "platform-help");
  status.setAttribute("role", "status");
  const already = el("button", "I’ve already installed it", "quiet");
  already.type = "button";
  already.addEventListener("click", () => { markInstalled(true); dialog.close(); notify("Got it. We’ll hide the download buttons on this device."); });
  const close = el("button", "Close");
  close.type = "button";
  close.addEventListener("click", () => dialog.close());
  const row = el("div", undefined, "row");
  row.append(close, already);
  dialog.append(el("h2", "Get the Zyravex app"), el("p", "Install it for one-tap access, full-screen viewing and offline start-up."), platforms, status, row);
  document.body.append(dialog);
}

export function openInstallDialog() {
  if (!dialog) build();
  status.textContent = "";
  dialog.showModal();
}
