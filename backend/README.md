# Zyravex

**Smart, AI-powered CCTV: detection, alerts, clips and device health in one installable web app.**

Zyravex is a responsive Progressive Web App (PWA) served by the Zyravex FastAPI backend. It gives visitors a public marketing site, gives customers a dashboard for their cameras, and gives administrators the tools to run a device fleet.

![Zyravex website preview](docs/preview.png)

> Place the preview image at `docs/preview.png` (or change the path above).

---

## Table of contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Working on the frontend](#working-on-the-frontend)
- [Accounts and sign-in](#accounts-and-sign-in)
- [Subscription plans](#subscription-plans)
- [Installing the app](#installing-the-app)
- [Device health and telemetry](#device-health-and-telemetry)
- [Product scope](#product-scope)
- [Contributing](#contributing)
- [License](#license)

---

## Features

**Public site**
- Home page with product story, features, setup steps, use cases, app download and FAQ
- Subscription page with Free, Plus, Pro and Business plans, monthly or annual billing, comparison table and FAQ
- Products page backed by the live catalog, with a "Devices will be added soon" page while the catalog is empty
- Sign up and sign in with email or mobile, plus Google, Apple and Microsoft (when configured)

**Customer dashboard**
- Pair an eligible device, view profile and subscriptions, open support tickets
- Preview a browser camera, record short clips, download clips
- Device health reports scoped to the devices the customer owns

**Administration**
- Manage devices, product publishing and photos, users, roles, subscriptions and tickets
- Fleet health, heartbeat token provisioning and server diagnostics
- Delegated operations views driven by the existing backend grants

**App experience**
- Installable on Windows, Android, iOS and macOS
- App shell opens offline; the download button hides once the app is installed on the device
- Animated, mobile-first interface that respects reduced-motion settings

---

## Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, SQLite |
| Frontend | Vanilla JavaScript (ES modules), CSS, no build step |
| App delivery | PWA: web manifest and service worker |
| Optional | `httpx` and `PyJWT[crypto]` for social sign-in |

The backend also depends on the `phonenumbers` package for country dialing metadata.

---

## Getting started

### Prerequisites

- Python with your existing Zyravex virtual environment
- The existing Zyravex modules installed and migrated: auth, admin, device workflow, catalog, support, consumer dashboard and hardening

This repository does not bundle user data or a database.

### Run locally

1. **Add the frontend.** Extract the package at the repository root so `backend/webapp/` and `backend/api/webapp.py` exist.
2. **Register it in `backend/main.py`.**

   ```python
   from backend.api.webapp import install as install_webapp

   # after the FastAPI app and routers are created
   install_webapp(app)
   ```

3. **Run the monitoring migration once.**

   ```powershell
   python -m backend.api.webapp
   ```

4. **Start the server.**

   ```powershell
   uvicorn backend.main:app --reload
   ```

   The terminal prints the frontend links and test page links on startup:

   ```
   Zyravex frontend
     Home         http://127.0.0.1:8000/app/
     Products     http://127.0.0.1:8000/app/#products
     Subscription http://127.0.0.1:8000/app/#pricing
     Sign in      http://127.0.0.1:8000/app/#signin
     Sign up      http://127.0.0.1:8000/app/#signup
   ```

5. **Open the app** at <http://127.0.0.1:8000/app/> and sign in with a consumer or superadmin account. Keep the trailing slash so the browser resolves assets correctly.

---

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `ZYRAVEX_TEST_BASE_URL` | Base URL printed for test pages | `http://127.0.0.1:8000` |
| `ZYRAVEX_FRONTEND_BASE_URL` | Base URL printed for the frontend (useful for a LAN IP or domain) | Same as `ZYRAVEX_TEST_BASE_URL` |
| `ZYRAVEX_OIDC_ORIGIN` | Public origin used for social sign-in callbacks | none |
| `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_ID` | OAuth client ID (`GOOGLE`, `APPLE` or `MICROSOFT`) | none |
| `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_SECRET` | OAuth client secret for that provider | none |

Frontend settings (brand name, currency, route list) live in `backend/webapp/js/config.js`.

---

## Project structure

All frontend code is plain ES modules. There is no build step.

```
backend/
  main.py                   FastAPI app, routers, startup link printing
  api/webapp.py             Mounts the frontend at /app and adds monitoring routes
  webapp/
    index.html              Page shell (header, footer, #landing, #workspace)
    manifest.webmanifest    PWA manifest
    sw.js                   Service worker (offline app shell)
    css/                    tokens, base, components, layout, animations
    js/
      main.js               Entry point
      config.js             Brand, currency, route list
      core/                 api, state, dom helpers, router, notify, icons, reveal
      components/           navbar, footer, install dialog, password toggle, social buttons
      services/             session, subscribe, install-state, countries
    pages/                  One folder per page: its code and CSS together
      home/                 index.js, home.css, hero-scene.js
      pricing/              index.js, pricing.css, plans.js
      catalog/              index.js, products.js, coming-soon.js, catalog.css
      signin/  signup/      index.js and CSS
      _shared/              Auth layout shared by sign in and sign up
      dashboard/            index.js (sidebar), dashboard.css, shared.js, views/<one file per tab>
    assets/                 Fonts and images
    icons/                  App icons
tools/
  update_service_worker.py  Rebuilds the offline file list
```

---

## Working on the frontend

Each concern lives in its own file, so a small change touches one file.

| I want to change... | Edit |
| --- | --- |
| Colours, fonts, spacing | `css/tokens.css` |
| Brand name, currency, routes | `js/config.js` |
| Home page content | `pages/home/index.js` and `home.css` |
| Plans, prices, limits, plan FAQ | `pages/pricing/plans.js` |
| "Devices coming soon" copy | `pages/catalog/coming-soon.js` |
| Navbar or footer | `js/components/navbar.js`, `footer.js` |
| A dashboard tab | `pages/dashboard/views/<tab>.js` |

**Add a page:** create `pages/<name>/index.js` exporting `render()` and `styles`, then add one line to the route table in `js/core/router.js`.

**Add a dashboard tab:** create `pages/dashboard/views/<name>.js`, import it in `pages/dashboard/index.js`, then add it to `pages` and `links()`.

**After adding, renaming or deleting any frontend file**, rebuild the offline file list so installed apps pick up the change:

```powershell
python tools/update_service_worker.py
```

---

## Accounts and sign-in

Public sign-up creates personal consumer accounts only. The chosen password is set at registration, then the user is signed in through the existing login endpoint. Sign-up does not collect identity proof and does not verify email or phone ownership.

- Country dialing metadata comes from the `phonenumbers` dependency.
- Profile updates require the current password and can change name, username, email and mobile. Changing a contact invalidates outstanding password setup or reset tokens for that account.
- "Forgot password" opens the existing `/reset-password` route. Link delivery follows the backend configuration.

### Google, Apple and Microsoft sign-in

1. Run the web app migration again to create the provider identity and one-time callback tables.
2. Set `ZYRAVEX_OIDC_ORIGIN` to your app origin. Use HTTPS for deployment and for Apple sign-in. Configure Microsoft for personal Microsoft accounts (Outlook).
3. Register these callbacks under that origin in each provider console. Register only the providers you intend to enable.
   - `/webapp/social/google/callback`
   - `/webapp/social/apple/callback`
   - `/webapp/social/microsoft/callback`
4. Set `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_ID` and `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_SECRET`. Apple requires a Services ID and a valid Apple client-secret JWT; rotate it before it expires.
5. Install `httpx` and `PyJWT[crypto]` in the backend environment.
6. Implement `issue_social_session(user_id)` in `backend/services/auth.py`. It must check the user's current consumer role and disabled or locked status, issue a standard Zyravex session with the same lifecycle as password login, and return the bearer token as a string, or reject the request.

A provider signs returning consumers in by the provider's stable subject ID. A new provider identity can create only a personal consumer account. Existing accounts with a matching email are never linked automatically. Social-only accounts start without a local password or mobile number.

---

## Subscription plans

The Subscription page lists Free, Plus, Pro and Business with a monthly and annual switch. Plan names, prices and limits in `pages/pricing/plans.js` are placeholders: set them to what you offer. Prices are stored in minor units (`29900` is 299.00) and formatted using the currency in `js/config.js`.

There is no payment gateway yet. Choosing a paid plan asks guests to sign up, then opens a support-ticket request with the plan name prefilled. When checkout exists, replace `showPlanDialog()` in `js/services/subscribe.js`.

---

## Installing the app

Use a reachable HTTPS deployment for mobile devices or other computers. Localhost is suitable for testing on the machine running Uvicorn.

| Platform | How |
| --- | --- |
| Windows | Navbar **Download app** saves a `Zyravex.url` shortcut, or install from Chrome or Edge |
| Android | Chrome: **Install app** from the menu or the Zyravex install button |
| iPhone and iPad | Safari: **Share → Add to Home Screen** |
| macOS | Chrome or Edge install, or Safari **File → Add to Dock** |

Notes:

- A `Zyravex.url` shortcut created from localhost only works on the machine running the server. Create it from your deployed HTTPS site if you plan to share it.
- The Download buttons hide once the app is installed or downloaded on the current device and browser (standalone mode, the browser install event, the Windows shortcut download, or "I've already installed it"). Browsers cannot see other devices. The footer offers "Not installed? Show download" to bring the buttons back.
- The app shell opens offline. Sign-in, health reports, catalog, pairing and clips need a live backend connection. The service worker caches the static shell only.

---

## Device health and telemetry

Consumer reports are scoped to the devices the consumer owns. Superadmins can see the whole fleet plus server diagnostics: SQLite reachability, process uptime, disk space and request timing.

**Enable telemetry for a device**

1. In the superadmin fleet health report, select **Provision heartbeat token** and store the token on the device.
2. From the device, send periodic requests:

   ```http
   POST /monitoring/devices/{device_id}/heartbeat
   Device-Token: <token>
   Content-Type: application/json

   {"battery": 82, "firmware": "1.4.0"}
   ```

   `battery` (0 to 100) and `firmware` (version string) are optional. The numeric device ID is in the existing admin device response.

**Status meanings**

| Status | Meaning |
| --- | --- |
| Awaiting telemetry | No heartbeat received yet |
| Online | Heartbeat within the last 120 seconds |
| Offline | Last heartbeat is older than 120 seconds |

Reports show the latest snapshot when opened or refreshed. They do not claim that a video stream is working.

**Security:** always use HTTPS when sending device tokens, and never embed a token in the frontend. Issuing a new token invalidates the previous one and clears reported telemetry.

---

## Product scope

**Included**
- Device pairing, profile and subscription details, support tickets
- Browser camera preview, short clip recording and clip download
- Fleet, product, user, role, subscription and ticket management for superadmins

**Not included**
- Remote video streaming from paired devices
- AI inference
- App store distribution
- Raw server logs
- Payment processing (see [Subscription plans](#subscription-plans))

---

## Contributing

1. Create a branch from `main`.
2. Keep changes focused: one concern per file, one concern per pull request.
3. Run `python tools/update_service_worker.py` if you added, renamed or removed frontend files.
4. Open a pull request describing what changed and how you tested it.

---

## License

Add your license here (for example MIT, or "All rights reserved" for proprietary code), and include a matching `LICENSE` file in the repository root.
