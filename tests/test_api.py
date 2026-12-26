import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path


_temporary_database = tempfile.TemporaryDirectory(prefix="carenest-tests-")
os.environ["CARENEST_DB"] = str(Path(_temporary_database.name) / "test.sqlite3")

from backend import server  # noqa: E402


class CareNestApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        with server.connect() as db:
            db.execute(
                "INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(?,?,?,?,?)",
                ("meera", "Meera Das", "elder", server.password_hash("Meera123!"), server.iso_now()),
            )
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)
        _temporary_database.cleanup()

    def request(self, method, path, payload=None, cookie=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        result = json.loads(raw) if raw else None
        response_headers = dict(response.getheaders())
        status = response.status
        connection.close()
        return status, result, response_headers

    def session_cookie(self, headers):
        return headers["Set-Cookie"].split(";", 1)[0]

    def test_health_is_public(self):
        status, payload, _ = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

    def test_current_user_requires_session(self):
        status, payload, _ = self.request("GET", "/api/me")
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "Sign in required")

    def test_login_reads_checklist(self):
        status, payload, headers = self.request(
            "POST", "/api/auth/login", {"username": "meera", "password": "Meera123!"}
        )
        self.assertEqual(status, 200)
        cookie = self.session_cookie(headers)
        status, tasks, _ = self.request("GET", "/api/tasks", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(len(tasks["tasks"]), 7)

    def test_signup_creates_a_session(self):
        status, payload, headers = self.request(
            "POST",
            "/api/auth/signup",
            {"displayName": "CI Test User", "username": "ci-test-user", "password": "CareNestTest123!"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["user"]["displayName"], "CI Test User")
        status, current, _ = self.request("GET", "/api/me", cookie=self.session_cookie(headers))
        self.assertEqual(status, 200)
        self.assertEqual(current["user"]["username"], "ci-test-user")

    def test_sample_session_is_read_only(self):
        status, payload, headers = self.request("POST", "/api/auth/demo")
        self.assertEqual(status, 200)
        self.assertTrue(payload["user"]["isGuest"])
        status, _, _ = self.request(
            "POST", "/api/checkin", {"mood": "good", "shared": False}, cookie=self.session_cookie(headers)
        )
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
