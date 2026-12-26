# CareNest backend

This is a single-household CareNest API built with Python's standard library and SQLite. It has no package install. It persists accounts, care checklist entries and history, mood check-ins, sharing settings, emergency contacts, doctors, appointments, and medicine expiry dates.

## Start it

From the CareNest workspace:

```powershell
python backend/server.py --init-demo
python backend/server.py
```

The API and CareNest page are served from `http://127.0.0.1:8765`. Open that address in your browser to use the page with the backend. Its database is created at `backend/carenest.sqlite3`; set `CARENEST_DB` to choose another path. The server binds to localhost by default. For hosted use, set `CARENEST_HOST=0.0.0.0`, set `CARENEST_DB` to a persistent path, and enable `CARENEST_COOKIE_SECURE=true` behind HTTPS.

Demo accounts (run `--init-demo` once):

| Username | Password | Role |
| --- | --- | --- |
| `meera` | `Meera123!` | older adult / owner |
| `sharmila` | `Sharmila123!` | family |
| `anita` | `Anita123!` | caregiver |
| `doctor` | `Doctor123!` | doctor |

Passwords are stored as salted PBKDF2 hashes. Login creates an opaque, expiring, HttpOnly, SameSite=Strict cookie; `CARENEST_COOKIE_SECURE=true` adds the Secure flag for HTTPS deployments. The API has no cross-origin access enabled; the Vercel serverless proxy keeps browser requests same-origin.

## API

All successful responses are JSON. Errors have the form `{"error":"..."}`. Except for health, login, signup, and the sample-session route, requests need the session cookie.

| Method and path | Purpose | Access |
| --- | --- | --- |
| `GET /api/health` | Liveness | public |
| `POST /api/auth/login` | Sign in with `{ "username", "password" }` | public |
| `POST /api/auth/signup` | Create an older-adult account with `{ "displayName", "username", "password" }` | public |
| `POST /api/auth/demo` | Open the read-only sample session | public |
| `POST /api/auth/logout` | Revoke current session | signed in |
| `GET /api/me` | Current user and effective sharing permissions | signed in |
| `GET /api/tasks?date=YYYY-MM-DD` | Task definitions, entries, and change history | care shared or owner |
| `POST /api/tasks/{id}/entries` | Create `{ "status":"done|skipped", "date?", "happenedAt?", "reason?" }` | owner, or shared family/caregiver for care entries |
| `DELETE /api/tasks/{id}/entries?date=YYYY-MM-DD` | Undo today's or specified entry and add history | owner, or shared family/caregiver |
| `GET /api/task-definitions` | Load checklist tasks | care shared or owner |
| `PUT /api/task-definitions` | Replace the checklist task list with `{ "tasks": [{"id":0,"title":"Morning medicines","icon":"pill","time":"08:00"}] }` | owner |
| `GET /api/activity` | Care entries and visible check-in | care shared or owner |
| `GET /api/checkin` | Today's check-in | care shared or owner |
| `POST /api/checkin` | Upsert `{ "mood":"good|okay|low", "shared":true|false }` | owner |
| `GET, PUT /api/sharing` | Read/update role flags such as `{ "doctor": {"care":false,"records":true} }` | owner |
| `GET, PUT /api/contacts` | Read/update `{ "family":"+91...", "caregiver":"..." }` | owner |
| `GET /api/records` | Sample record metadata | records shared or owner |
| `GET, POST /api/doctors` | List/add doctor | read: records shared; write: owner |
| `GET, POST /api/appointments` | List/add appointment | read: records shared; write: owner |
| `GET, POST /api/medicines` | List/add medicine and expiry | read: records shared; write: owner |

Task ids are the `id` values returned by `GET /api/tasks`. Request examples:

```powershell
curl.exe -i -c cookies.txt -H "Content-Type: application/json" -d '{"username":"meera","password":"Meera123!"}' http://127.0.0.1:8765/api/auth/login
curl.exe -b cookies.txt http://127.0.0.1:8765/api/tasks
```

The Daily Checklist manager signs in against the API, loads task definitions, and saves add, edit, and remove operations to SQLite. Checklist task definitions are shared within this local CareNest instance. Only the older adult account can change them. Removing a task also removes its checklist entries and history for that task.

This is not a production medical-record system. It has no account recovery, invitation flow, audit export, encryption-at-rest key management, deployment hardening, or clinical document upload. Use only sample data until those requirements are addressed.
