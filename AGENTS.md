# CareNest contributor instructions

## Architecture

- The UI is a self-contained `backend/static/index.html` file containing the bundled React 19.2.4 app. The local Python server serves it at `/` and `/CareNest.html`.
- `backend/server.py` is the shared Python API with cookie authentication and role checks. It uses SQLite locally and a PostgreSQL DB-API adapter when `DATABASE_URL` is set.
- Production architecture: Vercel Hobby serves the static frontend and FastAPI Python Function at `api/index.py`; Neon PostgreSQL provides durable production storage.
- The FastAPI adapter dispatches to the existing HTTP handler so local SQLite behavior and production PostgreSQL behavior share API logic. Do not add a separate proxy service.
- The local SQLite files are user data. Never stage, copy, reset, migrate, or overwrite them unless the user explicitly approves that exact data operation.

## Setup and commands

From the repository root:

```powershell
python -m pip install -r requirements.txt
python backend/server.py --init-demo
python backend/server.py
python -m py_compile backend/server.py
python -m py_compile api/index.py
python -m unittest discover -s tests -v
```

The demo initializer writes to the configured database and is only for local setup; never run it with the production `DATABASE_URL`. Tests use a temporary SQLite database and must not point to a user's local or production database. No frontend compilation or output-directory build is required.

## GitHub and deployment

- Repository: `https://github.com/ShibangiRoy/CareNest`
- Production branch: `main`
- Vercel project: `CareNest`; framework preset FastAPI, repository root, Python entrypoint `api/index.py`, and `/` rewritten to `backend/static/index.html`.
- Vercel serves all `/api/*` endpoints through the Python Function. No external API proxy or separate backend host is required.
- Neon PostgreSQL is the production database. Use a pooled TLS connection string in `DATABASE_URL`; the API initializes its schema and isolated read-only sample preview without copying local database contents.
- Production cookie security: set `CARENEST_COOKIE_SECURE=true` in Vercel Production environment.
- Vercel's native Git integration should deploy pushes to `main`; GitHub Actions runs tests on PRs and pushes. Do not claim a live deployment until both services and their environment settings are verified.

## Environment and security

- Local backend variables: `CARENEST_HOST`, `CARENEST_PORT`, `CARENEST_DB`, and `CARENEST_COOKIE_SECURE`.
- Vercel production variables: `DATABASE_URL` (Neon pooled connection string) and `CARENEST_COOKIE_SECURE=true`.
- Keep development and production database URLs separate. Never put a real connection string in `.env.example` or Git.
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
