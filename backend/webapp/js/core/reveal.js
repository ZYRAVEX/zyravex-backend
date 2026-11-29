// Scroll-reveal: add data-reveal to any element. Children of [data-reveal-group]
// get a small stagger. Respects prefers-reduced-motion (CSS shows them instantly).
let observer;
export function reveal(root = document) {
  const targets = root.querySelectorAll("[data-reveal]");
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    targets.forEach(t => t.classList.add("is-in"));
    return;
  }
  observer ||= new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("is-in");
      observer.unobserve(entry.target);
    }
  }, { threshold: 0.15, rootMargin: "0px 0px -6% 0px" });
  root.querySelectorAll("[data-reveal-group]").forEach(group => {
    [...group.children].forEach((child, i) => { child.dataset.reveal = ""; child.style.setProperty("--i", i); });
  });
  root.querySelectorAll("[data-reveal]").forEach(t => observer.observe(t));
}
