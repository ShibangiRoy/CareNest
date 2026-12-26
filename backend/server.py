"""CareNest local prototype API. Python standard library only."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("CARENEST_DB", ROOT / "carenest.sqlite3"))
HOST = os.environ.get("CARENEST_HOST", "127.0.0.1")
PORT = int(os.environ.get("CARENEST_PORT", os.environ.get("PORT", "8765")))
COOKIE_SECURE = os.environ.get("CARENEST_COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes"}
SESSION_SECONDS = 60 * 60 * 12
COOKIE = "carenest_session"
TASKS = [
    ("morning", "pill", "08:00"), ("breakfast", "meal", "08:30"),
    ("water", "drop", "10:00"), ("lunch", "meal", "12:30"),
    ("lunchMed", "pill", "13:00"), ("walk", "walk", "16:30"),
    ("evening", "pill", "19:00"),
]
TASK_ICONS = {"pill", "meal", "drop", "walk", "check"}
ROLES = {"elder", "family", "caregiver", "doctor"}


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    return db


def init_db() -> None:
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
          display_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('elder','family','caregiver','doctor')),
          password_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
          token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          expires_at INTEGER NOT NULL, is_guest INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS sharing (
          role TEXT PRIMARY KEY CHECK(role IN ('family','caregiver','doctor')),
          care INTEGER NOT NULL DEFAULT 0, records INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS task_entries (
          id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, care_date TEXT NOT NULL,
          status TEXT NOT NULL CHECK(status IN ('done','skipped')), actor_id INTEGER NOT NULL REFERENCES users(id),
          happened_at TEXT NOT NULL, logged_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
          UNIQUE(task_id, care_date)
        );
        CREATE TABLE IF NOT EXISTS change_history (
          id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, care_date TEXT NOT NULL,
          action TEXT NOT NULL, actor_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checkins (
          id INTEGER PRIMARY KEY, care_date TEXT NOT NULL UNIQUE, mood TEXT NOT NULL CHECK(mood IN ('good','okay','low')),
          shared INTEGER NOT NULL DEFAULT 0, actor_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS emergency_contacts (
          kind TEXT PRIMARY KEY CHECK(kind IN ('family','caregiver')), phone TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS doctors (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, specialty TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS appointments (
          id INTEGER PRIMARY KEY, doctor TEXT NOT NULL, visit_date TEXT NOT NULL,
          visit_time TEXT NOT NULL DEFAULT '', created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS medicines (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, expiry TEXT NOT NULL DEFAULT '', created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checklist_tasks (
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, icon TEXT NOT NULL, time TEXT NOT NULL,
          position INTEGER NOT NULL UNIQUE
        );
        """)
        session_columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)").fetchall()}
        if "is_guest" not in session_columns:
            db.execute("ALTER TABLE sessions ADD COLUMN is_guest INTEGER NOT NULL DEFAULT 0")
        if not db.execute("SELECT 1 FROM checklist_tasks LIMIT 1").fetchone():
            db.executemany("INSERT INTO checklist_tasks(id,title,icon,time,position) VALUES(?,?,?,?,?)",
                           [(i, title, icon, tm, i) for i, (title, icon, tm) in enumerate(TASKS)])
        db.executemany("INSERT OR IGNORE INTO sharing(role,care,records) VALUES(?,?,?)", [
            ("family", 1, 1), ("caregiver", 1, 1), ("doctor", 0, 1),
        ])
        db.executemany("INSERT OR IGNORE INTO emergency_contacts(kind,phone) VALUES(?, '')", [("family",), ("caregiver",)])


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        method, salt, expected = stored.split("$")
        return method == "pbkdf2_sha256" and hmac.compare_digest(
            password_hash(password, bytes.fromhex(salt)).split("$")[2], expected)
    except (ValueError, TypeError):
        return False


