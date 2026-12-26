# CareNest

CareNest is an elderly-care coordination app with a daily checklist, medication reminders, check-ins, appointments, medical-record placeholders, and views for older adults, family, caregivers, and doctors.

## Stack

- Frontend: a self-contained HTML page with a bundled React 19.2.4 application, served locally from `backend/static/index.html`.
- Backend: Python 3.10+ using only the standard library and `http.server`.
- Database: SQLite, configured with `CARENEST_DB`.
- Package manager: none; the app has no npm or Python package dependencies.
- Local run: `python backend/server.py`.
- Local demo initialization: `python backend/server.py --init-demo` (writes sample accounts and records to the configured local database).

## Run locally

From the repository root:

```powershell
python backend/server.py --init-demo
python backend/server.py
```

Open `http://127.0.0.1:8765/`. Copy `.env.example` to `.env` only if local settings need to change; the server reads `CARENEST_HOST`, `CARENEST_PORT`, `CARENEST_DB`, and `CARENEST_COOKIE_SECURE` from the process environment.

## Checks

```powershell
python -m py_compile backend/server.py
python -m unittest discover -s tests -v
```

There is no frontend build step. Vercel serves the existing page and its serverless API proxy. GitHub Actions runs the Python API smoke tests for pull requests and pushes to `main`.

## Deployment architecture

- GitHub repository: [ShibangiRoy/CareNest](https://github.com/ShibangiRoy/CareNest), production branch `main`.
- Vercel: static frontend plus `api/[...path].js`, which proxies same-origin `/api/*` requests to the Python service. The Vercel project needs `CARENEST_API_URL` set to the HTTPS origin of the deployed API.
- Render: Python API web service with a 1 GB persistent disk mounted at `/var/data`; the SQLite database is stored at `/var/data/carenest.sqlite3`. The Render Blueprint uses a paid web-service plan because persistent disks are not available on free web services.
- The local SQLite database is ignored by Git. It is not uploaded or modified by deployment. Moving its contents to production requires a separate approved backup and migration step.

The Vercel and Render configurations are source-controlled. The Vercel project must be connected to the repository and the Render service must be created from `render.yaml` before the public app can use the backend. No production URL or successful deployment is claimed until those services are configured and verified.

## Current product limits

The existing backend has local account signup, cookie sessions, role checks, checklist and care-record APIs, but it has no account invitation/recovery flow, rate limiting, encrypted medical-document storage, or clinical file upload. Use sample data until the app receives the security and privacy review needed for real care records.

## Data and secrets

- Never commit `backend/*.sqlite3*`, `.env`, Vercel credentials, or hosting tokens.
- `.env.example` contains only safe local placeholders.
- Set Vercel's `CARENEST_API_URL` in **Vercel Dashboard → CareNest Project → Settings → Environment Variables** after the Render API service has a URL.
- Set the API host, data path, and secure-cookie flag through the Render Blueprint. The SQLite volume is single-instance storage; keep backups and do not scale the API to multiple instances.

See [AGENTS.md](AGENTS.md) for the development and release workflow used by Codex.
