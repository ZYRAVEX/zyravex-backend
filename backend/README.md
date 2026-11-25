# Zyravex hardening update

This package applies to the existing FastAPI checkout with the admin, gallery,
support, local-phone login, and consumer dashboard updates installed.

## Use the update

1. Extract these files at the project root. Merge `gitignore-additions.txt` into
   `.gitignore` and `gitattributes-additions.txt` into `.gitattributes`.
2. Use Python 3.11 or newer with a locally created virtual environment.
   Install dependencies with `python -m pip install -r requirements-dev.txt`.
   Review dependencies from any extra modules in your own checkout.
3. Back up the SQLite file and uploads, and stop Uvicorn. From the project root run
   `python apply_zyravex_fixes.py` to check whether the targeted edits match.
   The script checks every source file before writing. If it reports a mismatch,
   compare that function with your local version.
4. Run `python apply_zyravex_fixes.py --apply`.
5. Run `python -m backend.api.login_security` to add login state and enable WAL on
   the existing database. This assumes the application's existing migrations
   have already been run.
6. Run `python -m unittest discover -s tests -p test_hardening.py -v`, then start
   `python -m uvicorn backend.main:app --reload --host 127.0.0.1`.

## Login and unlock

Login reserves an attempt against a browser cookie and an IP budget before phone
lookup or hashing. Six attempts trigger a six-minute cooldown. After that, the
client has three more attempts. Nine failures against the same resolved account
lock new sign-ins. A successful sign-in clears its account streak and the browser
counter. The IP budget can affect users sharing a network. Set trusted proxy
configuration correctly if using a reverse proxy.

A superadmin can grant `security.unlock` through the existing role controls.
The unlock endpoint is `POST /admin/manage/users/{user_id}/unlock-login`.
Keep a separate authorized administrator account available for recovery.
Unlocking the account does not reset active browser/IP cooldowns.

## Data handling

- New sign-ins stop for deleted users. Account deletion releases email,
  username, and mobile and replaces the password hash. It preserves the
  account ID for relational history, including ticket content and recordings.
- Deletion of a claimed device returns 409. Unclaimed devices remain subject to
  the existing linked-listing deletion behavior.
- Whole request caps are 64 KiB for ordinary requests, 6 MiB for general
  multipart, 32 MiB for catalog/device uploads, and 26 MiB for recordings.
  Existing file-size checks still apply. Recording quotas are 250 MiB and 100
  clips per consumer. Schedule `python -m backend.api.consumer_dashboard` under
  the app's service account to run expiry cleanup periodically.
- The model-access endpoint checks active subscriptions. The actual AI
  inference endpoint must call the same `require_active_subscription` helper
  when inference is implemented.

## Stop tracking runtime data

Review tracked runtime paths using:

```powershell
git ls-files -- backend/database/data/ backend/uploads/
```

If the listed directories contain only runtime data, remove them from the Git
index while retaining the local files:

```powershell
git rm -r --cached --ignore-unmatch -- backend/database/data/ backend/uploads/
git status --short
```

Inspect for tracked `.venv` files and any runtime files outside those folders.
Commit the ignore changes and index removals after review. This update does
not rewrite commit history.

## Verification scope

The bundled tests use temporary SQLite and a stub login identity. Run application
smoke tests against a local test database after applying. A full migration
runner, full dependency lock, standalone phone lookup index, and the latest
password/session service changes require the current full source tree.
