// Admin ▸ Database: a clean, read-only view of the whole SQLite database.
// Pick a table, search it, sort it, page through it, open any row to read every field, and jump
// along foreign keys. Secret columns (password hashes, token hashes) are never sent by the server.
import { el, html, action, segmented } from "../../../js/core/dom.js";
import { api } from "../../../js/core/api.js";
import { date } from "../../../js/core/format.js";
import { notify } from "../../../js/core/notify.js";
import { loadCss } from "../../../js/core/router.js";

const styles = new URL("./database.css", import.meta.url).href;
const PATH = "/admin/database";
const enc = encodeURIComponent;

// Remembered between visits to the tab.
let current = "", tab = "data", q = "", sort = "", dir = "asc", offset = 0, limit = 50, filter = null, hideEmpty = false;

const bytes = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB";
const timeColumn = /(_at|_time|_seen|created|updated|login|expires|starts|ends)$|^(created|updated)/i;
const plural = (n, word) => n.toLocaleString() + " " + word + (n === 1 ? "" : "s");

// One database value as a DOM node. `full` shows long text in full (used in the row popup).
function valueNode(value, column, full = false) {
  if (value === null) return el("span", "NULL", "db-null");
  if (typeof value === "object" && value.hidden) return el("span", "hidden", "db-secret");
  if (typeof value === "object" && "blob" in value) return el("span", "binary · " + bytes(value.blob), "db-blob");
  if (typeof value === "number" && timeColumn.test(column) && value > 1e9 && value < 4e9) {
    const node = el("span", date(value));
    node.title = String(value);
    return node;
  }
  if (typeof value === "number") return el("span", String(value), "db-num");
  const text = String(value);
  if (full && /^[[{]/.test(text.trim())) {
    try { return el("pre", JSON.stringify(JSON.parse(text), null, 2), "db-json"); } catch { /* plain text */ }
  }
  return el(full ? "div" : "span", text, full ? "db-long" : "");
}

export async function database(page) {
  loadCss(styles);
  const info = await api(PATH);
  const root = el("div", undefined, "db");
  const side = el("div", undefined, "db-side"); // not <aside>: that tag is the dashboard sidebar
  const main = el("section", undefined, "db-main");
  root.append(side, main);
  page.append(root);

  /* ---------- sidebar ---------- */
  const facts = html(`
    <div class="card db-info"><h3></h3><dl></dl></div>`).firstElementChild;
  facts.querySelector("h3").textContent = info.file;
  const dl = facts.querySelector("dl");
  for (const [k, v] of [["Size", bytes(info.size_bytes)], ["Tables", String(info.tables.length)], ["Rows", info.total_rows.toLocaleString()],
    ["SQLite", info.sqlite_version], ["Journal", info.journal_mode]]) dl.append(el("dt", k), el("dd", v));

  const find = el("input");
  find.type = "search";
  find.placeholder = "Find a table";
  find.setAttribute("aria-label", "Find a table");
  const toggle = el("label", undefined, "check");
  const hide = el("input");
  hide.type = "checkbox";
  hide.checked = hideEmpty;
  toggle.append(hide, document.createTextNode(" Hide empty tables"));
  const list = el("ul", undefined, "db-tables");
  side.append(facts, find, toggle, list);

  const visibleTables = () => info.tables.filter(t => (!hideEmpty || t.rows > 0) && t.name.includes(find.value.trim().toLowerCase()));
  function paintList() {
    list.replaceChildren(...visibleTables().map(t => {
      const item = el("li");
      const button = el("button", undefined, "db-table" + (t.name === current ? " active" : ""));
      button.type = "button";
      button.append(el("span", t.name, "db-table-name"), el("span", t.rows.toLocaleString(), t.rows ? "db-count" : "db-count zero"));
      button.addEventListener("click", () => openTable(t.name));
      item.append(button);
      return item;
    }));
    if (!list.children.length) list.append(el("li", "No tables match.", "meta-text"));
  }
  find.addEventListener("input", paintList);
  hide.addEventListener("change", () => { hideEmpty = hide.checked; paintList(); if (!current) overview(); });

  /* ---------- overview: every table as a card ---------- */
  function overview() {
    main.replaceChildren(el("h2", "All tables", "db-title"), el("p", `${plural(info.tables.length, "table")} · ${plural(info.total_rows, "row")}. Choose one to read it.`, "meta-text"));
    const grid = el("div", undefined, "db-cards");
    for (const t of visibleTables()) {
      const card = el("button", undefined, "db-card");
      card.type = "button";
      card.append(el("strong", t.name), el("span", plural(t.rows, "row"), t.rows ? "" : "db-dim"), el("small", plural(t.columns, "column") + (t.kind === "view" ? " · view" : "")));
      card.addEventListener("click", () => openTable(t.name));
      grid.append(card);
    }
    main.append(grid);
  }

  async function openTable(name, flt = null) {
    current = name; filter = flt; q = ""; sort = ""; dir = "asc"; offset = 0; tab = "data";
    paintList();
    await tableView();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ---------- a single table ---------- */
  async function tableView() {
    main.replaceChildren(el("p", "Loading table…", "loading"));
    const meta = await api(`${PATH}/tables/${enc(current)}`);

    const head = el("div", undefined, "db-head");
    const title = el("div");
    title.append(el("h2", meta.name, "db-title"), el("p", `${plural(meta.rows, "row")} · ${plural(meta.columns.length, "column")}${meta.kind === "view" ? " · view" : ""}`, "meta-text"));
    const tools = el("div", undefined, "row");
    tools.append(
      action("← All tables", () => { current = ""; filter = null; paintList(); overview(); }, "quiet sm"),
      action("Download CSV", async () => {
        const response = await api(`${PATH}/tables/${enc(current)}/export`, "GET", undefined, true);
        const link = el("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = current + ".csv";
        document.body.append(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        notify("Downloaded " + current + ".csv (secret columns are left out).");
      }, "quiet sm"),
    );
    head.append(title, tools);
    const body = el("div");
    main.replaceChildren(head);
    segmented(main, [["data", "Data"], ["structure", "Structure"]], tab, key => { tab = key; paintTab(); }).classList.add("db-tabs");
    main.append(body);

    function paintTab() {
      main.querySelectorAll(".db-tabs button").forEach(b => b.setAttribute("aria-selected", String(b.textContent === (tab === "data" ? "Data" : "Structure"))));
      body.replaceChildren();
      if (tab === "data") dataPanel(body, meta); else structurePanel(body, meta);
    }
    paintTab();
  }

  /* ---------- data tab ---------- */
  function dataPanel(body, meta) {
    const bar = html(`
      <form class="search-bar" role="search">
        <input type="search" name="q" placeholder="Search every column of this table" aria-label="Search this table" autocomplete="off">
        <button type="submit">Search</button>
        <button type="button" class="quiet" data-clear hidden>Clear</button>
      </form>`).firstElementChild;
    bar.elements.q.value = q;
    const chips = el("div", undefined, "db-chips");
    const area = el("div", undefined, "db-area");
    body.append(bar, chips, area);

    const sizeSelect = el("select");
    sizeSelect.setAttribute("aria-label", "Rows per page");
    [25, 50, 100, 200].forEach(n => sizeSelect.add(new Option(n + " per page", n)));
    sizeSelect.value = String(limit);

    let ticket = 0;
    async function load() {
      const mine = ++ticket;
      const params = new URLSearchParams({ limit, offset });
      if (q.trim()) params.set("q", q.trim());
      if (sort) { params.set("sort", sort); params.set("direction", dir); }
      if (filter) { params.set("filter_col", filter.col); params.set("filter_val", filter.val); }
      chips.replaceChildren();
      if (filter) {
        const chip = el("button", `${filter.col} = ${filter.val}  ✕`, "db-chip");
        chip.type = "button";
        chip.title = "Remove this filter";
        chip.addEventListener("click", () => { filter = null; offset = 0; load(); });
        chips.append(chip);
      }
      bar.querySelector("[data-clear]").hidden = !q.trim();
      area.replaceChildren(el("p", "Loading rows…", "loading"));
      let result;
      try { result = await api(`${PATH}/tables/${enc(current)}/rows?${params}`); }
      catch (error) { if (mine === ticket) area.replaceChildren(el("p", error.message, "empty")); return; }
      if (mine !== ticket) return;
      area.replaceChildren(grid(result, meta), pager(result));
    }

    function grid(result, meta) {
      if (!result.rows.length) return el("p", q.trim() || filter ? "No rows match." : "This table is empty.", "empty");
      const wrap = el("div", undefined, "db-grid-wrap");
      const table = el("table", undefined, "db-grid");
      const headRow = el("tr");
      result.columns.forEach(name => {
        const info = meta.columns.find(c => c.name === name);
        const th = el("th");
        th.scope = "col";
        const button = el("button", undefined, "db-sort");
        button.type = "button";
        button.disabled = info?.secret;
        button.append(el("span", name), el("small", (info?.primary_key ? "🔑 " : "") + (info?.type || "")), el("i", sort === name ? (dir === "asc" ? "▲" : "▼") : ""));
        button.addEventListener("click", () => { dir = sort === name && dir === "asc" ? "desc" : "asc"; sort = name; offset = 0; load(); });
        th.append(button);
        headRow.append(th);
      });
      const thead = el("thead");
      thead.append(headRow);
      table.append(thead);
      const tbody = el("tbody");
      result.rows.forEach(row => {
        const tr = el("tr");
        tr.tabIndex = 0;
        tr.title = "Open this row";
        row.forEach((value, i) => { const td = el("td"); td.append(valueNode(value, result.columns[i])); tr.append(td); });
        const open = () => showRecord(result.columns, row, meta);
        tr.addEventListener("click", open);
        tr.addEventListener("keydown", e => { if (e.key === "Enter") open(); });
        tbody.append(tr);
      });
      table.append(tbody);
      wrap.append(table);
      return wrap;
    }

    function pager(result) {
      const box = el("div", undefined, "pager");
      const from = result.total ? offset + 1 : 0, to = offset + result.rows.length;
      const prev = el("button", "← Previous", "quiet sm");
      prev.type = "button"; prev.disabled = offset === 0;
      prev.addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
      const next = el("button", "Next →", "quiet sm");
      next.type = "button"; next.disabled = to >= result.total;
      next.addEventListener("click", () => { offset += limit; load(); });
      box.append(prev, el("span", `${from.toLocaleString()}–${to.toLocaleString()} of ${result.total.toLocaleString()}` + (q.trim() || filter ? " matching" : ""), "count"), next, sizeSelect);
      return box;
    }

    sizeSelect.addEventListener("change", () => { limit = Number(sizeSelect.value); offset = 0; load(); });
    bar.addEventListener("submit", e => { e.preventDefault(); q = bar.elements.q.value; offset = 0; load(); });
    bar.querySelector("[data-clear]").addEventListener("click", () => { q = ""; bar.elements.q.value = ""; offset = 0; load(); });
    load();
  }

  /* ---------- a single row, every field readable ---------- */
  function showRecord(columns, row, meta) {
    const dialog = el("dialog", undefined, "db-record");
    dialog.append(el("h2", current + " · row"));
    const list = el("dl", undefined, "db-fields");
    columns.forEach((name, i) => {
      const info = meta.columns.find(c => c.name === name);
      const fk = meta.foreign_keys.find(f => f.from === name);
      list.append(el("dt", name + (info?.type ? "  ·  " + info.type.toLowerCase() : "") + (info?.primary_key ? "  ·  primary key" : "")));
      const dd = el("dd");
      dd.append(valueNode(row[i], name, true));
      if (fk && row[i] !== null && typeof row[i] !== "object") {
        const jump = el("button", `Open in ${fk.table} →`, "quiet sm");
        jump.type = "button";
        jump.addEventListener("click", () => { dialog.close(); openTable(fk.table, { col: fk.to, val: String(row[i]) }); });
        dd.append(jump);
      }
      list.append(dd);
    });
    const close = el("button", "Close");
    close.type = "button";
    close.addEventListener("click", () => dialog.close());
    dialog.append(list, close);
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
  }

  /* ---------- structure tab ---------- */
  function structurePanel(body, meta) {
    const cols = html(`<div class="table-wrap"><table><thead><tr><th>Column</th><th>Type</th><th>Key</th><th>Required</th><th>Default</th></tr></thead><tbody></tbody></table></div>`).firstElementChild;
    const tbody = cols.querySelector("tbody");
    for (const c of meta.columns) {
      const tr = el("tr");
      tr.append(el("td", c.name + (c.secret ? "  🔒" : "")), el("td", c.type || "—"), el("td", c.primary_key ? "Primary key" : "—"), el("td", c.not_null ? "Yes" : "No"), el("td", c.default ?? "—"));
      tbody.append(tr);
    }
    body.append(el("h3", "Columns", "db-sub"), cols);

    if (meta.foreign_keys.length) {
      body.append(el("h3", "Points to", "db-sub"));
      const row = el("div", undefined, "db-links");
      meta.foreign_keys.forEach(f => {
        const b = el("button", `${f.from} → ${f.table}.${f.to}`, "quiet sm");
        b.type = "button";
        b.addEventListener("click", () => openTable(f.table));
        row.append(b);
      });
      body.append(row);
    }
    if (meta.referenced_by.length) {
      body.append(el("h3", "Used by", "db-sub"));
      const row = el("div", undefined, "db-links");
      meta.referenced_by.forEach(f => {
        const b = el("button", `${f.table}.${f.from}`, "quiet sm");
        b.type = "button";
        b.addEventListener("click", () => openTable(f.table));
        row.append(b);
      });
      body.append(row);
    }
    if (meta.indexes.length) {
      body.append(el("h3", "Indexes", "db-sub"));
      const ul = el("ul", undefined, "plain-list");
      meta.indexes.forEach(i => ul.append(el("li", `${i.name}  (${i.columns.join(", ")})${i.unique ? "  · unique" : ""}`)));
      body.append(ul);
    }
    body.append(el("h3", "How it was created", "db-sub"), el("pre", meta.create_sql || "", "db-sql"));
  }

  paintList();
  if (current && info.tables.some(t => t.name === current)) await tableView(); else { current = ""; overview(); }
}
