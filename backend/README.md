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
- [Handing over tasks to roles](#handing-over-tasks-to-roles)
- [Finding users](#finding-users)
- [Database browser](#database-browser)
- [Server terminal](#server-terminal)
- [Subscription plans](#subscription-plans)
- [Maintenance mode and outages](#maintenance-mode-and-outages)
- [Light and dark mode](#light-and-dark-mode)
- [Database and migrations](#database-and-migrations)
- [Tests](#tests)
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
- Manage devices, product publishing and photos, users, subscriptions and tickets
- **Users** tab with real search (name, email, username or phone, typed any way) and paging; open a user to see every stored field
- **Roles** tab: create a role, tick the tasks to hand over, assign people. Their dashboard changes by itself
- **Task pipeline:** the admin abilities worth delegating (review complaint tickets, add devices, edit plans, manage subscriptions...) are real, enforced permissions. Dashboards are built from them, so no code change is needed
- **Subscription plans editor** and **Customer subscriptions** (two tabs, so each can be delegated separately)
- **Database browser:** every table of the SQLite database, readable, searchable and read-only
- **Server terminal:** the backend log, live
- **Maintenance mode:** one switch locks the site for everyone except administrators
- Fleet health, heartbeat token provisioning and server diagnostics

**Dashboards that follow the server**
- A person's tabs come from the server, not the browser. Give someone a role and their open dashboard rebuilds itself within seconds
- A role can replace the customer dashboard with a work dashboard (for example Manufacturer)

**App experience**
- Installable on Windows, Android, iOS and macOS
- App shell opens offline; the download button hides once the app is installed on the device
- Animated, mobile-first interface that respects reduced-motion settings
- Light and dark mode (follows the system until you choose)
- Animated maintenance page, and a "we'll be right back" page if the server stops responding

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

This folder is the `backend` package. All frontend code is plain ES modules. There is no build step.

```
main.py                     FastAPI app, middleware, routers, startup link printing
api/
  access.py                 requires("plans.edit") style checks for tasks an admin can delegate
  directory.py              user search (admin, and read-only for the "Look up customers" task)
  database_browser.py       read-only database browser API (secrets hidden)
  server_logs.py            the server terminal API
  maintenance.py            maintenance status, admin switch and the gate that enforces it
  plans.py                  subscription plans (public list + editor) and customer subscriptions
  tasks.py                  task catalogue, work items and the workspace manifest
  device_workflow.py        devices, workflow roles and permissions
  webapp.py                 mounts the frontend at /app and adds monitoring routes
services/settings.py        key/value settings with a short cache (maintenance flag)
services/logbuffer.py       keeps recent log lines in memory for the terminal
database/
  migrate_platform.py       creates and seeds settings, plans, tasks and work items
test/test_platform.py       end-to-end tests for everything above
tools/update_service_worker.py   rebuilds the offline file list
webapp/
  index.html                page shell (header, banner, #landing, #workspace, footer)
  sw.js  manifest.webmanifest
  css/                      tokens (colours, dark theme), base, components, layout, animations
  js/
    main.js                 entry point
    config.js               brand, currency, route list
    core/                   api, state, dom helpers, router, notify, icons, reveal
    components/             navbar, footer, install dialog, outage card, password toggle, social buttons
    services/               session, workspace (manifest), live (polling), maintenance, theme,
                            subscribe, install-state, countries
  pages/                    ONE FOLDER PER PAGE: its code and its css together
    home/  pricing/  catalog/  signin/  signup/
    maintenance/            the maintenance / outage page
    _shared/                auth layout used by sign in and sign up
    dashboard/              index.js (sidebar), dashboard.css, shared.js, views/<one file per tab>
  assets/  icons/           fonts, images, app icons
```

---

## Working on the frontend

Each concern lives in its own file, so a small change touches one file.

| I want to change... | Edit |
| --- | --- |
| Colours, fonts, spacing, dark theme | `css/tokens.css` |
| Brand name, currency, routes | `js/config.js` |
| Home page content | `pages/home/index.js` and `home.css` |
| Plans, prices, highlights, comparison table | Admin dashboard ▸ **Subscription plans** (stored in the database) |
| Questions under the plans | `pages/pricing/faqs.js` |
| Tab names, which tabs each role sees | `api/tasks.py` (`TAB_LABELS`, tab rules) |
| "Devices coming soon" copy | `pages/catalog/coming-soon.js` |
| Navbar or footer | `js/components/navbar.js`, `footer.js` |
| A dashboard tab | `pages/dashboard/views/<tab>.js` |

**Add a page:** create `pages/<name>/index.js` exporting `render()` and `styles`, then add one line to the route table in `js/core/router.js`.

**Add a dashboard tab:** create `pages/dashboard/views/<name>.js`, import it in `pages/dashboard/index.js` and add it to `views`. Then decide who gets it on the server: add the key to `TAB_LABELS` and the right tab list in `api/tasks.py` (or point a task's `view` at it).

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

## Handing over tasks to roles

Nothing about who sees what is hard-coded in the browser. The server builds a **workspace manifest** (`GET /workspace/manifest`) for each person: their mode, their tabs and their tasks. Every task is enforced by the backend, so a role can really do what it was handed, and nothing else.

**The tasks an admin can hand over**

| Task | What the person can do | Tab it opens |
| --- | --- | --- |
| Review complaint tickets | Read, answer and resolve support tickets | Complaint tickets |
| Add devices | Register new devices | Device operations |
| Test devices | Record pass or fail results | Device operations |
| Edit the catalogue | Change product details and photos | Device operations |
| Publish products | Publish tested devices | Device operations |
| Edit subscription plans | Change plans, prices and the comparison table | Subscription plans |
| Manage customer subscriptions | Assign, edit or revoke customers' subscriptions | Customer subscriptions |
| Look up customers | Search customer accounts, read-only (administrators are hidden) | Customer lookup |
| Unlock accounts | Clear a sign-in lock | Customer lookup |

Always admin-only (not delegable): Roles, Tasks, Maintenance, Database, Server terminal, editing or deactivating users, and server health.

**The flow**

1. **Admin ▸ Roles ▸ Add role.** Name it, choose its dashboard, and tick the tasks to hand over, all in one form.
   - **Work dashboard** replaces the customer dashboard (cameras, devices, recordings) with a work dashboard: Overview, My work, the tabs their tasks open, and their profile. This is the default, and it is how Manufacturer works.
   - **Keep the customer dashboard** adds the task tabs on top of it instead.
2. **Assign people.** From **Admin ▸ Users** (open a person, "Hand over a role") or from the role itself.
3. **The worker's dashboard changes by itself.** Open dashboards ask the server for their manifest every 5 seconds and when the tab regains focus. The sidebar rebuilds, takes the role's name as its title ("Support reviewer dashboard"), and a notice appears. Add a task to the role and a tab appears; remove it and the tab (and the permission) goes. In testing this takes 2 to 5 seconds.
4. **Optionally assign work.** **Admin ▸ Tasks ▸ Assigned work** gives a concrete job to a role or one person. It appears on their **My work** tab with a badge.

**Add your own task types** in **Admin ▸ Tasks ▸ Task types**. They appear instantly in the role forms. Custom tasks show up as work for the people who hold them; they cannot open the device tools or any admin API. A new built-in task that controls a real feature needs backend code: add it to `BUILTIN_TASKS` in `database/migrate_platform.py`, protect the endpoint with `requires("your.permission")` from `api/access.py`, and point its `view` at a tab.

---

## Finding users

**Admin ▸ Users** has a search box and a **Search** button (Enter works too). It searches name, username, email and phone number:

- Several words narrow the result: `meera das`.
- Phone numbers match however they were typed: `+91 98765-00002`, `9876500002` or just `00002`.
- A plain number also matches the user ID.
- `%` and `_` are treated as ordinary characters.

Filter by account type or status, page through the results (25 per page), and open any row to see all of its stored data. Search runs on the server, so it stays quick with thousands of users. Workers holding **Look up customers** get the same search, read-only.

---

## Database browser

**Admin ▸ Database** shows the whole SQLite database:

- An overview of every table (rows and columns), with the file size, SQLite version and journal mode.
- Open a table to read its rows in a clean grid: search every column, sort by clicking a header, change the page size, and open any row to read each field in full.
- Foreign keys are links: from `workflow_role_members` jump straight to the user it points to. The **Structure** tab lists columns, keys, indexes, "points to" and "used by" relationships, and the original `CREATE TABLE` statement.
- **Download CSV** exports a table.

It is read-only (a read-only connection, and no write endpoints). Columns holding secrets, such as password and token hashes, are never sent to the browser and are left out of CSV exports. Only administrators can use it.

---

## Server terminal

**Admin ▸ Server terminal** is a live view of the backend log: uvicorn's access and error logs, the app's own log messages and anything it prints. New lines arrive every second or so. Filter by level or text, hide static file requests (on by default), pause, follow or scroll back, copy, or download the lines as a `.log` file.

It is a log viewer only: nothing in it can run a command. Secrets in URLs (`code=`, `token=`, `password=` ...) are replaced with `[redacted]`, and the app's own background polling is not recorded. The last 5000 lines are kept in memory; with several server workers, each worker has its own buffer.

---

## Subscription plans

The Subscription page reads its plans from the database (`GET /plans`). Edit them in **Admin ▸ Subscription plans** (or by anyone holding the *Edit subscription plans* task):

- Name, identifier, tagline and button text
- Monthly and annual price (leave monthly empty for "Custom"; `0` means free)
- Highlights shown on the plan card, one per line
- Comparison table rows, one per line as `Label: value` (use `yes` or `no` for ticks). The table is built from every label you use
- Display order, a "Most popular" badge (only one plan at a time) and whether the plan is visible

The **Customer subscriptions** tab (also delegable) lists what has been assigned to people. Find a customer by name, email or phone, assign a subscription, edit its plan, period and dates, or revoke it.

Prices are stored in minor units (`29900` is 299.00) and formatted with the currency in `webapp/js/config.js`. The default plans are seeded once; after that the database is the source of truth.

There is no payment gateway yet. Choosing a paid plan asks guests to sign up, then opens a support-ticket request with the plan name prefilled. When checkout exists, replace `showPlanDialog()` in `webapp/js/services/subscribe.js`.

---

## Maintenance mode and outages

**Admin ▸ Maintenance** has one switch. While it is on:

- Every page of the site shows the animated maintenance page, with your message.
- The only control on that page is **Admin sign in**. Only administrators can sign in; anyone else is refused with a clear message (the backend enforces this, not just the page).
- People who are already signed in (non-admins) are moved to the maintenance page within seconds.
- The API answers `503` to everyone except signed-in administrators. The app shell (`/app`), `/health` and `/webapp/status` stay reachable.
- Administrators see an amber banner with a shortcut back to the switch.

Turn it off and open pages return to the site by themselves.

**If the server stops responding** (crash, deploy, network), visitors see a similar "We can't reach Zyravex" page with a Try again button. It also works after a reload because the app shell is cached, and it returns to the page they were on once the server is back. If only one part fails (for example the plans endpoint), just that part shows a small "taking a break" card.

---

## Light and dark mode

A sun/moon button in the header switches theme. The choice is remembered; until then the system setting is followed. All colours live in `webapp/css/tokens.css` (the `:root[data-theme="dark"]` block holds the dark palette), so changing a colour there changes it everywhere.

---

## Database and migrations

The platform tables (`app_settings`, `subscription_plans`, `task_definitions`, `work_items`, and two new columns on `workflow_roles`) are created **automatically when the API starts**. The migration is additive and safe to repeat, and never overwrites edits an admin made. To run it by hand:

```powershell
python -m backend.database.migrate_platform
```

`ZYRAVEX_DB_PATH` points the app at a different database file (useful for tests and staging).

---

## Tests

```powershell
python -m pytest backend/test/test_platform.py
```

These run the real app against a temporary copy of your database. They cover live role changes, the Manufacturer dashboard, custom tasks, work items, plan editing and maintenance mode (including the admin-only sign-in).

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
3. Run `python tools/update_service_worker.py` if you added, renamed or removed frontend files, and `python -m pytest backend/test/test_platform.py` before opening the pull request.
4. Open a pull request describing what changed and how you tested it.

---

## License

Add your license here (for example MIT, or "All rights reserved" for proprietary code), and include a matching `LICENSE` file in the repository root.
