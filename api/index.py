"""Vercel ASGI entrypoint for the existing CareNest API."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response

from backend.server import DATABASE_URL, Handler, init_db

app = FastAPI(title="CareNest API", docs_url=None, redoc_url=None)
PAGE = Path(__file__).resolve().parents[1] / "backend" / "static" / "index.html"
VIDEO = PAGE.parent / "carenest-welcome.mp4"


class FunctionHandler(Handler):
    """Adapt the tested stdlib handler to Vercel's ASGI request/response API."""
    def send_response(self, code, message=None):
        self._status = code

    def send_header(self, keyword, value):
        self._response_headers.append((keyword, value))

    def end_headers(self):
        pass


@app.on_event("startup")
def ensure_schema():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be configured for the Vercel production API")
    init_db()


@app.get("/")
@app.get("/CareNest.html")
async def home():
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/assets/carenest-welcome.mp4")
async def welcome_video():
    return FileResponse(VIDEO, media_type="video/mp4", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.api_route("/api", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def api(request: Request, path: str = ""):
    handler = FunctionHandler.__new__(FunctionHandler)
    handler.path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    handler.command = request.method
    client = getattr(request, "client", None)
    handler.client_address = (client.host, client.port) if client else ("", 0)
    handler.headers = request.headers
    handler.rfile = BytesIO(await request.body())
    handler.wfile = BytesIO()
    handler._status = 200
    handler._response_headers = []
    getattr(handler, f"do_{request.method}")()
    headers = {}
    for key, value in handler._response_headers:
        if key.lower() == "set-cookie":
            headers["set-cookie"] = value
        else:
            headers[key] = value
    body = handler.wfile.getvalue()
    if headers.get("Content-Type", "").startswith("application/json"):
        return Response(body, status_code=handler._status, headers=headers, media_type="application/json")
    return Response(body, status_code=handler._status, headers=headers)
