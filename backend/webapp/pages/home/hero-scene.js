import { icon } from "../../js/core/icons.js";

// The hero "camera feed": an illustrated night street with AI detection boxes.
// Animations live in home.css (.det-*, .scan, .alert-toast).
const windows = [[34, 76], [58, 76], [34, 104], [82, 104], [58, 132], [106, 76], [106, 132], [150, 90], [174, 118], [150, 146]]
  .map(([x, y], i) => `<rect class="win w${i % 4}" x="${x}" y="${y}" width="10" height="14" rx="1.5"/>`).join("");

export const heroScene = () => `
<figure class="feed" aria-label="Illustration of a Zyravex camera feed detecting a person, a vehicle and a package">
  <div class="feed-bar">
    <span class="feed-name">${icon("camera", 16)} Cam 02 · Front gate</span>
    <span class="live"><i></i> Live</span>
  </div>
  <div class="feed-view">
    <svg viewBox="0 0 640 400" preserveAspectRatio="xMidYMid slice" role="presentation">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1E2770"/><stop offset="1" stop-color="#0B0F33"/></linearGradient>
        <radialGradient id="lamp" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFD98A" stop-opacity=".55"/><stop offset="1" stop-color="#FFD98A" stop-opacity="0"/></radialGradient>
      </defs>
      <rect width="640" height="400" fill="url(#sky)"/>
      <g fill="#171E5C"><rect x="20" y="60" width="190" height="190"/><rect x="226" y="110" width="120" height="140"/></g>
      <g fill="#FFD98A">${windows}</g>
      <rect x="430" y="96" width="190" height="170" fill="#1A2266"/>
      <rect x="505" y="166" width="46" height="100" rx="3" fill="#0E1344"/>
      <rect x="0" y="262" width="640" height="138" fill="#0F1440"/>
      <rect x="0" y="262" width="640" height="14" fill="#1B2364"/>
      <g stroke="#2A3382" stroke-width="3" stroke-dasharray="26 22"><path d="M0 352H640"/></g>
      <circle cx="600" cy="120" r="90" fill="url(#lamp)"/>
      <path d="M596 108v158" stroke="#2A3382" stroke-width="4"/><circle cx="596" cy="106" r="6" fill="#FFD98A"/>
      <g class="car"><path d="M78 340h200c10 0 16-6 16-16v-24c0-10-8-18-18-18l-24-2-26-32c-4-5-9-7-15-7h-70c-6 0-11 3-14 8l-22 34-14 4c-8 2-13 9-13 16v21c0 9 6 16 14 16h6Z" fill="#303A9C"/><path d="M122 276l18-26h72l22 28z" fill="#0E1344" opacity=".7"/><circle cx="132" cy="338" r="19" fill="#0B0F33"/><circle cx="244" cy="338" r="19" fill="#0B0F33"/></g>
      <g class="walker">
        <g fill="#8E98F0"><circle cx="382" cy="212" r="15"/><path d="M360 366v-98c0-18 10-30 22-30s22 12 22 30v98h-14v-60h-16v60Z"/></g>
        <g class="det det-person"><rect x="340" y="190" width="84" height="186" rx="6" pathLength="1"/><g class="chip"><rect x="340" y="166" width="112" height="22" rx="5"/><text x="349" y="181">Person 98%</text></g></g>
      </g>
      <g fill="#C9A66B"><rect x="458" y="318" width="52" height="40" rx="3"/><path d="M458 332h52M484 318v40" stroke="#8A6C3A" stroke-width="3"/></g>
      <g class="det det-car"><rect x="64" y="222" width="244" height="140" rx="6" pathLength="1"/><g class="chip"><rect x="64" y="198" width="118" height="22" rx="5"/><text x="73" y="213">Vehicle 94%</text></g></g>
      <g class="det det-pkg amber"><rect x="448" y="306" width="72" height="62" rx="6" pathLength="1"/><g class="chip"><rect x="448" y="282" width="92" height="22" rx="5"/><text x="457" y="297">Package</text></g></g>
      <rect class="scan" x="0" y="0" width="640" height="3" fill="#2DE3F0" opacity=".35"/>
    </svg>
    <div class="alert-toast" role="img" aria-label="Alert: person at front gate">
      <span class="alert-icon">${icon("bell", 18)}</span>
      <span><strong>Person at the front gate</strong><small>Clip saved · just now</small></span>
    </div>
  </div>
</figure>`;
