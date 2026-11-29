import { el } from "../core/dom.js";

let counter = 0;
// Wraps a password <input> (inside its <label>) with a show/hide eye button.
// Returns setVisible(bool) so callers can re-mask after submit.
export function addPasswordToggle(input) {
  const label = input.parentElement;
  const wrapper = el("div", undefined, "password-field");
  label.before(wrapper);
  wrapper.append(label);
  input.id ||= "zyravex-password-" + (++counter);

  const button = el("button", undefined, "password-toggle");
  button.type = "button";
  button.setAttribute("aria-controls", input.id);

  const ns = "http://www.w3.org/2000/svg";
  const icon = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", "aria-hidden": "true", fill: "none", stroke: "currentColor", "stroke-width": "1.7", "stroke-linecap": "round", "stroke-linejoin": "round" })) icon.setAttribute(k, v);
  const eye = document.createElementNS(ns, "path");
  eye.setAttribute("d", "M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z");
  const slash = document.createElementNS(ns, "path");
  slash.setAttribute("d", "M4 4l16 16");
  icon.append(eye, slash);
  button.append(icon);
  wrapper.append(button);

  function setVisible(visible) {
    input.type = visible ? "text" : "password";
    const caption = (visible ? "Hide " : "Show ") + label.firstChild.textContent.trim().toLowerCase();
    button.setAttribute("aria-label", caption);
    button.title = caption;
    slash.style.display = visible ? "" : "none";
  }
  setVisible(false);
  button.addEventListener("click", () => setVisible(input.type === "password"));
  input.form?.addEventListener("reset", () => setVisible(false));
  return setVisible;
}
