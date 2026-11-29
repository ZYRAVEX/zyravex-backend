// EDIT PLANS HERE. Prices are in minor units (29900 = ₹299.00); currency is set in js/config.js.
// The numbers and limits below are placeholders: set them to what you actually offer.
export const plans = [
  {
    id: "free", name: "Free", tagline: "Try Zyravex with a single camera.",
    monthly: 0, annual: 0, cta: "Start free",
    highlights: ["1 camera", "Live view in browser and app", "Record short clips", "Basic device health"],
  },
  {
    id: "plus", name: "Plus", tagline: "For homes and small shops.",
    monthly: 29900, annual: 287000, cta: "Choose Plus", popular: true,
    highlights: ["Up to 4 cameras", "AI person and vehicle alerts", "50 saved clips", "Full device health reports"],
  },
  {
    id: "pro", name: "Pro", tagline: "For busy sites with more to watch.",
    monthly: 79900, annual: 767000, cta: "Choose Pro",
    highlights: ["Up to 16 cameras", "Package and loitering detection", "500 saved clips", "Priority support tickets"],
  },
  {
    id: "business", name: "Business", tagline: "For teams, offices and warehouses.",
    monthly: null, annual: null, cta: "Talk to us",
    highlights: ["Unlimited cameras", "Team access and roles", "Fleet-wide health view", "A dedicated contact"],
  },
];

// Comparison table rows: one value per plan, in the same order as `plans`.
// true/false render as a tick/dash; strings render as text.
export const comparison = [
  ["Cameras", ["1", "Up to 4", "Up to 16", "Unlimited"]],
  ["Live view in browser and app", [true, true, true, true]],
  ["Saved clips", ["Up to 5", "Up to 50", "Up to 500", "Unlimited"]],
  ["AI person and vehicle alerts", [false, true, true, true]],
  ["Package and loitering detection", [false, false, true, true]],
  ["Device health", ["Basic", "Full", "Full", "Full + fleet view"]],
  ["Team access and roles", [false, false, false, true]],
  ["Support", ["Tickets", "Tickets", "Priority tickets", "Dedicated contact"]],
];

export const faqs = [
  ["Can I really start for free?", "Yes. The Free plan needs no payment details and includes one camera with live view and short clips."],
  ["How does annual billing work?", "Annual plans are billed once a year at a lower effective monthly price. The saving is shown on each plan."],
  ["How do I pay?", "Online checkout is being switched on. Until then, choose a plan and open a support ticket from your dashboard. Our team activates it on your account."],
  ["Can I change plans later?", "Yes. Move up or down at any time by opening a support ticket. Changes apply from your next billing period."],
  ["What does Business include?", "Business is priced around your site. Tell us how many cameras and teammates you have and we’ll put a plan together."],
];
