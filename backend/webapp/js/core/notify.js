// Toast banner at the top of the page. notify("Saved.") or notify("Failed", true).
let timer;
export function notify(text, error = false) {
  const banner = document.getElementById("notice");
  clearTimeout(timer);
  banner.hidden = !text;
  banner.textContent = text;
  banner.dataset.error = String(error);
  if (text && !error) timer = setTimeout(() => { banner.hidden = true; }, 7000);
}
