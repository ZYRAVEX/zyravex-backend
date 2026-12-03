<div align="center">

<img src="webapp/icons/icon-512.png" alt="Zyravex logo" width="120" height="120">

# Zyravex

### Smart, AI-powered CCTV that tells you what matters.

Detection, alerts, clips and device health in one installable web app.

<br>

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![PWA](https://img.shields.io/badge/PWA-5A0FC8?style=for-the-badge&logo=pwa&logoColor=white)
![Status](https://img.shields.io/badge/Status-In%20active%20development-5B4DF5?style=for-the-badge)

[Vision](#our-vision) ·
[Features](#features) ·
[Architecture](#architecture) ·
[Tech stack](#tech-stack) ·
[Getting started](#getting-started) ·
[Roadmap](#roadmap) ·
[Contact](#contact)

<br>

![Zyravex website preview](docs/preview.png)

<sub>Add your preview image at <code>docs/preview.png</code>, or change the path above.</sub>

</div>

---

## Table of contents

- [Our vision](#our-vision)
- [What we are building](#what-we-are-building)
- [What we want to achieve](#what-we-want-to-achieve)
- [Features](#features)
- [Architecture](#architecture)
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
- [Roadmap](#roadmap)
- [Contact](#contact)
- [Contributing](#contributing)
- [License](#license)

---

## Our vision

> **Watching over what matters should never mean watching screens.**

Most security cameras record everything and explain nothing. People end up scrubbing through hours of footage, or ignoring alerts that fire for every passing shadow.

We believe cameras should understand what they see, speak up only when it counts, and keep your footage yours.

**Our mission** is to make intelligent security simple, affordable and trustworthy for homes, shops, offices and warehouses.

### What we stand for

| Principle | What it means for us |
| --- | --- |
| **Signal over noise** | Alerts for people, vehicles and packages, not for swaying trees and headlights. |
| **Private by design** | Clips live in your own account. Devices pair with one-time codes. Secrets never reach the browser. |
| **Simple to start** | A free plan, a pairing code and an app that installs like any other. No installer, no training. |
| **Transparent** | Admins can see their own data and logs. Nothing about how the system behaves is hidden from the people running it. |
| **Built to grow** | Teams, roles and tasks are data, not code. Reorganise your people without redeploying. |

---

## What we are building

Zyravex is one platform for three groups of people.

| For | What they get |
| --- | --- |
| **Customers** | A dashboard for their cameras: live preview, saved clips, device health, subscriptions and support. |
| **The team that builds and supports devices** | Work dashboards shaped by the tasks an admin hands over: register and test devices, review complaint tickets, manage subscriptions. |
| **Administrators** | The tools to run the whole system: roles and tasks, plans, a database browser, a live server terminal and a maintenance switch. |

---

## What we want to achieve

1. **Cut the noise.** Move from "record everything" to "tell me when something happens".
2. **Make setup take minutes, not days.** Mount the camera, enter the serial number and pairing code, done.
3. **Give small teams big-company tools.** One person should be able to run support, devices and billing without writing code. Hand tasks to a role and dashboards rebuild themselves.
4. **Earn trust.** Be honest about what the product does today, keep customer data scoped to its owner, and make the system observable to the people operating it.
5. **Scale from one camera to a whole site.** From the Free plan to Business, without changing platforms.

---

## Features

**Public site**
- Home page with the product story, features, setup steps, use cases, app download and FAQ
- Subscription page with monthly or annual billing, a comparison table and FAQ, all read from the database
- Products page backed by the live catalogue, with a "Devices will be added soon" page while it is empty
- Sign up and sign in with email or mobile, plus Google, Apple and Microsoft (when configured)

**Customer dashboard**
- Pair an eligible device, view profile and subscriptions, open support tickets
- Preview a browser camera, record short clips, download clips
- Device health reports scoped to the devices the customer owns

**Administration**
- Manage devices, product publishing and photos, users, subscriptions and tickets
- **Users:** real search (name, email, username or phone, typed any way) with paging. Open a user to see every stored field
- **Roles and tasks:** create a role, tick the tasks to hand over, assign people. Their dashboard changes by itself
- **Subscription plans** and **Customer subscriptions:** two tabs, so each can be delegated separately
- **Database browser:** every table of the SQLite database, readable, searchable and read-only
- **Server terminal:** the backend log, live
- **Maintenance mode:** one switch locks the site for everyone except administrators
- Fleet health, heartbeat token provisioning and server diagnostics

**Dashboards that follow the server**
- A person's tabs come from the server, not the browser
- Give someone a role and their open dashboard rebuilds itself within seconds
- A role can replace the customer dashboard with a work dashboard (for example Manufacturer)

**App experience**
- Installable on Windows, Android, iOS and macOS
- App shell opens offline, and the download button hides once the app is installed
- Animated, mobile-first interface that respects reduced-motion settings
- Light and dark mode (follows the system until you choose)
- Animated maintenance page, and a "we'll be right back" page if the server stops responding

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Browser: installable PWA"]
    UI["Vanilla JS app<br/>pages, dashboard, theme"]
    SW["Service worker<br/>offline app shell"]
  end

  subgraph API["FastAPI backend"]
    GATE["Maintenance gate"]
    AUTH["Auth, sessions, roles"]
    TASKS["Workspace manifest<br/>tasks and work items"]
    ADM["Plans, users,<br/>database browser, logs"]
    DEV["Devices, catalogue,<br/>support, health"]
  end

  DB[("SQLite")]

  UI -->|"REST + bearer token"| GATE
  GATE --> AUTH
  AUTH --> TASKS
  AUTH --> ADM
  AUTH --> DEV
  TASKS --> DB
  ADM --> DB
  DEV --> DB
  SW -.->|"caches"| UI
```

**How a worker's dashboard stays in sync:** the browser asks the server for its manifest every few seconds. The server computes the person's mode, tabs and tasks from their roles. When an admin changes a role, the next manifest differs, and the sidebar rebuilds itself.

---

## Tech stack

### Backend

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=flat-square&logo=pydantic&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)

### Frontend

![JavaScript](https://img.shields.io/badge/JavaScript_ES_modules-F7DF1E?style=flat-square&logo=javascript&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=flat-square&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=flat-square&logo=css3&logoColor=white)

### App delivery and quality

![PWA](https://img.shields.io/badge/PWA-5A0FC8?style=flat-square&logo=pwa&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

| Layer | Technology | Why we chose it |
| --- | --- | --- |
| Backend | Python, FastAPI | Fast to build, typed request validation, automatic API docs |
| Data | SQLite | Zero-setup, reliable, easy to back up and inspect |
| Frontend | Vanilla JavaScript (ES modules), CSS | No build step and nothing to maintain. One small file per concern |
| App delivery | PWA: web manifest and service worker | One codebase that installs on Windows, Android, iOS and macOS, with an offline shell |
| Optional | `httpx`, `PyJWT[crypto]` | Social sign-in (Google, Apple, Microsoft) |

The backend also uses the `phonenumbers` package for country dialling metadata.

---

## Getting started

### Prerequisites

- Python with your existing Zyravex virtual environment
- The existing Zyravex modules installed and migrated: auth, admin, device workflow, catalogue, support, consumer dashboard and hardening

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

4. **Start the server from the repository root** (the folder that contains `backend/`, not inside it).

   ```powershell
   cd D:\path\to\zyravex-backend
   .\backend\.venv\Scripts\Activate.ps1
   python -m uvicorn backend.main:app --reload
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
| `ZYRAVEX_DB_PATH` | Use a different SQLite file (tests, staging) | `database/data/zyravex.sqlite3` |
| `ZYRAVEX_OIDC_ORIGIN` | Public origin used for social sign-in callbacks | none |
| `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_ID` | OAuth client ID (`GOOGLE`, `APPLE` or `MICROSOFT`) | none |
| `ZYRAVEX_OIDC_<PROVIDER>_CLIENT_SECRET` | OAuth client secret for that provider | none |

Frontend settings (brand name, currency, route list) live in `webapp/js/config.js`.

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

- Country dialling metadata comes from the `phonenumbers` dependency.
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

The Subscription page reads its plans from the database (`GET /plans`). Edit them in **Admin ▸ Subscription plans** (or as anyone holding the *Edit subscription plans* task):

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

These run the real app against a temporary copy of your database, so your data is never touched. They cover live role changes, the Manufacturer dashboard, delegated tasks (what a role can and cannot do), user search, the database browser's safety rules, the server terminal, custom tasks, work items, plan editing and maintenance mode (including the admin-only sign-in).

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
- The app shell opens offline. Sign-in, health reports, catalogue, pairing and clips need a live backend connection. The service worker caches the static shell only.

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

**Included today**
- Device pairing, profile and subscription details, support tickets
- Browser camera preview, short clip recording and clip download
- Fleet, product, user, role, task, plan and subscription management
- Delegation of admin tasks to roles, with dashboards that rebuild themselves
- Database browser, live server terminal and maintenance mode for administrators

**Not included yet**
- Remote video streaming from paired devices
- AI inference (detection of people, vehicles and packages)
- App store distribution
- Payment processing (see [Subscription plans](#subscription-plans))

---

## Roadmap

**Shipped**
- [x] Public site, accounts, social sign-in hooks and installable PWA
- [x] Device pairing, browser camera preview, clips and device health
- [x] Roles, delegated tasks, work items and live-updating dashboards
- [x] Editable subscription plans and customer subscriptions
- [x] Maintenance mode, outage page, light and dark mode
- [x] Database browser and live server terminal

**Next**
- [ ] AI detection pipeline: people, vehicles and packages
- [ ] Remote video streaming from paired devices
- [ ] Push alerts to phones
- [ ] Payment gateway and self-serve checkout
- [ ] Team accounts and multi-site management for the Business plan
- [ ] App store distribution

> The roadmap shows direction, not dates.

---

## Contact

<!-- Replace the placeholders below with your real details. -->

| | |
| --- | --- |
| **Company** | Zyravex |
| **Website** | `https://your-website.com` |
| **Email** | `hello@your-website.com` |
| **Location** | `Your city, country` |

---

## Contributing

1. Create a branch from `main`.
2. Keep changes focused: one concern per file, one concern per pull request.
3. Run `python tools/update_service_worker.py` if you added, renamed or removed frontend files, and `python -m pytest backend/test/test_platform.py` before opening the pull request.
4. Open a pull request describing what changed and how you tested it.

---

## License

Add your license here (for example MIT, or "All rights reserved" for proprietary code), and include a matching `LICENSE` file in the repository root.

---

<div align="center">

<img src="webapp/icons/icon-192.png" alt="Zyravex" width="48" height="48">

**Zyravex** · Cameras that understand what they see.

<sub>Built with FastAPI, SQLite and plain JavaScript.</sub>

</div>