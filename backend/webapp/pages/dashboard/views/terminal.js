// Admin ▸ Server terminal: watch the backend's log live, like a terminal.
// New lines arrive every second or so. Filter by level or text, pause, follow or scroll back,
// copy or download what you see. It is read-only: nothing here can run a command.
import { el, html, action } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { state } from "../../../js/core/state.js";
import { notify } from "../../../js/core/notify.js";
import { loadCss } from "../../../js/core/router.js";

const styles = new URL("./terminal.css", import.meta.url).href;
const POLL_MS = 1200;
const MAX_LINES = 2000;

const clock = t => {
  const d = new Date(t * 1000), p = (n, w = 2) => String(n).padStart(w, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}.${p(d.getMilliseconds(), 3)}`;
};
const uptime = s => s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m " + (s % 60) + "s" : Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m";

export async function terminal(page) {
  loadCss(styles);

  const wrap = html(`
    <div class="term-wrap">
      <div class="term-controls">
        <span class="term-status"><i class="live-dot"></i><span data-status>Connecting…</span></span>
        <select data-level aria-label="Minimum level">
          <option value="">All levels</option><option value="info">Info and above</option>
          <option value="warning">Warnings and errors</option><option value="error">Errors only</option>
        </select>
        <input type="search" data-filter placeholder="Filter lines…" aria-label="Filter lines" autocomplete="off">
        <label class="check"><input type="checkbox" data-static checked> Hide static files</label>
        <label class="check"><input type="checkbox" data-follow checked> Follow</label>
        <label class="check"><input type="checkbox" data-wrap> Wrap</label>
      </div>
      <div class="term">
        <div class="term-title"><span class="dots"><i></i><i></i><i></i></span><span data-title>zyravex-backend</span></div>
        <div class="term-body" tabindex="0" role="log" aria-live="off" aria-label="Backend log"></div>
        <div class="term-foot"><span data-count>0 lines</span><span>Only the most recent lines are kept. Secrets in URLs are hidden.</span></div>
      </div>
    </div>`).firstElementChild;
  const $ = selector => wrap.querySelector(selector);
  const body = $(".term-body");
  const followBox = $("[data-follow]");
  const row = el("div", undefined, "row term-actions");
  const pause = action("Pause", () => { paused = !paused; pause.textContent = paused ? "Resume" : "Pause"; status(); }, "quiet sm");
  row.append(pause,
    action("Clear screen", () => { body.replaceChildren(); kept.length = 0; count(); }, "quiet sm"),
    action("Copy", async () => { await navigator.clipboard.writeText(kept.map(plain).join("\n")); notify("Copied " + kept.length + " lines."); }, "quiet sm"),
    action("Download .log", () => {
      const link = el("a");
      link.href = URL.createObjectURL(new Blob([kept.map(plain).join("\n") + "\n"], { type: "text/plain" }));
      link.download = "zyravex-backend-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".log";
      document.body.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }, "quiet sm"));
  $(".term-controls").append(row);
  page.append(wrap);

  const kept = [];        // lines currently on screen (for copy / download)
  let last = 0;           // newest sequence number we have
  let paused = false, busy = false, process = null, uptimeSeconds = 0, online = true;
  const plain = e => `${clock(e.time)} ${e.level.padEnd(8)} ${e.source}  ${e.message}`;
  const count = () => { $("[data-count]").textContent = kept.length.toLocaleString() + (kept.length === 1 ? " line" : " lines"); };
  const status = () => {
    $("[data-status]").textContent = !online ? "Reconnecting…" : paused ? "Paused" : "Live";
    wrap.dataset.state = !online ? "down" : paused ? "paused" : "live";
    if (process) $("[data-title]").textContent = `zyravex-backend · pid ${process.pid} · Python ${process.python} · up ${uptime(uptimeSeconds)}`;
  };

  function lineNode(entry) {
    const line = el("div", undefined, "tl lv-" + entry.level);
    const message = el("span", entry.message, "msg");
    const code = entry.source === "uvicorn.access" && /" (\d{3})\b/.exec(entry.message);
    if (code) message.classList.add("st-" + code[1][0]);
    line.append(el("span", clock(entry.time), "t"), el("span", entry.level, "lv"), el("span", entry.source, "src"), message);
    return line;
  }

  function add(entries) {
    if (!entries.length) return;
    const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 40;
    const fragment = document.createDocumentFragment();
    for (const entry of entries) { kept.push(entry); fragment.append(lineNode(entry)); }
    body.append(fragment);
    while (kept.length > MAX_LINES) { kept.shift(); body.firstChild.remove(); }
    count();
    if (followBox.checked || nearBottom) body.scrollTop = body.scrollHeight;
  }

  async function poll(reset = false) {
    if (busy || (paused && !reset)) return;
    busy = true;
    try {
      const params = new URLSearchParams({ limit: reset ? 300 : 500, after: reset ? 0 : last });
      if ($("[data-level]").value) params.set("level", $("[data-level]").value);
      if ($("[data-filter]").value.trim()) params.set("q", $("[data-filter]").value.trim());
      if ($("[data-static]").checked) params.set("hide_static", "true");
      const result = await api("/admin/logs?" + params);
      online = true;
      process = result.process;
      uptimeSeconds = result.uptime_seconds;
      if (result.last_seq < last) { body.replaceChildren(); kept.length = 0; }   // the server restarted
      if (reset) { body.replaceChildren(); kept.length = 0; }
      last = result.last_seq;
      add(result.entries);
      if (reset && !result.entries.length) body.append(el("p", "Nothing logged yet. Activity will appear here as it happens.", "term-empty"));
      else body.querySelector(".term-empty")?.remove();
    } catch (error) {
      if (error.kind === "maintenance") return;
      online = false;
    } finally { busy = false; status(); }
  }

  // Scrolling up pauses following; scrolling back to the bottom resumes it.
  body.addEventListener("scroll", () => {
    followBox.checked = body.scrollHeight - body.scrollTop - body.clientHeight < 40;
  });
  followBox.addEventListener("change", () => { if (followBox.checked) body.scrollTop = body.scrollHeight; });
  $("[data-wrap]").addEventListener("change", e => wrap.classList.toggle("wrap", e.target.checked));
  $("[data-level]").addEventListener("change", () => poll(true));
  $("[data-static]").addEventListener("change", () => poll(true));
  let timer;
  $("[data-filter]").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => poll(true), 300); });

  await poll(true);
  const interval = setInterval(() => poll(false), POLL_MS);
  state.release = () => clearInterval(interval); // stop when the admin leaves this tab
}
