import { notify } from "./notify.js";

// Small helpers for building DOM safely (textContent, never innerHTML with user data).
export function el(tag, text, cls) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (cls) item.className = cls;
  return item;
}

// Create elements from a trusted, static HTML string (never pass user data).
export function html(markup) {
  const t = document.createElement("template");
  t.innerHTML = markup.trim();
  return t.content;
}

export function action(label, fn, cls = "quiet") {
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

export function form(parent, title, save, fn) {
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

export function field(parent, name, labelText, type = "text", value = "", required = true) {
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

export function select(parent, name, labelText, pairs) {
  const label = el("label", labelText);
  const input = el("select");
  input.name = name;
  input.required = true;
  for (const [value, text] of pairs) input.add(new Option(text, value));
  label.append(input);
  parent.append(label);
  return input;
}

export function card(parent, title, desc) {
  const box = el("article", undefined, "card");
  box.append(el("h3", title));
  if (desc) box.append(el("p", desc));
  parent.append(box);
  return box;
}

export function empty(parent, text) { parent.append(el("p", text, "empty")); }

export function description(parent, rows) {
  const list = el("dl");
  for (const [key, value] of rows) list.append(el("dt", key), el("dd", value ?? "—"));
  parent.append(list);
}

export const obj = data => Object.fromEntries(data);

export function stripEmptyFiles(data) {
  for (const key of new Set(data.keys())) {
    const values = data.getAll(key);
    if (values.some(item => item instanceof File && !item.name)) {
      data.delete(key);
      for (const value of values) if (!(value instanceof File) || value.name) data.append(key, value);
    }
  }
  return data;
}

// A labelled multi-line text box. Returns the <textarea>.
export function textarea(parent, name, labelText, value = "", rows = 3, required = false) {
  const label = el("label", labelText);
  const input = el("textarea");
  input.name = name;
  input.rows = rows;
  input.required = required;
  input.value = value ?? "";
  label.append(input);
  parent.append(label);
  return input;
}

// A labelled checkbox. Read it from FormData with `data.get(name) !== null`.
export function checkbox(parent, name, labelText, checked = false) {
  const label = el("label", undefined, "check");
  const input = el("input");
  input.type = "checkbox";
  input.name = name;
  input.checked = checked;
  label.append(input, document.createTextNode(" " + labelText));
  parent.append(label);
  return input;
}

// Segmented switch between sections of a page. items: [[key, label], ...]
export function segmented(parent, items, active, onPick) {
  const bar = el("div", undefined, "segmented");
  bar.setAttribute("role", "tablist");
  for (const [key, text] of items) {
    const button = el("button", text, "quiet");
    button.type = "button";
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(key === active));
    button.addEventListener("click", () => onPick(key));
    bar.append(button);
  }
  parent.append(bar);
  return bar;
}
