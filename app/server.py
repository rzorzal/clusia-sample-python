"""HTTP API for posts and comments, on http.server."""

import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import db

MAX_BODY_BYTES = 64 * 1024


class HTTPError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _int_param(query, name, default, lo, hi):
    raw = query.get(name, [str(default)])[0]
    try:
        value = int(raw)
    except ValueError:
        raise HTTPError(HTTPStatus.BAD_REQUEST, f"{name} must be an integer")
    if not lo <= value <= hi:
        raise HTTPError(HTTPStatus.BAD_REQUEST, f"{name} must be between {lo} and {hi}")
    return value


INCLUDABLE = {"comments"}


def _include_param(query):
    """Parse ?include=a,b into a set, rejecting names we do not know."""
    names = {n.strip() for raw in query.get("include", []) for n in raw.split(",") if n.strip()}
    unknown = names - INCLUDABLE
    if unknown:
        raise HTTPError(HTTPStatus.BAD_REQUEST, f"cannot include: {', '.join(sorted(unknown))}")
    return names


def _require_text(payload, field, max_len):
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise HTTPError(HTTPStatus.UNPROCESSABLE_ENTITY, f"{field} is required")
    if len(value) > max_len:
        raise HTTPError(HTTPStatus.UNPROCESSABLE_ENTITY, f"{field} is longer than {max_len} characters")
    return value.strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "posts/1.0"
    protocol_version = "HTTP/1.1"

    routes = [
        ("GET", re.compile(r"^/health$"), "health"),
        ("GET", re.compile(r"^/posts$"), "list_posts"),
        ("POST", re.compile(r"^/posts$"), "create_post"),
        ("GET", re.compile(r"^/posts/(\d+)$"), "get_post"),
        ("POST", re.compile(r"^/posts/(\d+)/comments$"), "create_comment"),
    ]

    # --- plumbing -------------------------------------------------------

    def log_message(self, fmt, *args):
        if not self.server.quiet:
            super().log_message(fmt, *args)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        url = urlsplit(self.path)
        self.query = parse_qs(url.query)
        try:
            for route_method, pattern, name in self.routes:
                match = pattern.match(url.path)
                if not match:
                    continue
                if route_method != method:
                    continue
                with db.session(self.server.db_path) as conn:
                    status, body = getattr(self, name)(conn, *match.groups())
                self._send(status, body)
                return
            if any(p.match(url.path) for _, p, _ in self.routes):
                raise HTTPError(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
            raise HTTPError(HTTPStatus.NOT_FOUND, "not found")
        except HTTPError as err:
            self._send(err.status, {"error": err.message})
        except Exception:
            self.log_error("unhandled error on %s %s", method, self.path)
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error"})

    def _send(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _json_body(self):
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            raise HTTPError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "content-type must be application/json")
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise HTTPError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "body too large")
        try:
            payload = json.loads(self.rfile.read(length) or b"null")
        except json.JSONDecodeError:
            raise HTTPError(HTTPStatus.BAD_REQUEST, "body must be JSON")
        if not isinstance(payload, dict):
            raise HTTPError(HTTPStatus.BAD_REQUEST, "body must be a JSON object")
        return payload

    # --- routes ---------------------------------------------------------

    def health(self, conn):
        conn.execute("SELECT 1").fetchone()
        return HTTPStatus.OK, {"status": "ok"}

    def list_posts(self, conn):
        limit = _int_param(self.query, "limit", 20, 1, 100)
        offset = _int_param(self.query, "offset", 0, 0, 1_000_000)
        return HTTPStatus.OK, {"posts": db.list_posts(conn, limit, offset), "limit": limit, "offset": offset}

    def create_post(self, conn):
        payload = self._json_body()
        post = db.create_post(
            conn,
            title=_require_text(payload, "title", 200),
            body=_require_text(payload, "body", 10_000),
            author=_require_text(payload, "author", 80),
        )
        return HTTPStatus.CREATED, post

    def get_post(self, conn, post_id):
        include = _include_param(self.query)
        post = db.get_post(conn, int(post_id))
        if post is None:
            raise HTTPError(HTTPStatus.NOT_FOUND, "post not found")
        if "comments" in include:
            # Same shape as the body of POST /posts/{id}/comments, oldest first.
            post["comments"] = [db.get_comment(conn, cid) for cid in db.comment_ids_for_post(conn, post["id"])]
        return HTTPStatus.OK, post

    def create_comment(self, conn, post_id):
        payload = self._json_body()
        if db.get_post(conn, int(post_id)) is None:
            raise HTTPError(HTTPStatus.NOT_FOUND, "post not found")
        comment = db.create_comment(
            conn,
            int(post_id),
            author=_require_text(payload, "author", 80),
            body=_require_text(payload, "body", 2_000),
        )
        return HTTPStatus.CREATED, comment


class Server(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True

    def __init__(self, address, db_path, quiet=False):
        self.db_path = db_path
        self.quiet = quiet
        super().__init__(address, Handler)


def make_server(host, port, db_path, quiet=False):
    db.init(db_path)
    return Server((host, port), db_path, quiet=quiet)
