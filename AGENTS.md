# CareNest contributor instructions

## Architecture

- The UI is a self-contained `backend/static/index.html` file containing the bundled React 19.2.4 app. The local Python server serves it at `/` and `/CareNest.html`.
- `backend/server.py` is a Python standard-library HTTP API with cookie authentication and SQLite. There is no npm/Python package manager or existing frontend build step.
- Production architecture: Vercel serves the static page and the Node API proxy; Render runs the existing Python server with a persistent disk-backed SQLite database.
- The local SQLite files are user data. Never stage, copy, reset, migrate, or overwrite them unless the user explicitly approves that exact data operation.

## Setup and commands

From the repository root:

```powershell
python backend/server.py --init-demo
python backend/server.py
python -m py_compile backend/server.py
python -m unittest discover -s tests -v
```

The demo initializer writes to the configured database and should only be used for local setup. Tests use a temporary database and must not point to a user's local or production database. No `npm install`, frontend compilation, or output-directory build is required.

## GitHub and deployment

- Repository: `https://github.com/ShibangiRoy/CareNest`
- Production branch: `main`
- Vercel project: `CareNest`; framework preset `Other`, repository root, no frontend build command, and `/` rewritten to `backend/static/index.html`.
- Vercel serves `api/[...path].js`; that proxy forwards same-origin `/api/*` requests and session cookies to the HTTPS origin in `CARENEST_API_URL`.
- Render's Blueprint is `render.yaml`. It runs `python backend/server.py`, binds `0.0.0.0`, and keeps SQLite under `/var/data` on a persistent disk.
- Vercel's native Git integration should deploy pushes to `main`; GitHub Actions runs tests on PRs and pushes. Do not claim a live deployment until both services and their environment settings are verified.

## Environment and security

- Local backend variables: `CARENEST_HOST`, `CARENEST_PORT`, `CARENEST_DB`, `CARENEST_COOKIE_SECURE`.
- Vercel variable: `CARENEST_API_URL` (HTTPS API origin, no `/api` suffix).
- Production Render sets `CARENEST_HOST=0.0.0.0`, `CARENEST_DB=/var/data/carenest.sqlite3`, and `CARENEST_COOKIE_SECURE=true`; Render supplies `PORT`.
- Keep `.env` and all tokens out of Git. `.env.example` may contain only safe placeholders.
- Never log, stage, or expose database contents, passwords, cookies, API keys, or hosting credentials.
- Do not use actual care or medical data in production until account recovery/invitations, rate limiting, privacy, encryption, access audit, and clinical storage requirements are addressed.

## Future Codex change workflow

For each CareNest feature, UI change, API change, or bug fix:

1. Inspect the affected code and preserve unrelated behavior.
2. Add or update focused tests in `tests/` using temporary data only.
3. Run `python -m unittest discover -s tests -v` and `python -m py_compile backend/server.py`; run any relevant static or browser checks.
4. Review `git diff` and `git status`. Stage only intended application/config/test files; never stage SQLite files, `.env`, `_inspection/`, or secrets.
5. Commit with a specific message and push to `main` when the checks pass. The user authorized this as the default CareNest workflow; a later explicit instruction can override it.
6. Confirm the pushed commit and GitHub Actions status. Vercel's connected Git integration should deploy `main`; verify that deployment before reporting success.
7. Stop before pushing/deploying if checks fail, unexpected remote history appears, credentials are missing, a secret is found, or the change requires an unapproved data migration or paid service change. Explain the exact blocker and request only the needed user action.

## Database changes

Do not run migrations against any existing database without first explaining the migration and receiving explicit approval. Test migrations on a temporary database. Back up production data before an approved migration and verify the result without printing row contents.
