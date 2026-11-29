# Zyravex Camera Control

A responsive, installable Progressive Web App for the existing Zyravex FastAPI backend. The ZIP contains the complete frontend, service worker, app icons, and the new monitoring router. It assumes your existing auth, admin, device workflow, catalog, support, consumer dashboard, and hardening modules are installed and migrated. It does not bundle user data or a database.

## Project structure (where to edit what)

All frontend code is plain ES modules. There is no build step.

```
backend/webapp/
  index.html            page shell (header, footer, #landing, #workspace)
  css/                  tokens.css (colours, fonts), base, components, layout, animations
  js/
    main.js             entry point
    config.js           brand name, currency, route list
    core/               api, state, dom helpers, router, notify, icons, reveal
    components/         navbar, footer, install dialog, password toggle, social buttons
    services/           session (sign in/out), subscribe (plan choice), install-state, countries
  pages/                ONE FOLDER PER PAGE: its code and its css together
    home/               index.js, home.css, hero-scene.js
    pricing/            index.js, pricing.css, plans.js  <- edit plans and prices here
    catalog/            index.js, products.js, coming-soon.js, catalog.css
    signin/  signup/    index.js + css
    _shared/            auth layout used by sign in and sign up
    dashboard/          index.js (sidebar), dashboard.css, shared.js, views/<one file per tab>
  assets/               fonts and images
tools/update_service_worker.py
```

Common edits: change colours in `css/tokens.css`; change plans or prices in `pages/pricing/plans.js`; change currency in `js/config.js`; change home copy in `pages/home/index.js`; add a dashboard tab by adding a file in `pages/dashboard/views/` and registering it in `pages/dashboard/index.js`.

After adding, renaming or deleting any frontend file, run `python tools/update_service_worker.py` so offline mode and installed apps pick up the change.

## Subscription page and download button

The Subscription page lists Free, Plus, Pro and Business with a monthly/annual switch. Prices and limits are placeholders. There is no payment gateway yet: choosing a paid plan asks guests to sign up, then opens a support-ticket request with the plan name prefilled. Replace `showPlanDialog()` in `js/services/subscribe.js` when checkout exists.

The Download buttons hide once the app is installed or downloaded on the current device and browser (standalone mode, the browser install event, the Windows shortcut download, or "I've already installed it"). Browsers cannot see other devices. The footer offers "Not installed? Show download" to bring the buttons back.

When no products are published, Products shows a "Devices will be added soon" page.

## Run locally

1. Extract the ZIP at the Zyravex repository root so `backend/webapp/` and `backend/api/webapp.py` are created.
2. In `backend/main.py` add `from backend.api.webapp import install as install_webapp` with the other imports. Add `install_webapp(app)` after initializing the existing FastAPI app.
3. With the existing virtual environment active, run the monitoring migration once:

   ```powershell
   python -m backend.api.webapp
   ```

4. Start the existing FastAPI server and open http://127.0.0.1:8000/app/. Use a current consumer or superadmin account. Use the trailing slash so the browser can resolve assets.

## Public pages and dashboards

The header links to Home, Products, Sign up, Sign in, and Download. Products loads the public catalog from FastAPI. After signing in, use Dashboard to return to your role-specific workspace and Sign out to end your session.

The public sign-up only creates personal consumer accounts. It sets the chosen password at registration and then signs in through the existing login endpoint. It uses the existing migrated account schema without collecting identity proof. It does not verify email or phone ownership.

Sign-up and consumer profile editing use the country dialing metadata from the existing `phonenumbers` Python dependency. Profile updates require the current password and can change name, username, email, and mobile. Changing a contact invalidates any outstanding password setup or reset tokens for that account.

Forgot password opens the existing FastAPI password-reset route at `/reset-password`. Reset link delivery follows the backend's existing configuration. Google and Microsoft sign-in are pending provider registration and integration with the existing session service.

## Download menu

Use **Download** in the navbar to choose Windows, Android, iOS, or Mac. Windows saves a `Zyravex.url` shortcut, which opens the current site in the default browser. Other options use the browser’s PWA installation prompt where available, or display platform-specific steps. Download the Windows shortcut from your deployed HTTPS site if you intend to share it. A localhost shortcut only works on the machine running the server.

## Install on devices

Use a reachable HTTPS deployment for mobile or any other computer. Localhost is suitable for testing on the machine hosting Uvicorn. The installation runs from the deployed URL.

- Android Chrome: use **Install app** from the browser menu or Zyravex install button.
- iPhone and iPad Safari: **Share → Add to Home Screen**.
- Windows and macOS: install in Chrome or Edge. On compatible Safari versions on macOS, use **File → Add to Dock**.

The archive is a web application source package. Installed app availability depends on browser support. The app shell can open offline. Authentication, health reports, catalog, pairing, and clips need a live backend connection. The service worker caches the static shell only.

## Health reports

The consumer report scopes devices to the consumer’s ownership claims. Superadmins can see the fleet and server diagnostics. Server health reports SQLite reachability, process uptime, disk space, and request timing. The read-only terminal-style panel displays the diagnostic API response.

To enable device telemetry, select **Provision heartbeat token** in the superadmin fleet health report and provision the token on that device. Send periodic JSON requests to **POST /monitoring/devices/{device_id}/heartbeat** with the token in a **Device-Token** header. Optional fields are **battery** (0–100 percent) and **firmware** (a version string). The numeric device ID is available in the existing admin device response. Use HTTPS when sending device tokens and never embed a token in the frontend. Issuing a new token invalidates the previous one and clears reported telemetry.

Before the first heartbeat the status is **awaiting telemetry**. A heartbeat within the past 120 seconds indicates **online**. An older heartbeat indicates **offline**. Reports show their latest snapshot when opened or refreshed. They do not claim that a video stream is working.

## Product scope

- Consumers can pair an eligible device, see profile and subscription details, open support tickets, preview a browser camera, save a short clip, and download clips.
- Superadmins can manage devices, product publishing and photos, users, roles, subscriptions, tickets, heartbeat setup, and server health. Delegated operations views use the existing backend grants.
- Remote video streaming from paired devices, AI inference, app store distribution, and raw server logs are outside this package.

## Google, Apple, and Microsoft sign-in

Run the web app migration again to create the provider identity and one-time
callback tables. Both Sign up and Sign in show all three provider buttons. Each button is enabled
when its provider and the local session hook are configured.

- Set `ZYRAVEX_OIDC_ORIGIN` to your app origin. Use HTTPS for deployment and
  Apple sign-in. Configure Microsoft for personal Microsoft accounts (Outlook).
- Register `/webapp/social/google/callback`, `/webapp/social/apple/callback`,
  and `/webapp/social/microsoft/callback` under that origin in the respective
  provider consoles. Register only the providers you intend to enable.
- Set `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_ID` and
  `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_SECRET` in the server environment. Use
  GOOGLE, APPLE, or MICROSOFT for the provider name. Apple requires a Services
  ID and a valid Apple client-secret JWT. Rotate it before its expiration.
- Install `httpx` and `PyJWT[crypto]` in the backend environment.
- Integrate `issue_social_session(user_id)` in `backend/services/auth.py`.
  The hook must check the user's current consumer role, disabled and locked
  status and issue a standard Zyravex session using the same lifecycle as
  password login. Return its bearer token as a string, or reject the request.
  This repository snapshot does not include that service implementation.

A provider signs in returning consumers by the provider's stable subject ID.
A new provider identity can create only a personal consumer account. Existing
accounts with a matching email are never automatically linked. Social-only
accounts start without a local password or mobile number.
