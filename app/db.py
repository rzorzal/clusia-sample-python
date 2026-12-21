"""SQLite storage for posts and comments."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL,
    body       TEXT    NOT NULL,
    author     TEXT    NOT NULL,
    created_at TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    author     TEXT    NOT NULL,
    body       TEXT    NOT NULL,
    created_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_post_id ON comments(post_id);
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session(path):
    """A connection that commits on success, rolls back on error and is always closed."""
    conn = connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init(path):
    with session(path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)


def _post(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "body": row["body"],
        "author": row["author"],
        "created_at": row["created_at"],
    }


def _comment(row):
    return {
        "id": row["id"],
        "post_id": row["post_id"],
        "author": row["author"],
        "body": row["body"],
        "created_at": row["created_at"],
    }


def list_posts(conn, limit=20, offset=0):
    rows = conn.execute(
        """SELECT p.*, (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
           FROM posts p ORDER BY p.id DESC LIMIT ? OFFSET ?""",
        (limit, offset),
    ).fetchall()
    return [dict(_post(r), comment_count=r["comment_count"]) for r in rows]


def get_post(conn, post_id):
    row = conn.execute(
        """SELECT p.*, (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
           FROM posts p WHERE p.id = ?""",
        (post_id,),
    ).fetchone()
    if row is None:
        return None
    return dict(_post(row), comment_count=row["comment_count"])


def create_post(conn, title, body, author):
    cur = conn.execute(
        "INSERT INTO posts (title, body, author, created_at) VALUES (?, ?, ?, ?)",
        (title, body, author, _now()),
    )
    return get_post(conn, cur.lastrowid)


def get_comment(conn, comment_id):
    row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    return _comment(row) if row else None


def comment_ids_for_post(conn, post_id):
    rows = conn.execute("SELECT id FROM comments WHERE post_id = ? ORDER BY id", (post_id,)).fetchall()
    return [r["id"] for r in rows]


def create_comment(conn, post_id, author, body):
    cur = conn.execute(
        "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
        (post_id, author, body, _now()),
    )
    return get_comment(conn, cur.lastrowid)


def seed(conn, posts=20, comments_per_post=100):
    """Fill an empty database with demo content."""
    if conn.execute("SELECT 1 FROM posts LIMIT 1").fetchone():
        return False
    now = _now()
    for i in range(1, posts + 1):
        cur = conn.execute(
            "INSERT INTO posts (title, body, author, created_at) VALUES (?, ?, ?, ?)",
            (f"Post {i}", f"Body of post {i}.", f"author{i % 5}", now),
        )
        conn.executemany(
            "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            [(cur.lastrowid, f"reader{j % 17}", f"Comment {j} on post {i}.", now) for j in range(comments_per_post)],
        )
    return True
