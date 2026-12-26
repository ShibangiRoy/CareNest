import asyncio
import unittest
from types import SimpleNamespace

from starlette.datastructures import Headers

from api.index import PAGE, api, app
from backend.server import PostgresConnection


class FakeRequest:
    method = "GET"
    headers = Headers({})
    url = SimpleNamespace(path="/api/health", query="")

    async def body(self):
        return b""


class VercelAdapterTests(unittest.TestCase):
    def test_homepage_has_no_stray_newline_marker(self):
        markup = PAGE.read_text(encoding="utf-8")
        self.assertNotIn(r"\n</head>", markup)

    def test_dark_mode_greeting_has_contrast_on_light_hero(self):
        markup = PAGE.read_text(encoding="utf-8")
        self.assertIn(
            ":root[data-theme=dark] .hero h1{color:#1A3E60!important}", markup
        )

    def test_homepage_is_served_by_fastapi_root_route(self):
        class HomeRequest(FakeRequest):
            url = SimpleNamespace(path="/", query="")

        response = asyncio.run(api(HomeRequest()))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CareNest", response.body)

    def test_fastapi_dispatches_existing_health_handler(self):
        response = asyncio.run(api(FakeRequest()))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'"service": "CareNest API"', response.body)

    def test_postgres_sql_translates_placeholders_and_ignores(self):
        sql = PostgresConnection.translate(
            "INSERT OR IGNORE INTO doctors(name) VALUES(?)"
        )
        self.assertEqual(sql, "INSERT INTO doctors(name) VALUES(%s)")

    def test_postgres_ignore_insert_keeps_returning_after_conflict_clause(self):
        class Cursor:
            rowcount = 1

            def fetchone(self):
                return {"id": 17}

        class Connection:
            def __init__(self):
                self.sql = None

            def execute(self, sql, params):
                self.sql = sql
                return Cursor()

        connection = Connection()
        result = PostgresConnection(connection).execute(
            "INSERT OR IGNORE INTO doctors(name) VALUES(?)", ("Dr. Test",)
        )
        self.assertEqual(
            connection.sql,
            "INSERT INTO doctors(name) VALUES(%s) ON CONFLICT DO NOTHING RETURNING id",
        )
        self.assertEqual(result.lastrowid, 17)

    def test_api_routes_are_registered(self):
        self.assertTrue(any(route.path == "/api/{path:path}" for route in app.routes))


if __name__ == "__main__":
    unittest.main()
