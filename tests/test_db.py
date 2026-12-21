import os
import tempfile
import unittest

from app import db


class DbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "test.db")
        db.init(self.path)
        self.conn = db.connect(self.path)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_create_and_get_post(self):
        post = db.create_post(self.conn, "Hello", "World", "ana")
        self.assertEqual(post["title"], "Hello")
        self.assertEqual(post["comment_count"], 0)
        self.assertEqual(db.get_post(self.conn, post["id"])["author"], "ana")
        self.assertIsNone(db.get_post(self.conn, 999))

    def test_comments_are_counted(self):
        post = db.create_post(self.conn, "Hello", "World", "ana")
        comment = db.create_comment(self.conn, post["id"], "bo", "Nice")
        self.assertEqual(comment["post_id"], post["id"])
        self.assertEqual(db.get_comment(self.conn, comment["id"])["body"], "Nice")
        self.assertEqual(db.get_post(self.conn, post["id"])["comment_count"], 1)

    def test_comment_ids_for_post(self):
        a = db.create_post(self.conn, "A", "x", "ana")
        b = db.create_post(self.conn, "B", "x", "ana")
        first = db.create_comment(self.conn, a["id"], "bo", "1")
        db.create_comment(self.conn, b["id"], "bo", "other post")
        second = db.create_comment(self.conn, a["id"], "cy", "2")
        self.assertEqual(db.comment_ids_for_post(self.conn, a["id"]), [first["id"], second["id"]])
        self.assertEqual(db.comment_ids_for_post(self.conn, 999), [])

    def test_list_posts_newest_first(self):
        for i in range(3):
            db.create_post(self.conn, f"t{i}", "b", "a")
        titles = [p["title"] for p in db.list_posts(self.conn, limit=2)]
        self.assertEqual(titles, ["t2", "t1"])

    def test_seed_only_fills_empty_db(self):
        self.assertTrue(db.seed(self.conn, posts=2, comments_per_post=3))
        self.assertFalse(db.seed(self.conn))
        self.assertEqual(db.get_post(self.conn, 1)["comment_count"], 3)


if __name__ == "__main__":
    unittest.main()
