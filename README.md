# CareNest

CareNest is an elderly-care coordination app with a daily checklist, medication tracking, check-ins, appointments, medical-record placeholders, and role-based views for older adults, family, caregivers, and doctors.

## Architecture

- Frontend: self-contained `backend/static/index.html` with the bundled React 19.2.4 app.
- API: Python 3.12, FastAPI on Vercel Functions. `api/index.py` adapts the existing tested API handler.
- Local database: SQLite (`CARENEST_DB`) for local development.
- Production database: Neon PostgreSQL (`DATABASE_URL`). The database is initialized with the CareNest schema on first cold start; local SQLite data is not copied.
- Python dependencies: `requirements.txt` (FastAPI and psycopg).
- GitHub: [ShibangiRoy/CareNest](https://github.com/ShibangiRoy/CareNest), production branch `main`.

## Run locally

```powershell
python -m pip install -r requirements.txt
python backend/server.py --init-demo
python backend/server.py
```

Open `http://127.0.0.1:8765/`. The Python server continues to use SQLite unless `DATABASE_URL` is set. The demo initializer only writes to whichever database is configured, so do not run it against production.

## Checks

```powershell
python -m py_compile backend/server.py api/index.py
python -m unittest discover -s tests -v
```

GitHub Actions runs those checks on pushes and pull requests to `main`. Vercel automatically builds and deploys commits pushed to the connected `main` branch.

## Vercel + Neon deployment

Vercel serves the frontend and Python API from the repository root. The FastAPI function entrypoint is `api/index.py`; the framework preset is FastAPI, with no custom build or output directory. Neon provides durable PostgreSQL storage for sessions and application data.

Create a Neon project/database, then set the pooled connection string as `DATABASE_URL` in **Vercel Dashboard → CareNest Project → Settings → Environment Variables** for Production, Preview, and Development as appropriate. Set `CARENEST_COOKIE_SECURE=true` in Production. Keep both values private. `.env.example` contains safe placeholders only.

The local SQLite file remains local and ignored by Git. Production initializes its schema and one read-only sample preview identity with generated, unpublished credentials so “Explore the Sample App” remains available. User signup creates production accounts. No local SQLite contents are copied; a data transfer would need a separate approved migration.

## Product limits

The existing backend provides signup/login, cookie sessions, role checks, checklist and care-record APIs. It has no account recovery/invitations, rate limiting, encrypted medical-document storage, or clinical file upload. Do not use real medical records until those controls and applicable privacy requirements have been reviewed.

See [AGENTS.md](AGENTS.md) for the release workflow followed by Codex.
