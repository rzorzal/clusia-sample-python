# clusia-sample-python

A small blog API on Python's standard library: `http.server` (`ThreadingHTTPServer`) and `sqlite3`.

| Route | What it does |
| --- | --- |
| `GET /health` | Liveness check (touches the database) |
| `GET /posts?limit=&offset=` | Newest posts first, with `comment_count` |
| `POST /posts` | `{ title, body, author }` → the new post |
| `GET /posts/{id}?include=comments` | One post, with `comment_count`; `include=comments` adds its comments, oldest first |
| `POST /posts/{id}/comments` | `{ author, body }` → the new comment |

On start it creates the schema in `DATABASE_PATH` (default `posts.db`) and, if the database is empty
and `SEED_DEMO_DATA=1` (the default), adds 20 demo posts with 100 comments each.

```sh
PORT=8080 python -m app        # or: docker compose up --build
curl -s localhost:8080/posts/1
python -m unittest -v          # unit and HTTP tests
```