def seed_demo() -> None:
    init_db()
    accounts = [
        ("meera", "Meera Das", "elder", "Meera123!"),
        ("sharmila", "Sharmila", "family", "Sharmila123!"),
        ("anita", "Anita", "caregiver", "Anita123!"),
        ("doctor", "Dr. A. Sen", "doctor", "Doctor123!"),
    ]
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        for username, name, role, password in accounts:
            if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                db.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(?,?,?,?,?)",
                           (username, name, role, password_hash(password), now))
        elder = db.execute("SELECT id FROM users WHERE role='elder' ORDER BY id LIMIT 1").fetchone()[0]
        doctor = db.execute("SELECT display_name, id FROM users WHERE role='doctor' ORDER BY id LIMIT 1").fetchone()
        db.execute("INSERT OR IGNORE INTO doctors(name,specialty,phone) VALUES(?,?,?)", (doctor[0], "General physician", "+91 00000 00001"))
        db.execute("INSERT OR IGNORE INTO doctors(name,specialty,phone) VALUES(?,?,?)", ("Dr. R. Das", "Orthopaedic", "+91 00000 00002"))
        if not db.execute("SELECT 1 FROM appointments LIMIT 1").fetchone():
            for name, days, tm in [(doctor[0], 5, "10:30"), ("Dr. R. Das", 18, "17:00")]:
                db.execute("INSERT INTO appointments(doctor,visit_date,visit_time,created_by,created_at) VALUES(?,?,?,?,?)",
                           (name, (date.today() + timedelta(days=days)).isoformat(), tm, elder, now))
        if not db.execute("SELECT 1 FROM medicines LIMIT 1").fetchone():
            db.execute("INSERT INTO medicines(name,expiry,created_by,created_at) VALUES(?,?,?,?)",
                       ("Calcium + Vitamin D", (date.today()+timedelta(days=12)).isoformat(), elder, now))
        if not db.execute("SELECT 1 FROM task_entries WHERE care_date=? LIMIT 1", (date.today().isoformat(),)).fetchone():
            for task_id, status, happened in [(0, "done", "08:05"), (1, "done", "08:35"), (2, "done", "10:02")]:
                db.execute("INSERT INTO task_entries(task_id,care_date,status,actor_id,happened_at,logged_at) VALUES(?,?,?,?,?,?)",
                           (task_id, date.today().isoformat(), status, elder, happened, now))
                db.execute("INSERT INTO change_history(task_id,care_date,action,actor_id,created_at) VALUES(?,?,?,?,?)",
                           (task_id, date.today().isoformat(), "byDone", elder, now))
    print("Demo accounts ready: meera / Meera123!, sharmila / Sharmila123!, anita / Anita123!, doctor / Doctor123!")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def session_cookie(token: str, max_age: int) -> str:
    secure = "; Secure" if COOKIE_SECURE else ""
    return f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}{secure}"


