![Zyravex banner with a camera lens illustration](docs/images/zyravex-banner.svg)

# Zyravex

Zyravex brings camera access, device ownership, customer support, and catalog operations into one platform. Our vision is to let consumers manage and view their cameras from one account while giving operations teams a clear workflow for registering, testing, and publishing devices.

**Project stage** · Local integration and testing. The two hardening tests passed on Windows. End-to-end verification of the running application is pending.

## Product and delivery update

| Area | Current implementation | Upcoming work |
|---|---|---|
| Consumer dashboard | Local camera preview, device pairing, profile, subscription status, downloadable clips | Cross-device live viewing and continuous recording |
| Device operations | Device registration, testing, product publishing, catalog photo galleries, claimed-device deletion protection | Broader hardware integration |
| Accounts and support | Sign-in, delegated roles, admin account management, ticket review and replies | Organization-level isolation and production account setup |
| AI models | Subscription records and an active model-access check | Subscription enforcement at the inference endpoint when inference is built |

## Technology stack

| Layer | Technologies |
|---|---|
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Browser interface | HTML, CSS, vanilla JavaScript |
| Camera and clip capture | Browser MediaDevices and MediaRecorder APIs |
| Data and media | SQL, SQLite, local filesystem for uploads and recordings |
| Validation and tests | Pillow, phonenumbers, unittest, FastAPI TestClient |

```mermaid
flowchart LR
    A["Consumer dashboard"] --> C["FastAPI"]
    B["Admin dashboard"] --> C
    C --> D["SQLite"]
    C --> E["Media files"]
```

Live preview runs in the browser. FastAPI receives a clip when the consumer saves it. Pairing links a physical device to its consumer account.

## Local setup

Apply this update to the existing FastAPI checkout with the admin, gallery, support, local-phone login, and consumer dashboard modules installed and migrated.

1. Activate your local Python virtual environment and install dependencies.

   ```powershell
   python -m pip install -r requirements-dev.txt
   ```

   The Windows test environment required `httpx2` for its installed Starlette version. If your dev requirements still list `httpx`, update them to match your test environment.

2. Back up SQLite and uploads, then stop Uvicorn. Run the first command from the project root to check the patch. Apply it only if that check succeeds.

   ```powershell
   python .\backend\apply_zyravex_fixes.py
   python .\backend\apply_zyravex_fixes.py --apply
   python -m backend.api.login_security
   ```

   Use `.\apply_zyravex_fixes.py` if the script is at the repository root. The login migration adds lockout state and enables SQLite WAL.

3. Run the tests and start the API from the project root.

   ```powershell
   python -m unittest discover -s .\backend\test -p test_hardening.py -v
   python -m uvicorn backend.main:app --reload --host 127.0.0.1
   ```

   For the original ZIP layout with a root `tests` directory, use `-s .\tests`.

[Admin test dashboard](http://127.0.0.1:8000/test/admin_management_test.html) · [Consumer test dashboard](http://127.0.0.1:8000/test/consumer_dashboard_test.html) · [Local API documentation](http://127.0.0.1:8000/docs)

## Hardening update

- **Login and recovery.** The browser and IP budgets apply before phone lookup or password hashing. Six attempts trigger a six-minute cooldown followed by three retry attempts. Nine failures against the same resolved account lock new sign-ins. A successful sign-in clears the account streak and browser counter. Users sharing an IP also share its budget. Configure trusted proxies if a reverse proxy is in use.
- **Account unlock.** A superadmin or a role with `security.unlock` can call `POST /admin/manage/users/{user_id}/unlock-login`. Keep a separate authorized administrator account for recovery. Unlocking leaves active browser and IP cooldowns in effect.
- **Account and device changes.** Deactivation revokes sessions and releases contact details for reuse while retaining the account ID and linked history. Deleting a claimed device returns `409`. Deleting an unclaimed device can also remove its linked listing.
- **Request limits.** Ordinary requests are capped at 64 KiB, general multipart requests at 6 MiB, catalog and device uploads at 32 MiB, and recording uploads at 26 MiB. Existing per-file limits also apply.
- **Recordings.** Clips have a 25 MiB limit and a 24-hour download window. Each consumer can store up to 250 MiB and 100 clips. For periodic expiry cleanup, schedule `python -m backend.api.consumer_dashboard` under the app’s service account.

## Repository hygiene

Merge the supplied ignore and line-ending rules into the root `.gitignore` and `.gitattributes`. Keep local virtual environments, environment files, databases, and uploads out of commits.

```powershell
git ls-files -- backend/database/data/ backend/uploads/
```

If those directories contain only runtime files, remove them from tracking while retaining them on disk:

```powershell
git rm -r --cached --ignore-unmatch -- backend/database/data/ backend/uploads/
git status --short
```

Review the staged changes before committing. This leaves earlier Git commits intact.

## Verification and release priorities

The two automated tests exercise login cooldown and unlock, and oversized request handling, using temporary SQLite and test authentication. Run a smoke test against a disposable database to verify the account, catalog, support, and device flows through the running API.

Before public deployment, complete password setup and reset validation, fix persistent sessions on a fresh database, restrict development routes, enforce organization boundaries, and consolidate migrations. A full dependency lock and indexed local-phone lookup are also open.
