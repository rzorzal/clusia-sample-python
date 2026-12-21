import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import db
from app.server import make_server


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(cls.tmp.name, "test.db")
        cls.server = make_server("127.0.0.1", 0, path, quiet=True)
        with db.session(path) as conn:
            db.seed(conn, posts=3, comments_per_post=4)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def request(self, method, path, body=None, content_type="application/json"):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def test_health(self):
        self.assertEqual(self.request("GET", "/health"), (200, {"status": "ok"}))

    def test_get_post(self):
        status, post = self.request("GET", "/posts/1")
        self.assertEqual(status, 200)
        self.assertEqual(post["title"], "Post 1")
        self.assertEqual(post["comment_count"], 4)

    def test_get_post_without_include_has_no_comments(self):
        self.assertNotIn("comments", self.request("GET", "/posts/1")[1])

    def test_get_post_include_comments(self):
        status, post = self.request("GET", "/posts/2?include=comments")
        self.assertEqual(status, 200)
        self.assertEqual(len(post["comments"]), post["comment_count"])
        self.assertTrue(all(c["post_id"] == 2 for c in post["comments"]))
        ids = [c["id"] for c in post["comments"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(set(post["comments"][0]), {"id", "post_id", "author", "body", "created_at"})

    def test_get_post_include_unknown(self):
        status, body = self.request("GET", "/posts/1?include=comments,author")
        self.assertEqual(status, 400)
        self.assertIn("author", body["error"])

    def test_missing_post(self):
        self.assertEqual(self.request("GET", "/posts/999")[0], 404)

    def test_list_posts_paginates(self):
        status, body = self.request("GET", "/posts?limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["posts"]), 2)
        self.assertEqual(self.request("GET", "/posts?limit=0")[0], 400)

    def test_create_post_and_comment(self):
        status, post = self.request("POST", "/posts", {"title": "New", "body": "Text", "author": "ana"})
        self.assertEqual(status, 201)
        status, comment = self.request("POST", f"/posts/{post['id']}/comments", {"author": "bo", "body": "Hi"})
        self.assertEqual(status, 201)
        self.assertEqual(comment["post_id"], post["id"])
        self.assertEqual(self.request("GET", f"/posts/{post['id']}")[1]["comment_count"], 1)

    def test_validation(self):
        self.assertEqual(self.request("POST", "/posts", {"title": "", "body": "x", "author": "a"})[0], 422)
        self.assertEqual(self.request("POST", "/posts", [1, 2])[0], 400)
        self.assertEqual(self.request("POST", "/posts/999/comments", {"author": "a", "body": "b"})[0], 404)

    def test_unknown_route_and_method(self):
        self.assertEqual(self.request("GET", "/nope")[0], 404)
        self.assertEqual(self.request("POST", "/health", {})[0], 405)


if __name__ == "__main__":
    unittest.main()