class APIError(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


class Handler(BaseHTTPRequestHandler):
    server_version = "CareNest/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.client_address[0]} - {fmt % args}")

    def send_json(self, status: int, value: object, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for key, val in (extra_headers or {}).items():
            self.send_header(key, val)
        self.end_headers()
        self.wfile.write(raw)

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 64_000:
            raise APIError(413, "Request body is too large")
        if not length:
            return {}
        try:
            value = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise APIError(400, "Body must be valid JSON")
        if not isinstance(value, dict):
            raise APIError(400, "Body must be a JSON object")
        return value

    def session_user(self, required: bool = True):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        token = jar.get(COOKIE)
        user = None
        if token:
            token_hash = hashlib.sha256(token.value.encode()).hexdigest()
            with connect() as db:
                row = db.execute("SELECT u.*,s.is_guest FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
                                 (token_hash, int(time.time()))).fetchone()
                user = dict(row) if row else None
        if required and not user:
            raise APIError(401, "Sign in required")
        return user

    def require_owner(self, user: dict) -> None:
        if user.get("is_guest") and self.command != "GET":
            raise APIError(403, "Sample preview is read-only. Create an account to save changes.")
        if user["role"] != "elder":
            raise APIError(403, "Only the older adult can change this information")

    def permissions(self, user: dict) -> dict:
        if user["role"] == "elder":
            return {"care": True, "records": True}
        with connect() as db:
            row = db.execute("SELECT care,records FROM sharing WHERE role=?", (user["role"],)).fetchone()
        return {"care": bool(row["care"]), "records": bool(row["records"])} if row else {"care": False, "records": False}

    def require_access(self, user: dict, area: str, write: bool = False) -> None:
        if user.get("is_guest") and write:
            raise APIError(403, "Sample preview is read-only. Create an account to save changes.")
        if user["role"] == "elder":
            return
        if write:
            if area == "care" and user["role"] in {"family", "caregiver"} and self.permissions(user)["care"]:
                return
            raise APIError(403, "This role cannot change these records")
        if not self.permissions(user)[area]:
            raise APIError(403, "The older adult has not shared this information")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Allow", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        try:
            path = urlparse(self.path).path.rstrip("/") or "/"
            if path in {"/", "/CareNest.html"}:
                page = ROOT / "static" / "index.html"
                if not page.is_file():
                    raise APIError(404, "CareNest page is not installed. See backend/README.md")
                raw = page.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/health":
                self.send_json(200, {"ok": True, "service": "CareNest API"}); return
            user = self.session_user()
            if path == "/api/me":
                self.send_json(200, {"user": self.public_user(user), "permissions": self.permissions(user)}); return
            if path == "/api/tasks":
                self.require_access(user, "care")
                care_date = self.query("date") or date.today().isoformat()
                with connect() as db:
                    entries = db.execute("SELECT e.*,u.display_name,u.role FROM task_entries e JOIN users u ON u.id=e.actor_id WHERE care_date=?", (care_date,)).fetchall()
                    changes = db.execute("SELECT h.*,u.display_name,u.role FROM change_history h JOIN users u ON u.id=h.actor_id WHERE care_date=? ORDER BY h.id", (care_date,)).fetchall()
                    definitions = db.execute("SELECT id,title,icon,time FROM checklist_tasks ORDER BY position,id").fetchall()
                by_task = {int(e["task_id"]): dict(e) for e in entries}
                self.send_json(200, {"date": care_date, "tasks": [{**dict(task), "entry": by_task.get(int(task["id"]))} for task in definitions], "history": [dict(x) for x in changes]}); return
            if path == "/api/task-definitions":
                self.require_access(user, "care")
                with connect() as db:
                    rows = db.execute("SELECT id,title,icon,time FROM checklist_tasks ORDER BY position,id").fetchall()
                self.send_json(200, {"tasks": [dict(row) for row in rows]}); return
            if path == "/api/activity":
                self.require_access(user, "care")
                with connect() as db:
                    rows = db.execute("SELECT e.*,u.display_name,u.role FROM task_entries e JOIN users u ON u.id=e.actor_id ORDER BY e.logged_at DESC LIMIT 100").fetchall()
                    mood = db.execute("SELECT c.*,u.display_name FROM checkins c JOIN users u ON u.id=c.actor_id ORDER BY c.id DESC LIMIT 1").fetchone()
                self.send_json(200, {"entries": [dict(x) for x in rows], "checkin": dict(mood) if mood and (user["role"] == "elder" or mood["shared"]) else None}); return
            if path == "/api/checkin":
                self.require_access(user, "care")
                with connect() as db:
                    row = db.execute("SELECT * FROM checkins WHERE care_date=?", (date.today().isoformat(),)).fetchone()
                visible = row and (user["role"] == "elder" or row["shared"])
                self.send_json(200, {"checkin": dict(row) if visible else None}); return
            if path == "/api/sharing":
                self.require_owner(user)
                with connect() as db:
                    rows = db.execute("SELECT role,care,records FROM sharing").fetchall()
                self.send_json(200, {x["role"]: {"care": bool(x["care"]), "records": bool(x["records"])} for x in rows}); return
            if path == "/api/contacts":
                self.require_owner(user)
                with connect() as db:
                    rows = db.execute("SELECT kind,phone FROM emergency_contacts").fetchall()
                self.send_json(200, {x["kind"]: x["phone"] for x in rows}); return
            if path in {"/api/records", "/api/doctors", "/api/appointments", "/api/medicines"}:
                self.require_access(user, "records")
                queries = {
                    "/api/doctors": "SELECT id,name,specialty,phone FROM doctors ORDER BY name",
                    "/api/appointments": "SELECT id,doctor,visit_date AS date,visit_time AS time,created_by FROM appointments WHERE visit_date>=? ORDER BY visit_date,visit_time",
                    "/api/medicines": "SELECT id,name,expiry FROM medicines ORDER BY expiry,name",
                }
                with connect() as db:
                    if path == "/api/records":
                        result = {"records": [{"id": "report", "type": "lab_report", "sample": True}, {"id": "xray", "type": "xray", "sample": True}, {"id": "prescription", "type": "prescription", "sample": True}]}
                    elif path == "/api/appointments": result = {"appointments": [dict(x) for x in db.execute(queries[path], (date.today().isoformat(),)).fetchall()]}
                    else: result = {path.rsplit("/", 1)[1]: [dict(x) for x in db.execute(queries[path]).fetchall()]}
                self.send_json(200, result); return
            raise APIError(404, "Route not found")
        except APIError as exc: self.send_json(exc.status, {"error": exc.message})
        except Exception as exc: self.server_error(exc)

    def do_POST(self) -> None:
        try:
            path = urlparse(self.path).path.rstrip("/")
            data = self.body()
            if path == "/api/auth/login":
                username, password = data.get("username"), data.get("password")
                if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
                    raise APIError(400, "Username and password are required")
                with connect() as db:
                    row = db.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
                    if not row or not verify_password(password, row["password_hash"]):
                        raise APIError(401, "Username or password is incorrect")
                    token = secrets.token_urlsafe(32)
                    db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
                               (hashlib.sha256(token.encode()).hexdigest(), row["id"], int(time.time()) + SESSION_SECONDS))
                self.send_json(200, {"user": self.public_user(dict(row)), "permissions": self.permissions(dict(row))},
                               {"Set-Cookie": session_cookie(token, SESSION_SECONDS)}); return
            if path == "/api/auth/signup":
                display_name = data.get("displayName")
                username = data.get("username")
                password = data.get("password")
                if not isinstance(display_name, str) or not 1 <= len(display_name.strip()) <= 80:
                    raise APIError(400, "Enter your name (up to 80 characters)")
                if not isinstance(username, str) or not __import__("re").fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
                    raise APIError(400, "Username must be 3–32 letters, numbers, dots, dashes, or underscores")
                if not isinstance(password, str) or not 8 <= len(password) <= 256:
                    raise APIError(400, "Password must be at least 8 characters")
                with connect() as db:
                    try:
                        cur = db.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(?,?,?,?,?)",
                                         (username, display_name.strip(), "elder", password_hash(password), iso_now()))
                    except sqlite3.IntegrityError:
                        raise APIError(409, "That username is already in use. Choose another one.")
                    row = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
                    token = secrets.token_urlsafe(32)
                    db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
                               (hashlib.sha256(token.encode()).hexdigest(), row["id"], int(time.time()) + SESSION_SECONDS))
                self.send_json(201, {"user": self.public_user(dict(row)), "permissions": self.permissions(dict(row))},
                               {"Set-Cookie": session_cookie(token, SESSION_SECONDS)}); return
            if path == "/api/auth/demo":
                with connect() as db:
                    row = db.execute("SELECT * FROM users WHERE username='meera' AND role='elder'").fetchone()
                    if not row:
                        raise APIError(503, "The sample account is not available")
                    token = secrets.token_urlsafe(32)
                    db.execute("INSERT INTO sessions(token_hash,user_id,expires_at,is_guest) VALUES(?,?,?,1)",
                               (hashlib.sha256(token.encode()).hexdigest(), row["id"], int(time.time()) + SESSION_SECONDS))
                demo_user = dict(row); demo_user["is_guest"] = 1
                self.send_json(200, {"user": self.public_user(demo_user), "permissions": self.permissions(demo_user)},
                               {"Set-Cookie": session_cookie(token, SESSION_SECONDS)}); return
            user = self.session_user()
            if path == "/api/auth/logout":
                jar = cookies.SimpleCookie(self.headers.get("Cookie", "")); token = jar.get(COOKIE)
                if token:
                    with connect() as db: db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.value.encode()).hexdigest(),))
                self.send_json(200, {"ok": True}, {"Set-Cookie": session_cookie("", 0)}); return
            if path.startswith("/api/tasks/") and path.endswith("/entries"):
                self.require_access(user, "care", write=True)
                try: task_id = int(path.split("/")[3])
                except (ValueError, IndexError): raise APIError(404, "Task not found")
                with connect() as db:
                    if not db.execute("SELECT 1 FROM checklist_tasks WHERE id=?", (task_id,)).fetchone(): raise APIError(404, "Task not found")
                status = data.get("status")
                if status not in {"done", "skipped"}: raise APIError(400, "Status must be done or skipped")
                care_date = data.get("date", date.today().isoformat())
                try: date.fromisoformat(care_date)
                except (ValueError, TypeError): raise APIError(400, "Date must use YYYY-MM-DD")
                happened = data.get("happenedAt", TASKS[task_id][2])
                reason = str(data.get("reason", "")).strip()[:160]
                if not isinstance(happened, str) or not __import__("re").fullmatch(r"\d{2}:\d{2}", happened): raise APIError(400, "Time must use HH:MM")
                now = iso_now()
                with connect() as db:
                    try:
                        cur = db.execute("INSERT INTO task_entries(task_id,care_date,status,actor_id,happened_at,logged_at,reason) VALUES(?,?,?,?,?,?,?)",
                                         (task_id, care_date, status, user["id"], happened, now, reason))
                    except sqlite3.IntegrityError: raise APIError(409, "This task already has an entry for that date")
                    db.execute("INSERT INTO change_history(task_id,care_date,action,actor_id,created_at) VALUES(?,?,?,?,?)",
                               (task_id, care_date, "bySkipped" if status == "skipped" else "byDone", user["id"], now))
                    entry = db.execute("SELECT e.*,u.display_name,u.role FROM task_entries e JOIN users u ON u.id=e.actor_id WHERE e.id=?", (cur.lastrowid,)).fetchone()
                self.send_json(201, dict(entry)); return
            if path == "/api/checkin":
                self.require_owner(user)
                mood = data.get("mood")
                if mood not in {"good", "okay", "low"}: raise APIError(400, "Mood must be good, okay, or low")
                with connect() as db:
                    db.execute("INSERT INTO checkins(care_date,mood,shared,actor_id,created_at) VALUES(?,?,?,?,?) ON CONFLICT(care_date) DO UPDATE SET mood=excluded.mood,shared=excluded.shared,actor_id=excluded.actor_id,created_at=excluded.created_at",
                               (date.today().isoformat(), mood, int(bool(data.get("shared"))), user["id"], iso_now()))
                self.send_json(200, {"mood": mood, "shared": bool(data.get("shared"))}); return
            if path in {"/api/doctors", "/api/appointments", "/api/medicines"}:
                self.require_owner(user)
                now = iso_now()
                with connect() as db:
                    if path == "/api/doctors":
                        name, specialty, phone = self.required_text(data, "name"), str(data.get("specialty", "")).strip()[:120], str(data.get("phone", "")).strip()[:32]
                        cur = db.execute("INSERT INTO doctors(name,specialty,phone) VALUES(?,?,?)", (name, specialty, phone)); result = {"id": cur.lastrowid, "name": name, "specialty": specialty, "phone": phone}
                    elif path == "/api/appointments":
                        name, visit_date, visit_time = self.required_text(data, "doctor"), data.get("date"), str(data.get("time", ""))[:5]
                        try: date.fromisoformat(visit_date)
                        except (ValueError, TypeError): raise APIError(400, "A valid appointment date is required")
                        if visit_time and not __import__("re").fullmatch(r"\d{2}:\d{2}", visit_time): raise APIError(400, "Time must use HH:MM")
                        cur = db.execute("INSERT INTO appointments(doctor,visit_date,visit_time,created_by,created_at) VALUES(?,?,?,?,?)", (name, visit_date, visit_time, user["id"], now)); result = {"id": cur.lastrowid, "doctor": name, "date": visit_date, "time": visit_time}
                    else:
                        name, expiry = self.required_text(data, "name"), str(data.get("expiry", ""))
                        if expiry:
                            try: date.fromisoformat(expiry)
                            except ValueError: raise APIError(400, "Expiry must use YYYY-MM-DD")
                        cur = db.execute("INSERT INTO medicines(name,expiry,created_by,created_at) VALUES(?,?,?,?)", (name, expiry, user["id"], now)); result = {"id": cur.lastrowid, "name": name, "expiry": expiry}
                self.send_json(201, result); return
            raise APIError(404, "Route not found")
        except APIError as exc: self.send_json(exc.status, {"error": exc.message})
        except Exception as exc: self.server_error(exc)

    def do_PUT(self) -> None:
        try:
            path = urlparse(self.path).path.rstrip("/"); data = self.body(); user = self.session_user()
            if path == "/api/task-definitions":
                self.require_owner(user)
                tasks = data.get("tasks")
                if not isinstance(tasks, list) or not 1 <= len(tasks) <= 100:
                    raise APIError(400, "Keep between 1 and 100 checklist tasks")
                normalized = []
                ids = set()
                for item in tasks:
                    if not isinstance(item, dict): raise APIError(400, "Each task must be an object")
                    task_id, title, icon, tm = item.get("id"), item.get("title"), item.get("icon"), item.get("time")
                    if not isinstance(task_id, int) or isinstance(task_id, bool) or task_id < 0 or task_id in ids:
                        raise APIError(400, "Task ids must be unique non-negative integers")
                    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 80:
                        raise APIError(400, "Task names must contain 1 to 80 characters")
                    if icon not in TASK_ICONS:
                        raise APIError(400, "Task icon is invalid")
                    if not isinstance(tm, str) or not __import__("re").fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", tm):
                        raise APIError(400, "Task time must use HH:MM")
                    ids.add(task_id)
                    normalized.append((task_id, title.strip(), icon, tm, len(normalized)))
                with connect() as db:
                    old_ids = {int(row[0]) for row in db.execute("SELECT id FROM checklist_tasks").fetchall()}
                    removed = old_ids - ids
                    db.execute("UPDATE checklist_tasks SET position=position+1000")
                    for task_id in removed:
                        db.execute("DELETE FROM task_entries WHERE task_id=?", (task_id,))
                        db.execute("DELETE FROM change_history WHERE task_id=?", (task_id,))
                        db.execute("DELETE FROM checklist_tasks WHERE id=?", (task_id,))
                    for task_id, title, icon, tm, position in normalized:
                        db.execute("INSERT INTO checklist_tasks(id,title,icon,time,position) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,icon=excluded.icon,time=excluded.time,position=excluded.position",
                                   (task_id, title, icon, tm, position))
                self.send_json(200, {"tasks": [{"id": i, "title": title, "icon": icon, "time": tm} for i, title, icon, tm, _ in normalized]}); return
            if path == "/api/sharing":
                self.require_owner(user)
                with connect() as db:
                    for role in ("family", "caregiver", "doctor"):
                        value = data.get(role)
                        if not isinstance(value, dict): continue
                        db.execute("UPDATE sharing SET care=?,records=? WHERE role=?", (int(bool(value.get("care"))), int(bool(value.get("records"))), role))
                self.send_json(200, {"ok": True}); return
            if path == "/api/contacts":
                self.require_owner(user)
                with connect() as db:
                    for kind in ("family", "caregiver"):
                        value = str(data.get(kind, "")).strip()
                        normalized = "".join(ch for ch in value if ch not in " ()-.")
                        if normalized and not __import__("re").fullmatch(r"\+?\d{7,15}", normalized): raise APIError(400, f"{kind} phone must contain 7 to 15 digits")
                        db.execute("UPDATE emergency_contacts SET phone=? WHERE kind=?", (normalized, kind))
                self.send_json(200, {"ok": True}); return
            raise APIError(404, "Route not found")
        except APIError as exc: self.send_json(exc.status, {"error": exc.message})
        except Exception as exc: self.server_error(exc)

    def do_DELETE(self) -> None:
        try:
            path = urlparse(self.path).path.rstrip("/"); user = self.session_user()
            if path.startswith("/api/tasks/") and path.endswith("/entries"):
                self.require_access(user, "care", write=True)
                try: task_id = int(path.split("/")[3])
                except (ValueError, IndexError): raise APIError(404, "Task not found")
                care_date = self.query("date") or date.today().isoformat()
                with connect() as db:
                    cur = db.execute("DELETE FROM task_entries WHERE task_id=? AND care_date=?", (task_id, care_date))
                    if cur.rowcount:
                        db.execute("INSERT INTO change_history(task_id,care_date,action,actor_id,created_at) VALUES(?,?,?,?,?)", (task_id, care_date, "byUndone", user["id"], iso_now()))
                if not cur.rowcount: raise APIError(404, "Entry not found")
                self.send_json(200, {"ok": True}); return
            raise APIError(404, "Route not found")
        except APIError as exc: self.send_json(exc.status, {"error": exc.message})
        except Exception as exc: self.server_error(exc)

    def query(self, key: str) -> str | None:
        from urllib.parse import parse_qs
        return parse_qs(urlparse(self.path).query).get(key, [None])[0]

    @staticmethod
    def required_text(data: dict, key: str) -> str:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip(): raise APIError(400, f"{key} is required")
        return value.strip()[:160]

    @staticmethod
    def public_user(user: dict) -> dict:
        return {"id": user["id"], "username": user["username"], "displayName": user["display_name"], "role": user["role"], "isGuest": bool(user.get("is_guest", 0))}

    def server_error(self, exc: Exception) -> None:
        print(f"API error: {type(exc).__name__}: {exc}", file=sys.stderr)
        self.send_json(500, {"error": "Internal server error"})


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--init-demo":
        seed_demo(); return
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"CareNest API listening on http://{HOST}:{PORT}")
    print("Initialize demo accounts with: python backend/server.py --init-demo")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nStopping CareNest API")
    finally: server.server_close()


if __name__ == "__main__":
    main()
